import pytest
from pydantic import ValidationError

from kadha_studio.adapters.factory import build_providers, build_storage
from kadha_studio.adapters.fakes import FakeLlm, FakeStorage
from kadha_studio.adapters.s3_storage import S3Storage
from kadha_studio.config.settings import ProviderMode, Settings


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


def test_real_mode_not_available_yet() -> None:
    with pytest.raises(NotImplementedError):
        build_providers(Settings(_env_file=None, provider_mode=ProviderMode.REAL))
