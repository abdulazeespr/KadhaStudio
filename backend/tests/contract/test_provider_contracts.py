"""Shared contracts for LLM, search, TTS and stock ports (W1-AC5).

Real adapters are further subclasses marked `@pytest.mark.live`
(week 3: Gemini, Tavily; week 5: ElevenLabs, Pexels).
"""

import io
import wave

import pytest
from pydantic import BaseModel, SecretStr

from kadha_studio.adapters.elevenlabs_tts import ElevenLabsTts
from kadha_studio.adapters.fakes import FakeLlm, FakeSearch, FakeStock, FakeTts
from kadha_studio.adapters.gemini_llm import GeminiLlm
from kadha_studio.adapters.pexels_media import PexelsMedia
from kadha_studio.adapters.tavily_search import TavilySearch
from kadha_studio.config.settings import Settings
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import (
    LlmProvider,
    SearchProvider,
    StockMediaProvider,
    TtsProvider,
)
from kadha_studio.prompts.schemas import HookSet, ResearchOutput, ScriptOutput
from tests.conftest import BACKEND


class LlmContract:
    @pytest.fixture
    def llm(self) -> LlmProvider:
        raise NotImplementedError

    @pytest.mark.parametrize("schema", [ResearchOutput, HookSet, ScriptOutput])
    async def test_returns_instance_of_schema(
        self, llm: LlmProvider, schema: type[BaseModel]
    ) -> None:
        result = await llm.generate(system="You are a test.", user="Octopus facts", schema=schema)
        assert isinstance(result, schema)


class SearchContract:
    @pytest.fixture
    def search(self) -> SearchProvider:
        raise NotImplementedError

    async def test_results_have_urls_and_respect_max(self, search: SearchProvider) -> None:
        results = await search.search("octopus hearts", max_results=3)
        assert 0 < len(results) <= 3
        assert all(r.url.startswith("http") and r.title for r in results)


class TtsContract:
    @pytest.fixture
    def tts(self) -> TtsProvider:
        raise NotImplementedError

    @pytest.fixture
    def voice_id(self) -> str:
        return "v1"

    async def test_audio_and_timings_are_consistent(self, tts: TtsProvider, voice_id: str) -> None:
        text = "An octopus has three hearts and blue blood."
        result = await tts.synthesize(text=text, language="en", voice_id=voice_id)
        assert result.audio
        assert result.duration_s > 0
        assert result.characters_used >= len(text)
        previous_end = 0.0
        for timing in result.word_timings:
            assert previous_end <= timing.start_s <= timing.end_s <= result.duration_s + 1e-6
            previous_end = timing.end_s


class StockContract:
    @pytest.fixture
    def stock(self) -> StockMediaProvider:
        raise NotImplementedError

    async def test_image_search_has_attribution(self, stock: StockMediaProvider) -> None:
        assets = await stock.search("octopus", kind="image", max_results=4)
        assert 0 < len(assets) <= 4
        for asset in assets:
            assert asset.kind == "image"
            assert asset.author
            assert asset.page_url.startswith("http")
            assert asset.height > asset.width  # portrait by default

    async def test_download_returns_bytes(self, stock: StockMediaProvider) -> None:
        (asset, *_) = await stock.search("reef", kind="image", max_results=1)
        assert len(await stock.download(asset)) > 0


class TestFakeLlm(LlmContract):
    @pytest.fixture
    def llm(self) -> LlmProvider:
        return FakeLlm()

    async def test_unknown_schema_is_invalid_output(self) -> None:
        class Unknown(BaseModel):
            x: int

        with pytest.raises(KadhaError) as err:
            await FakeLlm().generate(system="", user="", schema=Unknown)
        assert err.value.code is ErrorCode.INVALID_MODEL_OUTPUT

    async def test_overrides_and_call_log(self) -> None:
        llm = FakeLlm(overrides={"HookSet": {"hooks": []}})
        result = await llm.generate(system="s", user="u", schema=HookSet)
        assert result.hooks == []
        assert llm.calls == [("HookSet", "s", "u")]


class TestFakeSearch(SearchContract):
    @pytest.fixture
    def search(self) -> SearchProvider:
        return FakeSearch()

    async def test_records_queries(self) -> None:
        search = FakeSearch()
        await search.search("a")
        await search.search("b")
        assert search.queries == ["a", "b"]


class TestFakeTts(TtsContract):
    @pytest.fixture
    def tts(self) -> TtsProvider:
        return FakeTts()

    @pytest.mark.parametrize(("words", "seconds"), [(1, 1.0), (3, 1.0), (4, 2.0), (9, 3.0)])
    async def test_one_second_per_three_words(self, words: int, seconds: float) -> None:
        result = await FakeTts().synthesize(
            text=" ".join(["w"] * words), language="en", voice_id="v"
        )
        assert result.duration_s == seconds
        assert len(result.word_timings) == words
        with wave.open(io.BytesIO(result.audio)) as wav:
            assert wav.getnframes() / wav.getframerate() == pytest.approx(seconds)


class TestFakeStock(StockContract):
    @pytest.fixture
    def stock(self) -> StockMediaProvider:
        return FakeStock()

    async def test_video_search_returns_the_bundled_clip(self) -> None:
        stock = FakeStock()
        (asset,) = await stock.search("octopus", kind="video", max_results=1)
        assert asset.kind == "video"
        assert asset.duration_s == 2.0
        data = await stock.download(asset)
        assert data[4:8] == b"ftyp"  # an MP4 container

    async def test_videos_can_be_switched_off_for_the_fallback(self) -> None:
        assert await FakeStock(videos=False).search("octopus", kind="video") == []

    async def test_download_is_a_png_of_the_stated_size(self) -> None:
        stock = FakeStock()
        (asset,) = await stock.search("reef", kind="image", max_results=1)
        data = await stock.download(asset)
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        width = int.from_bytes(data[16:20], "big")
        height = int.from_bytes(data[20:24], "big")
        assert (width, height) == (asset.width, asset.height) == (1080, 1920)

    async def test_at_most_six_candidates(self) -> None:
        assert len(await FakeStock().search("octopus", kind="image", max_results=10)) == 6


# --- Real adapters (week 3). Run with `uv run pytest --live`; keys come from .env. -----------


def _secret(value: SecretStr | None) -> str:
    return value.get_secret_value().strip() if value else ""


def _live_settings() -> Settings:
    # The repo-root .env (used by Compose), then backend/.env; later files win.
    return Settings(_env_file=(BACKEND.parent / ".env", BACKEND / ".env"))  # type: ignore[call-arg]


@pytest.mark.live
class TestGeminiLlm(LlmContract):
    @pytest.fixture
    def llm(self) -> LlmProvider:
        settings = _live_settings()
        if settings.gemini_api_key is None:
            pytest.skip("GEMINI_API_KEY is not set in .env")
        return GeminiLlm(
            api_key=settings.gemini_api_key.get_secret_value(), model=settings.gemini_model
        )


@pytest.mark.live
class TestTavilySearch(SearchContract):
    @pytest.fixture
    def search(self) -> SearchProvider:
        settings = _live_settings()
        if settings.tavily_api_key is None:
            pytest.skip("TAVILY_API_KEY is not set in .env")
        return TavilySearch(api_key=settings.tavily_api_key.get_secret_value())


# --- Real adapters (week 5, W5-AC15). ElevenLabs spends about 100 characters per run. ------


@pytest.mark.live
class TestElevenLabsTts(TtsContract):
    @pytest.fixture
    def settings(self) -> Settings:
        settings = _live_settings()
        if not _secret(settings.elevenlabs_api_key) or not settings.elevenlabs_voice_ids:
            pytest.skip("ELEVENLABS_API_KEY or ELEVENLABS_VOICE_IDS is not set in .env")
        return settings

    @pytest.fixture
    def tts(self, settings: Settings) -> TtsProvider:
        assert settings.elevenlabs_api_key is not None
        return ElevenLabsTts(
            api_key=settings.elevenlabs_api_key.get_secret_value(),
            model=settings.elevenlabs_model,
            fallback_model=settings.elevenlabs_fallback_model,
        )

    @pytest.fixture
    def voice_id(self, settings: Settings) -> str:
        return settings.elevenlabs_voice_ids[0]

    async def test_primary_model_returns_word_timings(
        self, tts: TtsProvider, voice_id: str, settings: Settings
    ) -> None:
        """PRD 18 VERIFY: does the configured model give usable timings on this plan?"""
        text = "Three hearts, blue blood."
        result = await tts.synthesize(text=text, language="en", voice_id=voice_id)
        print(
            f"\nrequested={settings.elevenlabs_model} used={result.model} "
            f"duration={result.duration_s}s timings={[t.word for t in result.word_timings]}"
        )
        assert [t.word for t in result.word_timings] == text.split()
        assert result.audio[:3] == b"ID3" or result.audio[:2] in (b"\xff\xfb", b"\xff\xf3")


@pytest.mark.live
class TestPexelsMedia(StockContract):
    @pytest.fixture
    def stock(self) -> StockMediaProvider:
        settings = _live_settings()
        key = _secret(settings.pexels_api_key)
        if not key:
            pytest.skip("PEXELS_API_KEY is not set in .env")
        return PexelsMedia(api_key=key)

    async def test_portrait_video_with_a_usable_file(self, stock: StockMediaProvider) -> None:
        assets = await stock.search("ocean waves", kind="video", max_results=5)
        assert assets
        assert all(a.kind == "video" and a.height > a.width for a in assets)
        assert any(a.width >= 720 for a in assets)
        assert all(a.author and a.page_url.startswith("https://www.pexels.com/") for a in assets)
