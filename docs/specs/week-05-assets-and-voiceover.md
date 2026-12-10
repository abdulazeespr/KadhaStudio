# Spec W5: Stock footage and voiceover per line

**PRD:** `docs/PRD.md` section 18, week 5 | **Requirements:** `AST-1` to `AST-5`, `VOX-1` to `VOX-5`, `VOX-7`
**Status:** Draft | **Date:** 2026-12-10 | **ADR:** 0005 (lines), 0006 (this week's decisions, written during the week)

## 1. Goal

Replace the walking-skeleton voiceover and footage steps with the real thing, so `PROVIDER_MODE=real` runs a Single from topic to `ASSEMBLED` with no fakes:

- Scene `narration` becomes `lines` (ADR 0005 §4). A Single scene is one `narrator` line; the API keeps `narration` for it.
- Voiceover is synthesized **per line** with ElevenLabs, cached per line, metered, and capped by `DAILY_TTS_CHARACTER_LIMIT`.
- Footage comes from Pexels, ranked by fit, with up to 6 candidates per scene that the user can swap, and attribution in the export.
- Fakes stay the default for development and tests (no keys needed).

## 2. Deliverables

| # | Deliverable | Location |
|---|---|---|
| D1 | Migration: `scenes.narration` → `scenes.lines` (backfilled as one narrator line); `voiceovers.line_index`, `voiceovers.speaker` | `db/migrations/versions/20261210_0002_scene_lines.py`, `db/models.py` |
| D2 | Line helpers: `narration_of(lines)`, `single_line(text)`, line validation | `core/lines.py` |
| D3 | Scene voice assembly: line offsets with a 0.15 s gap, word timings in scene time tagged with the speaker, scene duration | `core/voice.py` (pure) |
| D4 | Character-to-word alignment converter for ElevenLabs | `core/alignment.py` (pure) |
| D5 | `ElevenLabsTts` adapter with model fallback | `adapters/elevenlabs_tts.py` |
| D6 | Pexels fit ranking (pure) and `PexelsMedia` adapter | `core/footage.py`, `adapters/pexels_media.py` |
| D7 | Voiceover step: per-line synthesis, per-line cache, usage records, daily limit | `api/steps/voiceover.py`, `db/usage.py` |
| D8 | Assets step: ranked candidates, download reuse; candidate list and select routes | `api/steps/assets.py`, `api/assets.py` |
| D9 | `GET /voices` (configured voice ids for VOX-4) | `api/voices.py` |
| D10 | Render plan reads per-line voiceovers through D3 (a Single still renders as before) | `worker/render.py` |
| D11 | Wizard: voice dropdown, per-scene footage picker (up to 6), attribution shown | `apps/web/src/app/projects/[id]/production-panels.tsx` |
| D12 | Factory wires the real adapters; `adapters/not_ready.py` is deleted | `adapters/factory.py` |
| D13 | Tests (section 5) and `openapi.json` / `api-schema.ts` regenerated | `tests/`, `apps/web/` |

No new dependency: both adapters use `httpx`, which is already a dependency.

## 3. Behaviour

### 3.1 Scene lines (ADR 0005 §4)

1. `Scene.lines` is a JSON list of `{speaker, text}`, 1–6 items. In week 5 the only speaker is `narrator`; a Single scene has exactly one line.
2. The migration copies each `narration` into `[{"speaker": "narrator", "text": narration}]` and drops the column. The downgrade joins the lines back. Old script versions stay readable.
3. The LLM schema does **not** change: `SceneDraft.narration` (PRD 13.1) is mapped to one narrator line in code. Prompts and their snapshots stay the same.
4. The API returns both `lines` and `narration` (the line texts joined with spaces). `PATCH /scenes/{id}` accepts `narration` (sets the one narrator line) or `lines`. For a Single, `lines` must be exactly one `narrator` line, or the API returns 422.
5. Hook selection (`replace_opening`), regenerate, export and duration estimates use `narration_of(lines)`. No behaviour change for the user.

### 3.2 Voiceover (VOX-1 to VOX-5, VOX-7)

1. `POST /voiceover` with `voice_id?` (must be one of `ELEVENLABS_VOICE_IDS`, otherwise 422; the default is the first one). For a Single, the narrator voice is the chosen voice.
2. **Per line:** one Voiceover row per scene line, with `line_index`, `speaker`, `voice_id`, `model` (the model actually used), `text_hash`, `storage_key`, `duration_s`, `word_timings` and `characters_used`. The storage key is `projects/{project_id}/voice/{text_hash}-{voice_id}.{ext}`, so it does not depend on the scene id.
3. **Cache (VOX-2):** `text_hash = sha256(canonical_json({text, language, requested_model}))`. Before calling the provider, look for an earlier Voiceover in the same project with the same `(text_hash, voice_id)`. On a hit, copy that row to the new scene and line with no provider call and no usage record. Scene ids change per script version (ADR 0003 §1), so the cache must not key on the scene id. Because the hash uses the **requested** model while the `model` column records the model actually used, a line that fell back is still a cache hit on the next run, and the rejected model is not tried again.
4. **Limit (VOX-3):** `POST /voiceover` counts the characters of lines that are **not** cached, adds today's `UsageRecord` total (UTC day, `provider=elevenlabs`, `unit_type=characters`), and returns 429 `QUOTA_EXCEEDED` if the result would pass `DAILY_TTS_CHARACTER_LIMIT`. The step checks again before each call, because the cache can change between the request and the run. Each provider call writes one `UsageRecord` with `characters_used`.
5. **Fallback (VOX-5):** if ElevenLabs rejects the primary model (a 400 or 422 that names the model, or a "model not available on plan" message), the adapter retries once with `ELEVENLABS_FALLBACK_MODEL`, logs `tts.model_fallback` with both model names, and reports the model it used.
6. **Scene assembly (VOX-7):** a pure function takes a scene's line results in order and returns each line's start offset (line *n* starts at the end of line *n−1* plus 0.15 s), the word timings shifted into scene time with `speaker` on each word, and the scene duration (the sum of the line durations plus the gaps). The render plan uses it. Joining the audio files is the renderer's job: FFmpeg now, Remotion in week 6. The API image has no FFmpeg (RND-2).
7. Timings are stored as the provider returns them, converted to words. If they are empty, `timings_estimated=true` and the step spreads the words evenly over the duration. Full timing validation is VOX-6, in week 6.

### 3.3 ElevenLabs adapter

1. `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps` with `model_id`, `text` and `output_format=mp3_44100_128`; the key is sent in the `xi-api-key` header.
2. The response holds `audio_base64` and `alignment` (`characters`, `character_start_times_seconds`, `character_end_times_seconds`). D4 groups the characters into words on whitespace: each word runs from its first character's start to its last character's end, and punctuation stays attached to the word.
3. `duration_s` is the last character's end time, or the MP3 length when there are no timings. `characters_used` is `len(text)`. ElevenLabs bills per character.
4. Errors: 429 → `PROVIDER_RATE_LIMITED`; 5xx or timeout (30 s) → `PROVIDER_UNAVAILABLE`; 401 or 403 → a non-retryable error with a clear message; other 4xx → non-retryable, except the model rejection in 3.2.5.
5. **VERIFY (PRD 18):** run the live test against `eleven_v4`. If `eleven_v4` returns no alignment on this endpoint, or is not on the owner's plan, set `ELEVENLABS_MODEL=eleven_multilingual_v2`, and record the result and the decision in ADR 0006 and PRD section 15.

### 3.4 Footage (AST-1 to AST-5)

1. **Search (AST-1):** per scene, search videos with `orientation=portrait`, using the first two `search_keywords`; if there are no results, the first keyword alone; if still none, images (same order); if still none, no asset (AST-5: the render uses the solid background with the on-screen text). At most 4 Pexels calls per scene.
2. **Ranking (pure, `core/footage.py`):** keep portrait results; prefer width ≥ 720 px; then duration ≥ the scene's estimated duration; then the result's original order. Keep the top 6 as candidates with `rank` 0–5.
3. **Pexels adapter:** `GET https://api.pexels.com/videos/search` and `GET https://api.pexels.com/v1/search` with the key in the `Authorization` header. For each video, choose the MP4 file that is portrait, at least 720 px wide and closest to 1080 px wide (if none is 720 px or wider, the widest). For images, use `src.portrait`. Return `author` (the user or photographer name) and `page_url` (`url`). 429 → `PROVIDER_RATE_LIMITED`; 5xx or timeout → `PROVIDER_UNAVAILABLE`.
4. **Selection (AST-2):** rank 0 is selected automatically. `GET /scenes/{scene_id}/assets` lists the candidates. `POST /scenes/{scene_id}/assets/select` with `asset_id` makes that the only selected asset for the scene, downloads it if it has no `storage_key`, and returns the scene's candidates. It returns 409 while a step runs (ADR 0003 §3) and 404 for an asset of another scene. If the project is `RENDERED`, it moves back to `ASSEMBLED` (new state-machine event `asset_selected`).
5. **Download (AST-4):** only selected assets are downloaded. The key is `projects/{project_id}/assets/{provider}-{provider_asset_id}.{ext}`. If the key already exists (an earlier version or run), the download is skipped. `render` checks that every selected asset has a `storage_key`.
6. **Attribution (AST-3):** the export lists author and page URL for each scene's **selected** asset, in scene order.

### 3.5 Wizard (Voice & Footage step)

1. A voice dropdown filled from `GET /voices`, with the default marked. Generate Voiceover sends the chosen `voice_id`.
2. After the assets step, each scene shows its candidates as small previews: a muted, looping `<video>` from the Pexels `source_url`, or an `<img>`. The selected one is outlined; clicking another calls select and refreshes the list. A scene with no candidates says "No footage found; a plain background will be used."
3. Attribution ("Video by {author} on Pexels", linked) is shown under the selected candidate.
4. A 429 `QUOTA_EXCEEDED` shows the API message (the limit and how many characters are left).

### 3.6 Configuration

- `PROVIDER_MODE=real` needs the Gemini and Tavily keys to start. Without `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_IDS`, or without `PEXELS_API_KEY`, it still starts, and the voiceover or footage step fails with a clear, non-retryable `PROVIDER_REJECTED` message (changed 2026-12-10, keys not available yet).
- `.env.example` documents the new keys. No new settings beyond PRD section 15.

## 4. Out of scope for week 5

- Captions, the Remotion renderer, timing validation (VOX-6), speaker caption colors (CAP-5): week 6.
- Story fields (`character_ids`, `image_prompt`, Story tables) and multi-speaker scripts: weeks 9–11. The line model and assembly support several speakers now, but only `narrator` is produced.
- Voice names or previews in the dropdown (ids only), and audio preview in the browser (signed MinIO URLs still use the in-network host; fix before UI-4).
- ElevenLabs Text to Dialogue (ADR 0005 §4, deferred).
- Retry and backoff policy changes and the progress UI: week 7.

## 5. Acceptance criteria

| ID | Criterion | Test |
|---|---|---|
| W5-AC1 | Migration up and down: every old scene's narration becomes one narrator line and back, byte for byte | integration (migration) |
| W5-AC2 | `GET /script` returns `lines` and `narration`; PATCH with `narration` or a one-line `lines` makes a new version; two lines or a non-narrator speaker on a Single returns 422 | integration |
| W5-AC3 | Voiceover makes one row per line with a storage key and timings (VOX-1) | integration, fake |
| W5-AC4 | Re-running voiceover after editing one scene calls the provider once (only that line); the other rows are copied (VOX-2) | integration, fake TTS call count |
| W5-AC5 | With the limit set below the uncached characters, `POST /voiceover` returns 429 `QUOTA_EXCEEDED` and makes no call; each call writes a UsageRecord (VOX-3) | integration |
| W5-AC6 | Unknown `voice_id` returns 422; `GET /voices` lists the configured ids with the first as default (VOX-4) | integration |
| W5-AC7 | The adapter falls back to `ELEVENLABS_FALLBACK_MODEL` when the primary model is rejected, logs it, and reports the fallback model (VOX-5) | unit, `httpx.MockTransport` |
| W5-AC8 | Assembling a two-speaker scene gives ordered timings tagged with their speakers, offsets with 0.15 s gaps, and a duration equal to the lines plus gaps (VOX-7) | unit (pure) |
| W5-AC9 | Character alignment converts to words correctly, including punctuation, several spaces, and empty alignment | unit (pure), golden file |
| W5-AC10 | Pexels results are ranked by fit, capped at 6, and the chosen file is portrait and at least 720 px wide when one exists (AST-1) | unit, recorded Pexels JSON fixtures |
| W5-AC11 | Exactly one selected asset per scene; select swaps it, downloads it, and moves `RENDERED` back to `ASSEMBLED`; 409 while a step runs (AST-2, AST-4) | integration |
| W5-AC12 | Export lists author and page URL for every selected asset (AST-3) | integration |
| W5-AC13 | With empty stock results the project still reaches `RENDERED` with a solid background (AST-5); E2E-1 still passes | integration, E2E-1 in the worker image |
| W5-AC14 | Error mapping for both adapters: 429, 5xx, timeout, 401 | unit, `httpx.MockTransport` |
| W5-AC15 | Live: `uv run pytest --live` passes for ElevenLabs (with timings; the `eleven_v4` result recorded in ADR 0006) and Pexels | live tests, owner's keys |
| W5-AC16 | Manual run through Compose in real mode: topic to `ASSEMBLED` with real voice and footage, swap one scene's footage, render (FFmpeg) and play the MP4 with the real voice | manual |
| W5-AC17 | AGENTS.md checks green; web typecheck and build; `openapi.json` and `api-schema.ts` committed | CI |

## 6. Decisions for the owner before building

1. **ElevenLabs plan:** confirm that `ELEVENLABS_API_KEY` and at least one voice id are in the root `.env`. The free plan (about 10,000 characters a month) covers about 10 test videos.
2. **Gemini quota:** the real-mode run (W5-AC16) uses about 4–8 of the 20 free Gemini calls a day. Choose billing, another model, or accept the limit for now (open item in `PROGRESS.md`).
3. **Port change:** `SpeechResult` gains `model: str` (the model actually used) so VOX-5 can be recorded truthfully. This is a small PRD section 12 change, recorded in ADR 0006.
