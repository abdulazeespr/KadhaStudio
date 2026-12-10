"""Project routes (PRD section 11). Long steps return 202 and run through Inngest."""

from dataclasses import replace
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.api import schemas
from kadha_studio.api.container import Container, get_container
from kadha_studio.api.steps import validate_step
from kadha_studio.core.domain import FIXED_USER_ID, ProjectStatus, StepName, StepState
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.events import STEP_EVENTS
from kadha_studio.core.lines import single_line
from kadha_studio.core.progress import current_step, step_states
from kadha_studio.core.state_machine import retry, script_edited
from kadha_studio.core.text import estimate_seconds, replace_opening
from kadha_studio.db.models import (
    Asset,
    Hook,
    Project,
    RenderJob,
    ResearchRun,
    Scene,
    Script,
    StepExecution,
    Topic,
)
from kadha_studio.db.projects import (
    apply_state,
    get_project,
    latest_script,
    require_script,
    scenes_of,
    state_of,
)
from kadha_studio.db.scripts import SceneValues, add_script_version
from kadha_studio.db.step_runner import check_can_run

router = APIRouter(prefix="/projects", tags=["projects"])

Deps = Annotated[Container, Depends(get_container)]
EXPORT_URL_EXPIRES_S = 3600


async def _request_step(
    container: Container, project_id: UUID, step: StepName, data: dict[str, Any]
) -> schemas.Accepted:
    if step is StepName.RENDER:
        await check_can_run(container.sessions, project_id, step)
        async with container.sessions() as session:
            await require_script(session, project_id)
    else:
        await validate_step(container, step, project_id, data)
    await container.events.send(STEP_EVENTS[step], {"project_id": str(project_id), **data})
    return schemas.Accepted(project_id=project_id, step=step)


async def _latest_render(session: AsyncSession, project_id: UUID) -> RenderJob | None:
    job: RenderJob | None = await session.scalar(
        select(RenderJob)
        .where(RenderJob.project_id == project_id)
        .order_by(RenderJob.created_at.desc())
        .limit(1)
    )
    return job


# --- Projects (PRJ-1, PRJ-2, PRJ-4) -------------------------------------------------------


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=schemas.ProjectOut,
    operation_id="createProject",
)
async def create_project(body: schemas.ProjectCreate, container: Deps) -> Project:
    async with container.sessions() as session:
        project = Project(
            user_id=FIXED_USER_ID,  # AUTH-1
            title=body.title,
            language=body.language,
            topic_input=body.topic_input,
            target_seconds=body.target_seconds,
            status=ProjectStatus.DRAFT.value,
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
        return project


@router.get("", response_model=list[schemas.ProjectOut], operation_id="listProjects")
async def list_projects(container: Deps) -> list[Project]:
    async with container.sessions() as session:
        rows = await session.scalars(
            select(Project)
            .where(Project.user_id == FIXED_USER_ID)
            .order_by(Project.created_at.desc(), Project.id)
        )
        return list(rows)


@router.get("/{project_id}", response_model=schemas.ProjectDetail, operation_id="getProject")
async def get_project_detail(project_id: UUID, container: Deps) -> schemas.ProjectDetail:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        detail = schemas.ProjectDetail.model_validate(project)
        script = await latest_script(session, project_id)
        if script is not None:
            detail.script = schemas.ScriptSummary(
                id=script.id,
                version=script.version,
                title=script.title,
                scene_count=len(await scenes_of(session, script.id)),
                est_total_seconds=script.est_total_seconds,
            )
        return detail


@router.get(
    "/{project_id}/status", response_model=schemas.ProjectStatusOut, operation_id="getStatus"
)
async def get_status(project_id: UUID, container: Deps) -> schemas.ProjectStatusOut:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        executions = await session.scalars(
            select(StepExecution)
            .where(StepExecution.project_id == project_id)
            .order_by(StepExecution.updated_at.desc())
        )
        latest: dict[StepName, StepState] = {}
        for row in executions:
            latest.setdefault(StepName(row.step), StepState(row.state))
        run = await session.scalar(
            select(ResearchRun)
            .where(ResearchRun.project_id == project_id)
            .order_by(ResearchRun.created_at.desc())
            .limit(1)
        )
        job = await _latest_render(session, project_id)

    project_status = ProjectStatus(project.status)
    failed_step = StepName(project.failed_step) if project.failed_step else None
    states = step_states(project_status, failed_step, latest)
    steps = [
        schemas.StepStatus(
            name=step,
            state=state,
            progress=(
                schemas.Progress(**job.progress)
                if step is StepName.RENDER and job is not None and state is not StepState.PENDING
                else None
            ),
        )
        for step, state in states.items()
    ]
    error = (
        schemas.StepError(step=failed_step, code=project.error_code, message=project.error_message)
        if project_status is ProjectStatus.FAILED
        else None
    )
    return schemas.ProjectStatusOut(
        project_id=project_id,
        status=project_status,
        current_step=current_step(states),
        steps=steps,
        research=schemas.ResearchStatus(queries_run=list(run.queries_run)) if run else None,
        error=error,
    )


# --- Research and topics -------------------------------------------------------------------


@router.post(
    "/{project_id}/research",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.Accepted,
    operation_id="startResearch",
)
async def start_research(
    project_id: UUID, body: schemas.ResearchRequest, container: Deps
) -> schemas.Accepted:
    data = body.model_dump(exclude_none=True)
    return await _request_step(container, project_id, StepName.RESEARCH, data)


@router.get(
    "/{project_id}/topics", response_model=list[schemas.TopicOut], operation_id="listTopics"
)
async def list_topics(project_id: UUID, container: Deps) -> list[Topic]:
    async with container.sessions() as session:
        await get_project(session, project_id)
        rows = await session.scalars(
            select(Topic)
            .where(Topic.project_id == project_id)
            .order_by(Topic.created_at.desc(), Topic.rank)
        )
        return list(rows)


@router.post(
    "/{project_id}/topics/select", response_model=schemas.ProjectOut, operation_id="selectTopic"
)
async def select_topic(project_id: UUID, body: schemas.TopicSelect, container: Deps) -> Project:
    async with container.sessions() as session:
        project = await get_project(session, project_id, lock=True)
        if body.topic_id is not None:
            topic = await session.get(Topic, body.topic_id)
            if topic is None or topic.project_id != project_id:
                raise KadhaError(ErrorCode.NOT_FOUND, f"Topic {body.topic_id} not found")
        else:
            topic = Topic(
                project_id=project_id,
                title=str(body.custom_topic),
                angle="",
                rationale="",
                sources=[],
                rank=0,
                is_custom=True,
            )
            session.add(topic)
            await session.flush()
        project.selected_topic_id = topic.id
        await session.commit()
        await session.refresh(project)
        return project


# --- Script and hooks ----------------------------------------------------------------------


@router.post(
    "/{project_id}/script",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.Accepted,
    operation_id="startScript",
)
async def start_script(project_id: UUID, container: Deps) -> schemas.Accepted:
    return await _request_step(container, project_id, StepName.SCRIPT, {})


@router.get("/{project_id}/hooks", response_model=list[schemas.HookOut], operation_id="listHooks")
async def list_hooks(project_id: UUID, container: Deps) -> list[Hook]:
    async with container.sessions() as session:
        await get_project(session, project_id)
        rows = await session.scalars(
            select(Hook).where(Hook.project_id == project_id).order_by(Hook.created_at, Hook.id)
        )
        return list(rows)


@router.post(
    "/{project_id}/hooks/select", response_model=schemas.ProjectOut, operation_id="selectHook"
)
async def select_hook(project_id: UUID, body: schemas.HookSelect, container: Deps) -> Project:
    """SCR-2: select a hook, optionally rewriting its text. Scene 0 must open with the chosen
    hook (SCR-3), so a change adds a script version with a new opening (ADR 0002)."""
    async with container.sessions() as session:
        project = await get_project(session, project_id, lock=True)
        if ProjectStatus(project.status) is ProjectStatus.FAILED:
            raise KadhaError(ErrorCode.INVALID_STATE, "Retry the failed step before editing")
        hook = await session.get(Hook, body.hook_id)
        if hook is None or hook.project_id != project_id:
            raise KadhaError(ErrorCode.NOT_FOUND, f"Hook {body.hook_id} not found")
        script, scenes = await require_script(session, project_id)

        previous = (
            await session.get(Hook, project.selected_hook_id) if project.selected_hook_id else None
        )
        old_text = previous.text if previous else None
        if body.custom_text is not None:
            hook.text = body.custom_text
        project.selected_hook_id = hook.id

        opening = replace_opening(scenes[0].narration, old_text, hook.text)
        if opening != scenes[0].narration:
            values = [SceneValues.of(scene) for scene in scenes]
            delta = estimate_seconds(opening) - estimate_seconds(scenes[0].narration)
            values[0] = replace(
                values[0],
                lines=single_line(opening),
                est_duration_s=max(1.0, round(values[0].est_duration_s + delta, 1)),
            )
            await add_script_version(
                session,
                project_id,
                title=script.title,
                language=script.language,
                call_to_action=script.call_to_action,
                scenes=values,
            )
            apply_state(project, script_edited(state_of(project)))
        await session.commit()
        await session.refresh(project)
        return project


@router.get("/{project_id}/script", response_model=schemas.ScriptOut, operation_id="getScript")
async def get_script(
    project_id: UUID, container: Deps, version: int | None = None
) -> schemas.ScriptOut:
    """The latest script version, or `?version=N` (SCR-5: earlier versions stay readable)."""
    async with container.sessions() as session:
        await get_project(session, project_id)
        if version is None:
            script, scenes = await require_script(session, project_id)
        else:
            found = await session.scalar(
                select(Script).where(Script.project_id == project_id, Script.version == version)
            )
            if found is None:
                raise KadhaError(ErrorCode.NOT_FOUND, f"Script version {version} not found")
            script, scenes = found, await scenes_of(session, found.id)
        return schemas.ScriptOut(
            id=script.id,
            version=script.version,
            title=script.title,
            language=script.language,
            call_to_action=script.call_to_action,
            est_total_seconds=script.est_total_seconds,
            scenes=[schemas.SceneOut.model_validate(scene) for scene in scenes],
        )


# --- Voiceover, assets, render -------------------------------------------------------------


@router.post(
    "/{project_id}/voiceover",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.Accepted,
    operation_id="startVoiceover",
)
async def start_voiceover(
    project_id: UUID, body: schemas.VoiceoverRequest, container: Deps
) -> schemas.Accepted:
    data = body.model_dump(exclude_none=True)
    return await _request_step(container, project_id, StepName.VOICEOVER, data)


@router.post(
    "/{project_id}/assets/search",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.Accepted,
    operation_id="startAssetSearch",
)
async def start_asset_search(project_id: UUID, container: Deps) -> schemas.Accepted:
    return await _request_step(container, project_id, StepName.ASSETS, {})


@router.post(
    "/{project_id}/render",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.Accepted,
    operation_id="startRender",
)
async def start_render(project_id: UUID, container: Deps) -> schemas.Accepted:
    return await _request_step(container, project_id, StepName.RENDER, {})


@router.post(
    "/{project_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.Accepted,
    operation_id="retryStep",
)
async def retry_step(project_id: UUID, container: Deps) -> schemas.Accepted:
    """UI-2: leave FAILED and run the failed step again (PRD 9.1, ADR 0003)."""
    async with container.sessions() as session:
        project = await get_project(session, project_id, lock=True)
        state = retry(state_of(project))  # 409 unless FAILED
        assert state.failed_step is not None  # retry() checks it
        step = state.failed_step
        apply_state(project, replace(state, failed_step=None))
        await session.commit()
    return await _request_step(container, project_id, step, {})


# --- Export: the plan (SCR-8) always, the video (EXP-1) once rendered ----------------------


def _markdown(script: Script, scenes: list[Scene], hook: str | None) -> str:
    lines = [f"# {script.title}", ""]
    if hook:
        lines += [f"**Hook:** {hook}", ""]
    for scene in scenes:
        lines += [f"## Scene {scene.position + 1}", "", scene.narration, ""]
        lines += [f"*Visual:* {scene.visual_description}", ""]
        if scene.on_screen_text:
            lines += [f"*On screen:* {scene.on_screen_text}", ""]
    if script.call_to_action:
        lines += [f"**Call to action:** {script.call_to_action}", ""]
    return "\n".join(lines)


@router.get("/{project_id}/export", response_model=schemas.ExportOut, operation_id="getExport")
async def get_export(project_id: UUID, container: Deps) -> schemas.ExportOut:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        job = await session.scalar(
            select(RenderJob)
            .where(
                RenderJob.project_id == project_id,
                RenderJob.state == StepState.SUCCEEDED.value,
            )
            .order_by(RenderJob.finished_at.desc())
            .limit(1)
        )
        script, scenes = await require_script(session, project_id)
        hook = (
            await session.get(Hook, project.selected_hook_id) if project.selected_hook_id else None
        )
        positions = {scene.id: scene.position for scene in scenes}
        assets = await session.scalars(
            select(Asset).where(Asset.scene_id.in_(positions), Asset.is_selected.is_(True))
        )
        attribution = sorted(
            (
                schemas.Attribution(
                    scene_position=positions[asset.scene_id],
                    author=str(asset.attribution.get("author", "")),
                    page_url=str(asset.attribution.get("page_url", "")),
                )
                for asset in assets
            ),
            key=lambda item: item.scene_position,
        )
    key = job.output_key if job is not None else None
    return schemas.ExportOut(
        video_url=(
            await container.providers.storage.signed_url(key, EXPORT_URL_EXPIRES_S) if key else None
        ),
        video_expires_s=EXPORT_URL_EXPIRES_S if key else None,
        duration_s=job.duration_s if job is not None and key else None,
        script_markdown=_markdown(script, scenes, hook.text if hook else None),
        attribution=attribution,
    )
