"""Versioned prompt templates (PRD 13.2): `prompts/<name>/v<N>.md`, Jinja2.

A template holds the system message, a line `===USER===`, then the user message.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

_DIR = Path(__file__).parent
_SPLIT = "===USER==="

_env = Environment(
    loader=FileSystemLoader(_DIR),
    undefined=StrictUndefined,
    autoescape=False,  # noqa: S701 - plain-text prompts, never HTML
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=False,
)


@dataclass(frozen=True, slots=True)
class Prompt:
    name: str
    version: int
    system: str
    user: str

    @property
    def ref(self) -> str:
        """Stable id, part of step inputs so a new prompt version changes the hash."""
        return f"{self.name}/v{self.version}"


# Versions in use. A new version is a new file; bump it here.
VERSIONS: dict[str, int] = {
    "research_plan": 1,
    "research_gaps": 1,
    "research_synthesis": 1,
    "hooks": 1,
    "script": 1,
    "scene": 1,
}


def render(name: str, version: int | None = None, **context: Any) -> Prompt:
    version = version or VERSIONS[name]
    text = _env.get_template(f"{name}/v{version}.md").render(**context)
    system, sep, user = text.partition(_SPLIT)
    if not sep:
        raise ValueError(f"Prompt {name}/v{version} has no {_SPLIT} line")
    return Prompt(name=name, version=version, system=system.strip(), user=user.strip())
