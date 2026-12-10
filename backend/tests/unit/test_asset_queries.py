"""Search query order for footage (AST-1, spec W5 3.4.1)."""

import pytest

from kadha_studio.api.steps.assets import search_queries


@pytest.mark.parametrize(
    ("keywords", "queries"),
    [
        (["octopus", "coral reef", "deep sea"], ["octopus coral reef", "octopus"]),
        (["octopus"], ["octopus"]),
        ([" octopus ", "", "reef"], ["octopus reef", "octopus"]),
        ([], []),
        (["  "], []),
    ],
)
def test_two_keywords_then_the_first(keywords: list[str], queries: list[str]) -> None:
    assert search_queries(keywords) == queries
