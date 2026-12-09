"""Deterministic, network-free implementations of every port (PROVIDER_MODE=fake)."""

from kadha_studio.adapters.fakes.llm import FakeLlm
from kadha_studio.adapters.fakes.search import FakeSearch
from kadha_studio.adapters.fakes.stock import FakeStock
from kadha_studio.adapters.fakes.storage import FakeStorage
from kadha_studio.adapters.fakes.tts import FakeTts

__all__ = ["FakeLlm", "FakeSearch", "FakeStock", "FakeStorage", "FakeTts"]
