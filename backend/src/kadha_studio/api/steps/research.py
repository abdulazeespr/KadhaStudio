"""Research step (PRD 9.2, RES-1 to RES-6). The agent itself is in `research_agent`."""

from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.api.steps.research_agent import run_research
from kadha_studio.core.domain import StepState
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.db.models import ResearchRun, Topic
from kadha_studio.db.projects import get_project
from kadha_studio.db.step_runner import StepHandler
from kadha_studio.prompts.render import VERSIONS

PROMPTS = ("research_plan", "research_gaps", "research_synthesis")


def _exclude_titles(data: dict[str, Any]) -> list[str]:
    titles = {" ".join(str(t).split()) for t in data.get("exclude_titles") or []}
    return sorted(t for t in titles if t)


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        topic_input, language = project.topic_input, project.language
    query: str | None = data.get("query") or None
    topic = query or topic_input  # RES-1: None means open exploration
    exclude = _exclude_titles(data)
    inputs = {
        "topic": topic,
        "language": language,
        "exclude_titles": exclude,
        "prompts": {name: VERSIONS[name] for name in PROMPTS},
    }

    async def handler() -> OutputRef:
        async with container.sessions() as session:
            run = ResearchRun(
                project_id=project_id,
                query=query,
                state=StepState.RUNNING.value,
                queries_run=[],
            )
            session.add(run)
            await session.commit()

            async def on_query(q: str) -> None:  # RES-4: visible while the run is active
                run.queries_run = [*run.queries_run, q]
                await session.commit()

            try:
                result = await run_research(
                    container.providers.llm,
                    container.providers.search,
                    topic=topic,
                    language=language,
                    exclude_titles=exclude,
                    on_query=on_query,
                )
            except Exception:
                run.state = StepState.FAILED.value
                await session.commit()
                raise
            for rank, idea in enumerate(result.topics):
                session.add(
                    Topic(
                        project_id=project_id,
                        research_run_id=run.id,
                        title=idea.title,
                        angle=idea.angle,
                        rationale=idea.rationale,
                        sources=[
                            {"title": result.results[url].title, "url": url}
                            for url in idea.source_urls
                        ],
                        rank=rank,
                        is_custom=False,
                    )
                )
            run.state = StepState.SUCCEEDED.value
            await session.commit()
            return {"research_run_id": str(run.id)}

    return inputs, handler
