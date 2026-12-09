"""Deterministic LLM: returns a JSON fixture per output schema, keyed by the schema class name."""

import json
from importlib import resources
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from kadha_studio.core.errors import ErrorCode, KadhaError

T = TypeVar("T", bound=BaseModel)

_FIXTURE_PACKAGE = "kadha_studio.adapters.fakes.fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    path = resources.files(_FIXTURE_PACKAGE).joinpath(f"{name}.json")
    if not path.is_file():
        raise FileNotFoundError(name)
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


class FakeLlm:
    def __init__(self, overrides: dict[str, dict[str, Any]] | None = None) -> None:
        self._overrides = overrides or {}
        self.calls: list[tuple[str, str, str]] = []  # (schema, system, user)

    async def generate(
        self, *, system: str, user: str, schema: type[T], temperature: float = 0.7
    ) -> T:
        name = schema.__name__
        self.calls.append((name, system, user))
        try:
            payload = self._overrides.get(name) or load_fixture(name)
        except FileNotFoundError as exc:
            raise KadhaError(
                ErrorCode.INVALID_MODEL_OUTPUT, f"FakeLlm has no fixture for schema {name}"
            ) from exc
        try:
            return schema.model_validate(payload)
        except ValidationError as exc:
            raise KadhaError(
                ErrorCode.INVALID_MODEL_OUTPUT, f"Fixture for {name} does not match schema"
            ) from exc
