"""Deterministic search: the same 8 results for every query. Records queries (RES-3 tests)."""

from kadha_studio.core.ports import SearchResult

FAKE_RESULTS: tuple[SearchResult, ...] = tuple(
    SearchResult(
        title=f"Fake result {i}",
        url=f"https://example.com/kadha/{i}",
        snippet=f"Snippet {i}: a short, deterministic passage used in tests.",
    )
    for i in range(1, 9)
)


class FakeSearch:
    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, *, max_results: int = 8) -> list[SearchResult]:
        self.queries.append(query)
        return list(FAKE_RESULTS[: max(0, max_results)])
