"""Provider ports (PRD section 12). Every port has a real adapter and a fake in `adapters/`."""

from typing import TYPE_CHECKING, Literal, Protocol, TypeVar

from pydantic import BaseModel

if TYPE_CHECKING:  # render_plan uses core.voice, which uses WordTiming from here
    from kadha_studio.core.render_plan import RenderPlan, RenderResult

T = TypeVar("T", bound=BaseModel)


class LlmProvider(Protocol):
    async def generate(
        self, *, system: str, user: str, schema: type[T], temperature: float = 0.7
    ) -> T: ...


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str


class SearchProvider(Protocol):
    async def search(self, query: str, *, max_results: int = 8) -> list[SearchResult]: ...


class WordTiming(BaseModel):
    word: str
    start_s: float
    end_s: float


class SpeechResult(BaseModel):
    audio: bytes
    audio_format: Literal["mp3", "wav"]
    duration_s: float
    word_timings: list[WordTiming]  # may be empty; caller estimates (VOX-6)
    characters_used: int
    model: str  # the model actually used, after any fallback (VOX-5, ADR 0006)


class TtsProvider(Protocol):
    async def synthesize(
        self, *, text: str, language: str, voice_id: str, model: str | None = None
    ) -> SpeechResult: ...


class StockAsset(BaseModel):
    provider: str
    provider_asset_id: str
    kind: Literal["video", "image"]
    source_url: str
    width: int
    height: int
    duration_s: float | None
    author: str
    page_url: str


class StockMediaProvider(Protocol):
    async def search(
        self,
        query: str,
        *,
        kind: Literal["video", "image"],
        orientation: Literal["portrait", "landscape"] = "portrait",
        max_results: int = 10,
    ) -> list[StockAsset]: ...

    async def download(self, asset: StockAsset) -> bytes: ...


class StorageProvider(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def exists(self, key: str) -> bool: ...
    async def signed_url(self, key: str, expires_s: int = 3600) -> str: ...
    async def delete(self, key: str) -> None: ...


class Renderer(Protocol):
    async def render(self, plan: "RenderPlan") -> "RenderResult": ...
