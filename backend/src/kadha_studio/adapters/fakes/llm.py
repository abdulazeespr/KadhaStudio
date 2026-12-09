"""Deterministic LLM: returns a JSON fixture per output schema, keyed by the schema class name.

A fixture (or an override) may be a list of payloads: calls for that schema take them in
order and start again after the last. This lets "more ideas" return new titles (RES-6) and
lets tests script a bad answer followed by a good one (PRD 13.2 retry).
"""

import json
from collections import defaultdict
from importlib import resources
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from kadha_studio.core.errors import ErrorCode, KadhaError

T = TypeVar("T", bound=BaseModel)

_FIXTURE_PACKAGE = "kadha_studio.adapters.fakes.fixtures"

Payload = dict[str, Any]


def load_fixture(name: str) -> Payload | list[Payload]:
    path = resources.files(_FIXTURE_PACKAGE).joinpath(f"{name}.json")
    if not path.is_file():
        raise FileNotFoundError(name)
    data: Payload | list[Payload] = json.loads(path.read_text(encoding="utf-8"))
    return data


class FakeLlm:
    def __init__(self, overrides: dict[str, Payload | list[Payload]] | None = None) -> None:
        self._overrides = overrides or {}
        self._served: defaultdict[str, int] = defaultdict(int)
        self.calls: list[tuple[str, str, str]] = []  # (schema, system, user)

    def _next(self, name: str) -> Payload:
        source = self._overrides.get(name) or load_fixture(name)
        if isinstance(source, dict):
            return source
        index = self._served[name] % len(source)
        self._served[name] += 1
        return source[index]

    async def generate(
        self, *, system: str, user: str, schema: type[T], temperature: float = 0.7
    ) -> T:
        name = schema.__name__
        self.calls.append((name, system, user))
        try:
            payload = self._next(name)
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
