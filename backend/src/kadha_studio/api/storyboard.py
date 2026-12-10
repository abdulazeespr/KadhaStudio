"""Storyboard editing (SCR-5 to SCR-7, ADR 0003).

Every change saves the next script version from the latest one; saved versions never change.
Scene ids in the path belong to the latest version.
"""

from collections.abc import Callable
from dataclasses import replace
from uuid import UUID

from fastapi import APIRouter, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.api import schemas
from kadha_studio.api.projects import Deps
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.lines import Line, narration_of, single_line, single_problems
from kadha_studio.core.state_machine import script_edited
from kadha_studio.core.text import ensure_opening, estimate_seconds
from kadha_studio.db.models import Hook, Scene, Script
from kadha_studio.db.projects import (
    apply_state,
    ensure_editable,
    get_project,
    require_script,
    scenes_of,
    state_of,
)
from kadha_studio.db.scripts import SceneValues, add_script_version
from kadha_studio.prompts.generation import generate_checked
from kadha_studio.prompts.render import render
from kadha_studio.prompts.rules import check_scene
from kadha_studio.prompts.schemas import SceneDraft

router = APIRouter(prefix="/projects", tags=["storyboard"])

MIN_SCENES = 3  # SCR-7
MIN_EST_S = 1.0

Change = Callable[[list[Scene]], list[SceneValues]]


async def script_out(session: AsyncSession, script: Script) -> schemas.ScriptOut:
    scenes = await scenes_of(session, script.id)
    return schemas.ScriptOut(
        id=script.id,
        version=script.version,
        title=script.title,
        language=script.language,
        call_to_action=script.call_to_action,
        est_total_seconds=script.est_total_seconds,
        scenes=[schemas.SceneOut.model_validate(scene) for scene in scenes],
    )


def _index(scenes: list[Scene], scene_id: UUID) -> int:
    for i, scene in enumerate(scenes):
        if scene.id == scene_id:
            return i
    raise KadhaError(
        ErrorCode.NOT_FOUND,
        f"Scene {scene_id} is not in the latest script version; reload the script",
    )


async def _save(
    container: Deps, project_id: UUID, change: Change, *, expect_version: int | None = None
) -> schemas.ScriptOut:
    """Lock the project, apply `change` to the latest scenes, save them as a new version."""
    async with container.sessions() as session:
        project = await get_project(session, project_id, lock=True)
        await ensure_editable(session, project_id)
        script, scenes = await require_script(session, project_id)
        if expect_version is not None and script.version != expect_version:
            raise KadhaError(
                ErrorCode.INVALID_STATE,
                "The script changed while the scene was regenerating; try again",
                details={"version": script.version},
            )
        new = await add_script_version(
            session,
            project_id,
            title=script.title,
            language=script.language,
            call_to_action=script.call_to_action,
            scenes=change(scenes),
        )
        apply_state(project, script_edited(state_of(project)))
        await session.commit()
        return await script_out(session, new)


# --- SCR-5: edit, and the lock flag --------------------------------------------------------


def _requested_lines(body: schemas.SceneEdit) -> tuple[Line, ...] | None:
    """The scene's new lines from `narration` or `lines`; every project is a Single for now."""
    if body.narration is not None:
        return single_line(body.narration)
    if body.lines is None:
        return None
    lines = tuple(Line(speaker=line.speaker, text=line.text.strip()) for line in body.lines)
    problems = single_problems(lines)
    if problems:
        raise KadhaError(ErrorCode.VALIDATION_ERROR, "; ".join(problems))
    return lines


@router.patch(
    "/{project_id}/scenes/{scene_id}", response_model=schemas.ScriptOut, operation_id="editScene"
)
async def edit_scene(
    project_id: UUID, scene_id: UUID, body: schemas.SceneEdit, container: Deps
) -> schemas.ScriptOut:
    def change(scenes: list[Scene]) -> list[SceneValues]:
        values = [SceneValues.of(s) for s in scenes]
        i = _index(scenes, scene_id)
        edit = values[i]
        fields = body.model_fields_set
        lines = _requested_lines(body)
        if lines is not None and lines != edit.lines:
            # Speaking time follows the words (PRD 13.2); voiceover replaces it later.
            edit = replace(
                edit,
                lines=lines,
                est_duration_s=max(MIN_EST_S, estimate_seconds(narration_of(lines))),
            )
        if "visual_description" in fields and body.visual_description is not None:
            edit = replace(edit, visual_description=body.visual_description.strip())
        if "on_screen_text" in fields:
            edit = replace(edit, on_screen_text=(body.on_screen_text or "").strip() or None)
        if body.locked is not None:
            edit = replace(edit, locked=body.locked)
        values[i] = edit
        return values

    return await _save(container, project_id, change)


# --- SCR-7: delete and reorder -------------------------------------------------------------


@router.delete(
    "/{project_id}/scenes/{scene_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    operation_id="deleteScene",
)
async def delete_scene(project_id: UUID, scene_id: UUID, container: Deps) -> Response:
    def change(scenes: list[Scene]) -> list[SceneValues]:
        i = _index(scenes, scene_id)
        if len(scenes) <= MIN_SCENES:
            raise KadhaError(
                ErrorCode.VALIDATION_ERROR,
                f"A script keeps at least {MIN_SCENES} scenes",
                details={"scenes": len(scenes)},
            )
        return [SceneValues.of(s) for j, s in enumerate(scenes) if j != i]

    await _save(container, project_id, change)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/scenes/reorder", response_model=schemas.ScriptOut, operation_id="reorderScenes"
)
async def reorder_scenes(
    project_id: UUID, body: schemas.SceneReorder, container: Deps
) -> schemas.ScriptOut:
    def change(scenes: list[Scene]) -> list[SceneValues]:
        by_id = {s.id: s for s in scenes}
        if len(body.scene_ids) != len(scenes) or set(body.scene_ids) != set(by_id):
            raise KadhaError(
                ErrorCode.VALIDATION_ERROR,
                "scene_ids must list every scene of the latest script version exactly once",
            )
        return [SceneValues.of(by_id[scene_id]) for scene_id in body.scene_ids]

    return await _save(container, project_id, change)


# --- SCR-6: regenerate one scene -----------------------------------------------------------


@router.post(
    "/{project_id}/scenes/{scene_id}/regenerate",
    response_model=schemas.ScriptOut,
    operation_id="regenerateScene",
)
async def regenerate_scene(
    project_id: UUID, scene_id: UUID, body: schemas.SceneRegenerate, container: Deps
) -> schemas.ScriptOut:
    """One LLM call while the request waits (ADR 0003); locked scenes are refused."""
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        await ensure_editable(session, project_id)
        script, scenes = await require_script(session, project_id)
        i = _index(scenes, scene_id)
        if scenes[i].locked:
            raise KadhaError(ErrorCode.INVALID_STATE, "Unlock the scene before regenerating it")
        hook = (
            await session.get(Hook, project.selected_hook_id)
            if i == 0 and project.selected_hook_id
            else None
        )
        snapshot = [SceneValues.of(s) for s in scenes]
        version, title, language = script.version, script.title, script.language

    current = snapshot[i]
    hook_text = hook.text if hook else None
    prompt = render(
        "scene",
        language=language,
        title=title,
        scenes=snapshot,
        position=i,
        current=current,
        target_s=round(current.est_duration_s),
        hook=hook_text,
        instruction=(body.instruction or "").strip() or None,
    )
    draft = await generate_checked(
        container.providers.llm,
        prompt,
        SceneDraft,
        lambda scene: check_scene(scene, i + 1),
        temperature=0.9,
    )
    narration = draft.narration.strip()
    if hook_text:
        narration = ensure_opening(narration, hook_text)
    fresh = SceneValues(
        lines=single_line(narration),
        visual_description=draft.visual_description.strip(),
        on_screen_text=(draft.on_screen_text or "").strip() or None,
        search_keywords=[k.strip() for k in draft.search_keywords if k.strip()],
        est_duration_s=draft.est_duration_s,
        locked=False,
    )

    def change(scenes: list[Scene]) -> list[SceneValues]:
        values = [SceneValues.of(s) for s in scenes]  # locked scenes copied unchanged
        values[_index(scenes, scene_id)] = fresh
        return values

    return await _save(container, project_id, change, expect_version=version)
