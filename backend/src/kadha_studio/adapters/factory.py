"""Wires adapters to ports from settings (PROVIDER_MODE, spec W1 section 3.4)."""

from dataclasses import dataclass

from kadha_studio.adapters.fakes import FakeLlm, FakeSearch, FakeStock, FakeStorage, FakeTts
from kadha_studio.adapters.s3_storage import S3Storage
from kadha_studio.config.settings import ProviderMode, Settings
from kadha_studio.core.ports import (
    LlmProvider,
    SearchProvider,
    StockMediaProvider,
    StorageProvider,
    TtsProvider,
)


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


def build_providers(settings: Settings) -> Providers:
    storage = build_storage(settings)
    if settings.provider_mode is ProviderMode.FAKE:
        return Providers(
            llm=FakeLlm(), search=FakeSearch(), tts=FakeTts(), stock=FakeStock(), storage=storage
        )
    raise NotImplementedError(
        "Real LLM, search, TTS and stock adapters arrive in weeks 3 and 5 (PRD section 18). "
        "Set PROVIDER_MODE=fake until then."
    )
