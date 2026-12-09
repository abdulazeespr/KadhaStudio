"""Topic Research Agent (PRD 10.2, RES-1 to RES-3, RES-6).

1. Planner call: up to 3 queries (about the topic, or open exploration without one).
2. Search them. If the results are thin, one more round of up to 3 gap queries.
3. Synthesizer call on the retrieved snippets only.
4. Drop any source URL not in the results; drop ideas without one or with an excluded title.
"""

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import LlmProvider, SearchProvider, SearchResult
from kadha_studio.prompts.generation import generate_checked
from kadha_studio.prompts.render import Prompt, render
from kadha_studio.prompts.rules import check_research, select_topics
from kadha_studio.prompts.schemas import ResearchGaps, ResearchOutput, ResearchPlan, TopicIdea

MAX_ROUNDS = 2  # RES-3
MAX_QUERIES_PER_ROUND = 3
MAX_SEARCHES = 8
RESULTS_PER_QUERY = 8  # same 1 credit as fewer (basic depth)
# Below this many distinct results after round 1, run the gap round.
ENOUGH_RESULTS = 10
SNIPPET_CHARS = 600
MAX_QUERY_CHARS = 300
EXPLORE_QUERY = "surprising facts and trending questions for short videos this week"

OnQuery = Callable[[str], Awaitable[None]]


@dataclass
class ResearchResult:
    topics: list[TopicIdea]
    queries_run: list[str]
    results: dict[str, SearchResult]  # by URL, in retrieval order
    prompts: list[str] = field(default_factory=list)


def clean_queries(queries: Iterable[str], already_run: Iterable[str], limit: int) -> list[str]:
    """Trimmed, non-empty, not yet run, no duplicates (case-insensitive), at most `limit`."""
    seen = {q.casefold() for q in already_run}
    kept: list[str] = []
    for raw in queries:
        query = " ".join(raw.split())[:MAX_QUERY_CHARS]
        if query and query.casefold() not in seen:
            seen.add(query.casefold())
            kept.append(query)
    return kept[: max(0, limit)]


def _for_prompt(results: dict[str, SearchResult]) -> list[SearchResult]:
    return [r.model_copy(update={"snippet": r.snippet[:SNIPPET_CHARS]}) for r in results.values()]


class _Searcher:
    """Runs searches within the RES-3 budget and reports each query (RES-4)."""

    def __init__(self, search: SearchProvider, on_query: OnQuery) -> None:
        self._search = search
        self._on_query = on_query
        self.queries_run: list[str] = []
        self.results: dict[str, SearchResult] = {}

    @property
    def remaining(self) -> int:
        return MAX_SEARCHES - len(self.queries_run)

    async def round(self, queries: list[str]) -> None:
        for query in queries[: min(MAX_QUERIES_PER_ROUND, self.remaining)]:
            found = await self._search.search(query, max_results=RESULTS_PER_QUERY)
            self.queries_run.append(query)
            for result in found:
                self.results.setdefault(result.url, result)
            await self._on_query(query)


async def run_research(
    llm: LlmProvider,
    search: SearchProvider,
    *,
    topic: str | None,
    language: str,
    exclude_titles: list[str],
    on_query: OnQuery,
) -> ResearchResult:
    prompts: list[Prompt] = []

    plan_prompt = render(
        "research_plan", topic=topic, language=language, exclude_titles=exclude_titles
    )
    prompts.append(plan_prompt)
    plan = await generate_checked(llm, plan_prompt, ResearchPlan, temperature=0.4)
    queries = clean_queries(plan.queries, [], MAX_QUERIES_PER_ROUND) or [topic or EXPLORE_QUERY]

    searcher = _Searcher(search, on_query)
    await searcher.round(queries)

    if MAX_ROUNDS > 1 and len(searcher.results) < ENOUGH_RESULTS and searcher.remaining > 0:
        gaps_prompt = render(
            "research_gaps",
            topic=topic,
            queries_run=searcher.queries_run,
            results=_for_prompt(searcher.results),
        )
        prompts.append(gaps_prompt)
        gaps = await generate_checked(llm, gaps_prompt, ResearchGaps, temperature=0.4)
        await searcher.round(
            clean_queries(gaps.queries, searcher.queries_run, MAX_QUERIES_PER_ROUND)
        )

    if not searcher.results:
        raise KadhaError(
            ErrorCode.PROVIDER_UNAVAILABLE,
            "Search returned no results",
            details={"queries_run": searcher.queries_run},
        )

    retrieved = {url: r.title for url, r in searcher.results.items()}
    synthesis_prompt = render(
        "research_synthesis",
        topic=topic,
        language=language,
        exclude_titles=exclude_titles,
        results=_for_prompt(searcher.results),
    )
    prompts.append(synthesis_prompt)
    output = await generate_checked(
        llm,
        synthesis_prompt,
        ResearchOutput,
        lambda out: check_research(out, retrieved, exclude_titles),
    )
    return ResearchResult(
        topics=select_topics(output, retrieved, exclude_titles),
        queries_run=searcher.queries_run,
        results=searcher.results,
        prompts=[p.ref for p in prompts],
    )
