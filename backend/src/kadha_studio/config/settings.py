"""Typed settings for every environment variable in PRD section 15."""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class AppEnv(StrEnum):
    LOCAL = "local"
    TEST = "test"
    PROD = "prod"


class AuthMode(StrEnum):
    NONE = "none"


class ProviderMode(StrEnum):
    REAL = "real"
    FAKE = "fake"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    app_env: AppEnv = AppEnv.LOCAL
    log_level: str = "INFO"
    auth_mode: AuthMode = AuthMode.NONE
    provider_mode: ProviderMode = ProviderMode.REAL
    frontend_origin: str = "http://localhost:3000"

    database_url: str | None = None

    inngest_dev: bool = True
    inngest_event_key: SecretStr | None = None
    inngest_signing_key: SecretStr | None = None

    s3_endpoint_url: str | None = None
    s3_bucket: str = "kadha-studio"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_region: str = "auto"
    # Used only when S3_ENDPOINT_URL is unset (ADR 0001).
    local_storage_dir: Path = Path(".data/storage")

    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-4-hydrogen"
    gemini_thinking_level: Literal["minimal", "low", "medium", "high"] = "low"
    tavily_api_key: SecretStr | None = None
    elevenlabs_api_key: SecretStr | None = None
    elevenlabs_model: str = "eleven_v4"
    elevenlabs_fallback_model: str = "eleven_multilingual_v2"
    elevenlabs_voice_ids: Annotated[list[str], NoDecode] = Field(default_factory=list)
    pexels_api_key: SecretStr | None = None

    renderer: Literal["remotion", "ffmpeg"] = "remotion"
    remotion_concurrency: int = Field(default=2, ge=1, le=16)
    # The prebuilt bundle; its parent is the renderer project with the Remotion CLI (ADR 0007).
    remotion_bundle_dir: Path = Path("/app/renderer/build")

    max_video_seconds: int = Field(default=90, ge=1, le=90)
    daily_llm_call_limit: int = Field(default=200, ge=0)
    daily_tts_character_limit: int = Field(default=10_000, ge=0)
    daily_render_limit: int = Field(default=20, ge=0)

    @field_validator("elevenlabs_voice_ids", mode="before")
    @classmethod
    def _split_voice_ids(cls, value: object) -> object:
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return value

    @property
    def uses_s3(self) -> bool:
        return bool(self.s3_endpoint_url)

    @property
    def default_voice_id(self) -> str | None:
        return self.elevenlabs_voice_ids[0] if self.elevenlabs_voice_ids else None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
