"""Research step, walking-skeleton version (spec W2 3.3). Week 3 adds the RES-* agent."""

from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.core.domain import StepState
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.core.ports import SearchResult
from kadha_studio.db.models import ResearchRun, Topic
from kadha_studio.db.projects import get_project
from kadha_studio.db.step_runner import StepHandler
from kadha_studio.prompts.schemas import ResearchOutput

EXPLORE_QUERY = "trending short video topics this week"

SYSTEM = (
    "You suggest short-form video topics. Use only the search results given. "
    "Return 5 to 8 ideas, each with a title, an angle, a rationale and source URLs."
)


def _user_prompt(topic: str | None, language: str, results: list[SearchResult]) -> str:
    lines = [f"Topic: {topic or 'open exploration'}", f"Language: {language}", "Results:"]
    lines += [f"- {r.title} ({r.url}): {r.snippet}" for r in results]
    return "\n".join(lines)


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        topic, language = project.topic_input, project.language
    query: str = data.get("query") or topic or EXPLORE_QUERY
    inputs = {"topic_input": topic, "language": language, "query": query}

    async def handler() -> OutputRef:
        async with container.sessions() as session:
            run = ResearchRun(
                project_id=project_id,
                query=data.get("query"),
                state=StepState.RUNNING.value,
                queries_run=[],
            )
            session.add(run)
            await session.commit()
            try:
                results = await container.providers.search.search(query)
                run.queries_run = [query]
                await session.commit()
                output = await container.providers.llm.generate(
                    system=SYSTEM,
                    user=_user_prompt(topic, language, results),
                    schema=ResearchOutput,
                )
            except Exception:
                run.state = StepState.FAILED.value
                await session.commit()
                raise
            titles = {r.url: r.title for r in results}
            for rank, idea in enumerate(output.topics):
                session.add(
                    Topic(
                        project_id=project_id,
                        research_run_id=run.id,
                        title=idea.title,
                        angle=idea.angle,
                        rationale=idea.rationale,
                        sources=[
                            {"title": titles[url], "url": url}
                            for url in idea.source_urls
                            if url in titles  # RES-2: only URLs from this run's results
                        ],
                        rank=rank,
                        is_custom=False,
                    )
                )
            run.state = StepState.SUCCEEDED.value
            await session.commit()
            return {"research_run_id": str(run.id)}

    return inputs, handler
