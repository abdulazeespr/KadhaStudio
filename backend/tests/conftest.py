import os

import pytest

# Tests never read a developer's .env or real keys (SC-5).
for _name in [
    k
    for k in os.environ
    if k.startswith(("GEMINI_", "TAVILY_", "ELEVENLABS_", "PEXELS_", "S3_", "DATABASE_URL"))
]:
    del os.environ[_name]
os.environ["APP_ENV"] = "test"
os.environ["PROVIDER_MODE"] = "fake"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--live", action="store_true", help="run tests that call real providers")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--live"):
        return
    skip_live = pytest.mark.skip(reason="needs --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)
