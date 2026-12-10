import pytest
from pydantic import ValidationError

from kadha_studio.adapters.elevenlabs_tts import ElevenLabsTts
from kadha_studio.adapters.factory import build_providers, build_storage
from kadha_studio.adapters.fakes import FakeLlm, FakeStorage
from kadha_studio.adapters.gemini_llm import GeminiLlm
from kadha_studio.adapters.missing_key import MissingKeyStock, MissingKeyTts
from kadha_studio.adapters.pexels_media import PexelsMedia
from kadha_studio.adapters.s3_storage import S3Storage
from kadha_studio.adapters.tavily_search import TavilySearch
from kadha_studio.config.settings import ProviderMode, Settings
from kadha_studio.core.errors import ErrorCode, KadhaError


def test_defaults_match_prd_section_15() -> None:
    s = Settings(_env_file=None, provider_mode=ProviderMode.REAL)
    assert s.auth_mode == "none"
    assert s.gemini_model == "gemini-4-hydrogen"
    assert s.elevenlabs_model == "eleven_v4"
    assert s.elevenlabs_fallback_model == "eleven_multilingual_v2"
    assert s.s3_region == "auto"
    assert s.max_video_seconds == 90
    assert s.daily_llm_call_limit == 200
    assert s.daily_tts_character_limit == 10_000
    assert s.daily_render_limit == 20


def test_voice_ids_split_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEVENLABS_VOICE_IDS", "voiceA, voiceB,,")
    s = Settings(_env_file=None)
    assert s.elevenlabs_voice_ids == ["voiceA", "voiceB"]
    assert s.default_voice_id == "voiceA"


def test_secrets_are_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret")
    s = Settings(_env_file=None)
    assert "super-secret" not in repr(s)
    assert s.gemini_api_key is not None
    assert s.gemini_api_key.get_secret_value() == "super-secret"


def test_video_cap_cannot_exceed_90() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_video_seconds=120)


def test_storage_selection(tmp_path: object) -> None:
    assert isinstance(build_storage(Settings(_env_file=None)), FakeStorage)
    s3 = Settings(_env_file=None, s3_endpoint_url="http://minio:9000")
    assert isinstance(build_storage(s3), S3Storage)


def test_fake_mode_wires_fakes() -> None:
    providers = build_providers(Settings(_env_file=None, provider_mode=ProviderMode.FAKE))
    assert isinstance(providers.llm, FakeLlm)


def test_real_mode_needs_gemini_and_tavily_keys() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY, TAVILY_API_KEY"):
        build_providers(Settings(_env_file=None, provider_mode=ProviderMode.REAL))


def test_real_mode_wires_the_real_adapters() -> None:
    providers = build_providers(
        Settings(
            _env_file=None,
            provider_mode=ProviderMode.REAL,
            gemini_api_key="g-test",
            tavily_api_key="t-test",
            elevenlabs_api_key="e-test",
            elevenlabs_voice_ids="v1,v2",
            pexels_api_key="p-test",
        )
    )
    assert isinstance(providers.llm, GeminiLlm)
    assert isinstance(providers.search, TavilySearch)
    assert isinstance(providers.tts, ElevenLabsTts)
    assert isinstance(providers.stock, PexelsMedia)


async def test_real_mode_without_voice_or_footage_keys_fails_only_those_steps() -> None:
    providers = build_providers(
        Settings(
            _env_file=None,
            provider_mode=ProviderMode.REAL,
            gemini_api_key="g-test",
            tavily_api_key="t-test",
            elevenlabs_api_key="",
            pexels_api_key="  ",
        )
    )
    assert isinstance(providers.llm, GeminiLlm)
    assert isinstance(providers.tts, MissingKeyTts)
    assert isinstance(providers.stock, MissingKeyStock)
    with pytest.raises(KadhaError) as caught:
        await providers.tts.synthesize(text="hi", language="en", voice_id="v")
    assert caught.value.code is ErrorCode.PROVIDER_REJECTED
    assert not caught.value.retryable
    assert "ELEVENLABS_API_KEY" in caught.value.message
    with pytest.raises(KadhaError) as caught:
        await providers.stock.search("octopus", kind="video")
    assert "PEXELS_API_KEY" in caught.value.message
