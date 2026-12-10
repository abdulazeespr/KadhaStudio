"""Deterministic TTS: silent WAV, 1 second per 3 words, evenly spaced word timings."""

import io
import math
import wave

from kadha_studio.core.ports import SpeechResult, WordTiming

SAMPLE_RATE = 24_000


def silent_wav(duration_s: float, sample_rate: int = SAMPLE_RATE) -> bytes:
    frames = round(duration_s * sample_rate)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * frames)
    return buffer.getvalue()


class FakeTts:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, str | None]] = []  # (text, language, voice, model)

    async def synthesize(
        self, *, text: str, language: str, voice_id: str, model: str | None = None
    ) -> SpeechResult:
        self.calls.append((text, language, voice_id, model))
        words = text.split()
        duration = float(max(1, math.ceil(len(words) / 3)))
        step = duration / len(words) if words else 0.0
        timings = [
            WordTiming(word=w, start_s=round(i * step, 3), end_s=round((i + 1) * step, 3))
            for i, w in enumerate(words)
        ]
        return SpeechResult(
            audio=silent_wav(duration),
            audio_format="wav",
            duration_s=duration,
            word_timings=timings,
            characters_used=len(text),
            model=model or "fake",
        )
