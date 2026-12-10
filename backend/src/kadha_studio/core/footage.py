"""Stock footage ranking by fit (AST-1, spec W5 3.4.2). Pure functions, no I/O."""

from collections.abc import Sequence

from kadha_studio.core.ports import StockAsset

MIN_WIDTH = 720
MAX_CANDIDATES = 6


def rank_candidates(
    assets: Sequence[StockAsset], *, min_duration_s: float = 0.0, limit: int = MAX_CANDIDATES
) -> list[StockAsset]:
    """Portrait results only, best fit first: wide enough, then long enough, then search order.

    Python's sort is stable, so equal results keep the provider's relevance order.
    """
    portrait = [a for a in assets if a.height > a.width]

    def fit(asset: StockAsset) -> tuple[bool, bool]:
        too_narrow = asset.width < MIN_WIDTH
        too_short = asset.duration_s is not None and asset.duration_s < min_duration_s
        return too_narrow, too_short

    return sorted(portrait, key=fit)[:limit]
