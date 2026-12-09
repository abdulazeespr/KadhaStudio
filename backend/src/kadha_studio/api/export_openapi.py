"""Write the OpenAPI schema for the web client: `python -m kadha_studio.api.export_openapi PATH`."""

import json
import sys
from pathlib import Path

from kadha_studio.api.health import HealthChecks
from kadha_studio.api.main import create_app
from kadha_studio.config.settings import Settings


async def _unused() -> None:
    raise NotImplementedError


def main() -> None:
    app = create_app(Settings(), health_checks=HealthChecks(database=_unused, storage=_unused))
    schema = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(schema, encoding="utf-8")
    else:
        sys.stdout.write(schema)


if __name__ == "__main__":
    main()
