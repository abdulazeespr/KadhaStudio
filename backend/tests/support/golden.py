"""Golden-file comparison. Update after an intended change with `UPDATE_SNAPSHOTS=1`."""

import json
import os
from pathlib import Path
from typing import Any

SNAPSHOTS = Path(__file__).parents[1] / "unit" / "snapshots"


def as_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def assert_golden(path: Path, actual: str) -> None:
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8")
    assert path.exists(), f"No golden file {path.name}; run with UPDATE_SNAPSHOTS=1"
    assert actual == path.read_text(encoding="utf-8")
