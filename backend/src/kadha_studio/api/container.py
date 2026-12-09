"""Everything a route or a light step needs, built once per app (in the lifespan)."""

from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadha_studio.adapters.factory import Providers
from kadha_studio.api.events import EventSender
from kadha_studio.config.settings import ProviderMode, Settings
from kadha_studio.core.errors import ErrorCode, KadhaError


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    sessions: async_sessionmaker[AsyncSession]
    providers: Providers
    events: EventSender

    @property
    def tts_provider_name(self) -> str:
        return "fake" if self.settings.provider_mode is ProviderMode.FAKE else "elevenlabs"

    @property
    def stock_provider_name(self) -> str:
        return "fake" if self.settings.provider_mode is ProviderMode.FAKE else "pexels"


def get_container(request: Request) -> Container:
    container: Container | None = getattr(request.app.state, "container", None)
    if container is None:
        raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "DATABASE_URL is not configured")
    return container
