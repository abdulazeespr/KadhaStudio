"""Topic Research Agent with fakes (RES-1, RES-2, RES-3, RES-4, RES-6)."""

import pytest

from kadha_studio.adapters.fakes import FakeLlm, FakeSearch
from kadha_studio.api.steps.research_agent import (
    EXPLORE_QUERY,
    MAX_SEARCHES,
    clean_queries,
    run_research,
)
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import SearchResult


class Recorder:
    def __init__(self) -> None:
        self.seen: list[str] = []

    async def __call__(self, query: str) -> None:
        self.seen.append(query)


class ManyResultsSearch(FakeSearch):
    """A distinct page per query, so round 1 can already be enough."""

    async def search(self, query: str, *, max_results: int = 8) -> list[SearchResult]:
        await super().search(query, max_results=max_results)
        n = len(self.queries)
        return [
            SearchResult(title=f"{query} {i}", url=f"https://example.com/kadha/{i}", snippet="s")
            for i in range((n - 1) * 8 + 1, n * 8 + 1)
        ][:max_results]


@pytest.mark.parametrize("topic", ["octopus hearts", None])
async def test_returns_ideas_with_and_without_a_topic(topic: str | None) -> None:
    llm, search = FakeLlm(), FakeSearch()
    result = await run_research(
        llm, search, topic=topic, language="en", exclude_titles=[], on_query=Recorder()
    )
    assert 5 <= len(result.topics) <= 8  # RES-1, RES-2
    planner_user = llm.calls[0][2]
    if topic:
        assert f"Topic: {topic}" in planner_user
    else:
        assert "No topic was given" in planner_user


async def test_every_source_url_comes_from_this_runs_results() -> None:
    llm = FakeLlm(
        {
            "ResearchOutput": {
                "topics": [
                    {
                        "title": f"Idea {i}",
                        "angle": "a",
                        "rationale": "r",
                        "source_urls": [f"https://example.com/kadha/{i}", "https://made.up/x"],
                    }
                    for i in range(1, 7)
                ]
            }
        }
    )
    result = await run_research(
        llm, FakeSearch(), topic="t", language="en", exclude_titles=[], on_query=Recorder()
    )
    retrieved = set(result.results)
    for topic in result.topics:
        assert topic.source_urls
        assert set(topic.source_urls) <= retrieved  # RES-2


async def test_search_budget_is_never_exceeded() -> None:
    many = {"queries": [f"query {i}" for i in range(10)]}
    llm = FakeLlm(
        {"ResearchPlan": many, "ResearchGaps": {"queries": [f"gap {i}" for i in range(10)]}}
    )
    search, recorder = FakeSearch(), Recorder()
    await run_research(llm, search, topic="t", language="en", exclude_titles=[], on_query=recorder)
    assert len(search.queries) <= MAX_SEARCHES  # RES-3
    assert len(search.queries) == 6  # 2 rounds x 3 queries
    assert search.queries[:3] == ["query 0", "query 1", "query 2"]
    assert recorder.seen == search.queries  # RES-4: every query reported as it runs


async def test_second_round_only_when_results_are_thin() -> None:
    llm, search = FakeLlm(), ManyResultsSearch()
    result = await run_research(
        llm, search, topic="t", language="en", exclude_titles=[], on_query=Recorder()
    )
    assert len(search.queries) == 3
    assert "ResearchGaps" not in [c[0] for c in llm.calls]
    assert result.queries_run == search.queries


async def test_gap_round_runs_only_new_queries() -> None:
    plan = {"queries": ["a", "b"]}
    llm = FakeLlm({"ResearchPlan": plan, "ResearchGaps": {"queries": ["A ", "c"]}})
    search = FakeSearch()
    await run_research(
        llm, search, topic="t", language="en", exclude_titles=[], on_query=Recorder()
    )
    assert search.queries == ["a", "b", "c"]


async def test_empty_plan_falls_back_to_the_topic_or_explore_query() -> None:
    llm = FakeLlm({"ResearchPlan": {"queries": ["  "]}, "ResearchGaps": {"queries": []}})
    search = FakeSearch()
    await run_research(
        llm, search, topic=None, language="en", exclude_titles=[], on_query=Recorder()
    )
    assert search.queries == [EXPLORE_QUERY]


async def test_more_ideas_excludes_titles_already_shown() -> None:
    llm = FakeLlm()
    first = await run_research(
        llm, FakeSearch(), topic="t", language="en", exclude_titles=[], on_query=Recorder()
    )
    shown = [t.title for t in first.topics]
    second = await run_research(
        llm, FakeSearch(), topic="t", language="en", exclude_titles=shown, on_query=Recorder()
    )
    assert len(second.topics) >= 5
    assert not {t.title for t in second.topics} & set(shown)  # RES-6
    assert shown[0] in llm.calls[-1][2]  # the synthesizer was told what to avoid


async def test_no_results_is_an_error() -> None:
    class EmptySearch(FakeSearch):
        async def search(self, query: str, *, max_results: int = 8) -> list[SearchResult]:
            await super().search(query, max_results=max_results)
            return []

    with pytest.raises(KadhaError) as caught:
        await run_research(
            FakeLlm(),
            EmptySearch(),
            topic="t",
            language="en",
            exclude_titles=[],
            on_query=Recorder(),
        )
    assert caught.value.code is ErrorCode.PROVIDER_UNAVAILABLE


def test_clean_queries() -> None:
    assert clean_queries([" a  b ", "A B", "", "c", "d", "e"], ["c"], 3) == ["a b", "d", "e"]
