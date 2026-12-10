# ADR 0006: Week 5 voice and footage decisions

**Status:** Accepted (the `eleven_v4` check in §5 is pending keys) | **Date:** 2026-12-10 | **PRD:** v2.1, sections 9.4, 12 | **Spec:** W5

## Context

Week 5 replaces the walking-skeleton voiceover and footage steps with ElevenLabs and Pexels (spec W5). Building the adapters raised a few points that the PRD did not settle.

## Decisions

### 1. `SpeechResult.model`

`SpeechResult` gains `model: str`, the model that actually produced the audio. With the VOX-5 fallback, the requested model and the model used can differ. The Voiceover row records the model actually used, so usage and quality questions can be traced. The fake returns the requested model, or `fake`.

### 2. New error code `PROVIDER_REJECTED`

A provider can refuse a request in a way that retrying will not fix: a bad API key, a model that is not on the plan (when there is no fallback, or the fallback is refused too), or input that the provider rejects. The existing provider codes are retryable, so these failures would be retried three times for nothing. `PROVIDER_REJECTED` is non-retryable and maps to HTTP 502. Migration 0003 adds it to the `projects.error_code` check constraint.

### 3. ElevenLabs over plain HTTP

Both adapters use `httpx`, which is already a dependency, rather than the ElevenLabs and Pexels SDKs. Each call is one endpoint, and `httpx.MockTransport` makes the tests simple. The language is not sent to ElevenLabs: the multilingual models detect it, and some models reject `language_code`.

### 4. Model rejection and the cache

A model rejection is an HTTP 400, 403, 404 or 422 whose error mentions the model. The adapter then retries once with `ELEVENLABS_FALLBACK_MODEL` and logs `tts.model_fallback`. The voiceover cache key hashes the text, the language and the **requested** model (spec W5 3.2.3), so a line that fell back is still a cache hit on the next run.

### 5. `eleven_v4` timings (PRD 18 `VERIFY`)

Pending. At the time of writing, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_IDS` and `PEXELS_API_KEY` are empty in `.env`. Once they are set, run `uv run pytest --live -s -k "ElevenLabs or Pexels"`. `test_primary_model_returns_word_timings` prints the requested model, the model used and the words. Record the result here. If `eleven_v4` gives no timings or is not on the plan, set `ELEVENLABS_MODEL=eleven_multilingual_v2` in PRD section 15.

## Consequences

- PRD section 9.4 lists `PROVIDER_REJECTED`; section 12 shows `SpeechResult.model`.
- `PROVIDER_MODE=real` needs the Gemini and Tavily keys to start. A missing ElevenLabs or Pexels key fails only the voiceover or footage step, with `PROVIDER_REJECTED` and a message naming the key.
- Rejected: the vendor SDKs (new dependencies for one endpoint each), and treating a bad key as `PROVIDER_UNAVAILABLE` (retried for nothing).
