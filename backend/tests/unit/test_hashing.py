from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import BaseModel

from kadha_studio.core.domain import StepName
from kadha_studio.core.hashing import canonical_json, input_hash


class Sample(BaseModel):
    text: str
    n: int


def test_key_order_does_not_matter() -> None:
    assert input_hash({"a": 1, "b": [1, 2]}) == input_hash({"b": [1, 2], "a": 1})


def test_list_order_matters() -> None:
    assert input_hash([1, 2]) != input_hash([2, 1])


def test_sets_are_order_independent() -> None:
    assert input_hash({"k": {"x", "y", "z"}}) == input_hash({"k": {"z", "y", "x"}})


def test_compact_and_unicode_preserved() -> None:
    assert canonical_json({"b": "കഥ", "a": [1, 2]}) == '{"a":[1,2],"b":"കഥ"}'


def test_supports_models_enums_uuids_datetimes_bytes() -> None:
    value = {
        "model": Sample(text="hi", n=1),
        "step": StepName.RENDER,
        "id": UUID("00000000-0000-4000-8000-000000000001"),
        "at": datetime(2026, 12, 9, tzinfo=UTC),
        "audio": b"\x00\x01",
    }
    first = canonical_json(value)
    assert '"step":"render"' in first
    assert '"model":{"n":1,"text":"hi"}' in first
    assert canonical_json(value) == first


def test_hash_is_sha256_hex() -> None:
    digest = input_hash({"a": 1})
    assert len(digest) == 64
    assert int(digest, 16) >= 0


def test_rejects_unknown_types() -> None:
    with pytest.raises(TypeError):
        canonical_json({"x": object()})


def test_rejects_nan() -> None:
    with pytest.raises(ValueError, match="Out of range"):
        canonical_json({"x": float("nan")})
