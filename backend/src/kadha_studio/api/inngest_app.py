"""Inngest client for light pipeline steps. Functions are registered from week 2."""

from typing import Any

import inngest

from kadha_studio.config.settings import Settings

API_APP_ID = "kadha-api"


def build_client(settings: Settings) -> inngest.Inngest:
    return inngest.Inngest(
        app_id=API_APP_ID,
        is_production=not settings.inngest_dev,
        event_key=(
            settings.inngest_event_key.get_secret_value() if settings.inngest_event_key else None
        ),
        signing_key=(
            settings.inngest_signing_key.get_secret_value()
            if settings.inngest_signing_key
            else None
        ),
    )


def functions() -> list[Any]:
    """Inngest functions served by the API: research, script, voiceover, assets (week 2+)."""
    return []
