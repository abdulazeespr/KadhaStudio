"""Wires adapters to ports from settings (PROVIDER_MODE, spec W1 section 3.4)."""

from dataclasses import dataclass

import structlog
from pydantic import SecretStr

from kadha_studio.adapters.elevenlabs_tts import ElevenLabsTts
from kadha_studio.adapters.fakes import FakeLlm, FakeSearch, FakeStock, FakeStorage, FakeTts
from kadha_studio.adapters.gemini_llm import GeminiLlm
from kadha_studio.adapters.missing_key import MissingKeyStock, MissingKeyTts
from kadha_studio.adapters.pexels_media import PexelsMedia
from kadha_studio.adapters.s3_storage import S3Storage
from kadha_studio.adapters.tavily_search import TavilySearch
from kadha_studio.config.settings import ProviderMode, Settings
from kadha_studio.core.ports import (
    LlmProvider,
    SearchProvider,
    StockMediaProvider,
    StorageProvider,
    TtsProvider,
)

log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Providers:
    llm: LlmProvider
    search: SearchProvider
    tts: TtsProvider
    stock: StockMediaProvider
    storage: StorageProvider


def build_storage(settings: Settings) -> StorageProvider:
    if settings.s3_endpoint_url:
        return S3Storage(
            endpoint_url=settings.s3_endpoint_url,
            bucket=settings.s3_bucket,
            access_key_id=(
                settings.s3_access_key_id.get_secret_value() if settings.s3_access_key_id else None
            ),
            secret_access_key=(
                settings.s3_secret_access_key.get_secret_value()
                if settings.s3_secret_access_key
                else None
            ),
            region=settings.s3_region,
        )
    return FakeStorage(settings.local_storage_dir)


def _secret(value: SecretStr | None) -> str:
    return value.get_secret_value().strip() if value else ""


def build_providers(settings: Settings) -> Providers:
    storage = build_storage(settings)
    if settings.provider_mode is ProviderMode.FAKE:
        return Providers(
            llm=FakeLlm(), search=FakeSearch(), tts=FakeTts(), stock=FakeStock(), storage=storage
        )
    keys = {
        "GEMINI_API_KEY": _secret(settings.gemini_api_key),
        "TAVILY_API_KEY": _secret(settings.tavily_api_key),
    }
    missing = [name for name, value in keys.items() if not value]
    if missing:
        raise ValueError(
            f"PROVIDER_MODE=real needs {', '.join(missing)}. Set it, or use PROVIDER_MODE=fake."
        )
    return Providers(
        llm=GeminiLlm(
            api_key=keys["GEMINI_API_KEY"],
            model=settings.gemini_model,
            thinking_level=settings.gemini_thinking_level,
        ),
        search=TavilySearch(api_key=keys["TAVILY_API_KEY"]),
        tts=_tts(settings),
        stock=_stock(settings),
        storage=storage,
    )


def _tts(settings: Settings) -> TtsProvider:
    """ElevenLabs when its key and voices are set; otherwise voiceover fails clearly."""
    key = _secret(settings.elevenlabs_api_key)
    if not key or not settings.elevenlabs_voice_ids:
        log.warning("provider_key_missing", provider="elevenlabs", step="voiceover")
        return MissingKeyTts()
    return ElevenLabsTts(
        api_key=key,
        model=settings.elevenlabs_model,
        fallback_model=settings.elevenlabs_fallback_model,
    )


def _stock(settings: Settings) -> StockMediaProvider:
    """Pexels when its key is set; otherwise the footage step fails clearly."""
    key = _secret(settings.pexels_api_key)
    if not key:
        log.warning("provider_key_missing", provider="pexels", step="assets")
        return MissingKeyStock()
    return PexelsMedia(api_key=key)
