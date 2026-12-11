# Build progress

Tracks the PRD section 18 build plan. Each week has a spec in `docs/specs/`. A week is **Done** when its spec's acceptance criteria pass, the AGENTS.md checks are green, and the work is committed.

| Week | Deliverable | Requirement IDs | Spec | Status |
|---|---|---|---|---|
| 1 | Foundation: monorepo, Compose, CI, config, ports with fakes, state machine, health | `OPS-4`, `OPS-5`, `NFR-8`, `NFR-9` | [week-01](specs/week-01-foundation.md) | ✅ Done (2026-12-09) |
| 2 | Walking skeleton: fake pipeline renders a placeholder MP4 end to end | `PRJ-1`, `PRJ-2`, `RND-1`, `RND-2` | [week-02](specs/week-02-walking-skeleton.md) | ✅ Done (2026-12-09) |
| 3 | Real research and script (Tavily, Gemini) | `RES-*`, `SCR-1`–`SCR-4` | [week-03](specs/week-03-research-and-script.md) | ✅ Done (2026-12-09); live check pending keys |
| 4 | Storyboard editor, script versions, plan export. **v0.1** | `SCR-5`–`SCR-8`, `UI-1`–`UI-3` | [week-04](specs/week-04-storyboard.md) | ✅ Done (2026-12-09), **v0.1** |
| 5 | Pexels assets, ElevenLabs voiceover per line (ADR 0005) | `AST-*`, `VOX-1`–`VOX-5`, `VOX-7` | [week-05](specs/week-05-assets-and-voiceover.md) | 🚧 In progress: steps 1–4 built; live check paused (no ElevenLabs or Pexels keys yet) |
| 6 | Remotion renderer, animated captions with speaker colors, and render (ADR 0004, 0005) | `CAP-*` (incl. `CAP-5`), `VOX-6`, `RND-3`–`RND-9` | [week-06](specs/week-06-remotion-and-captions.md) | 🚧 In progress: spec written |
| 7 | Hardening: retries, idempotency, limits, progress UI | `OPS-1`–`OPS-3`, `UI-2`, `NFR-3`, `NFR-5` | — | Not started |
| 8 | PoC review, demo, README. **v0.2** | `SC-*`, `UI-4`, `EXP-*` | — | Not started |
| 9 | Story setup: Story, brief, story research agent, workspace shell | `STY-*`, `UI-6` (part) | — | Not started |
| 10 | Characters, voices, `ImageProvider`, reference portraits | `CHR-*`, `IMG-6` | — | Not started |
| 11 | Episode plan, episode script with dialogue, scene images | `EPI-1`–`EPI-5`, `IMG-1`–`IMG-5`, `VOX-8` | — | Not started |
| 12 | Finalize and memory, episodes 2–3, series export, E2E-4. **v0.3** | `EPI-6`–`EPI-8`, `UI-6` | — | Not started |

## Log

- **2026-12-09, week 1:** checks green (ruff, mypy strict, import-linter, 124 tests, web typecheck and build).
- **2026-12-09, week 2:** checks green (165 tests; E2E-1 skips without FFmpeg on the host, so it was run inside the worker image: passed). W2-AC9 manual run through Compose and the Inngest dev server: every step `succeeded`, render progress 5/5, and the MP4 in MinIO probes as h264 1080x1920 at 30 fps, AAC 48 kHz stereo, 27.27 s against a 27.25 s plan. The API image has no FFmpeg (RND-2).
- **2026-12-09, week 3:** checks green (232 tests, 5 skipped: live provider tests and E2E-1 without FFmpeg on the host; web typecheck and build). Owner approved `google-genai` and `tavily-python` (ADR 0002). W3-AC13 manual run through Compose and the Inngest dev server in fake mode: research ran 5 queries in 2 rounds, "more ideas" added 5 new titles (10 distinct), script reached `SCRIPTED`, selecting hook 4 created script v2 opening with that hook; the same project then went through voiceover, assets and render to `RENDERED` (5/5).
- **2026-12-09, week 4 (v0.1):** checks green (256 tests, 5 skipped; web typecheck and build). ADR 0003: every scene change is a new version, synchronous regenerate, 409 while a step runs, edits clear a later step's failure, new `retry` route, export before render. W4-AC8 manual run in Chrome against Compose in fake mode: hooks and script, scene edit (v2, duration recomputed), lock, reorder, regenerate with an instruction (v5, locked scene unchanged), voiceover, footage, render with live 1/5 to 5/5 progress, export with Markdown and video link; Retry on a failed research step recovered it.
- **2026-12-09, PRD v2.0 (ADR 0005):** Story mode planned: a series of 1–3 episodes, characters with reference images and distinct voices, AI scene images, and a story memory between episodes. The Single PoC stays first (weeks 5–8); Story mode is weeks 9–12 (v0.3). Week 5 now builds voiceover per line; week 6 adds speaker caption colors.

## Open items

- **2026-12-10, ElevenLabs and Pexels keys: paused by the owner** (keys not available yet). Blocked until then: the live check (W5-AC15, including the `eleven_v4` timings result for ADR 0006 §5) and the real-mode run (W5-AC16). Real mode still runs research and script with only the Gemini and Tavily keys; voiceover and footage fail with a clear `PROVIDER_REJECTED` message until the keys are set. Use `PROVIDER_MODE=fake` for the full pipeline. When the keys arrive: set `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_IDS` and `PEXELS_API_KEY` in the root `.env`, then run `uv run pytest --live -s -k "ElevenLabs or Pexels"`. Note: `.env` has Windows (CRLF) line endings.
- **2026-12-09, W3-AC14 live check:** keys in the root `.env`. `uv run pytest --live` passed for Gemini (all 3 schemas) and Tavily. A real Compose run produced good hooks and a 7-scene, 42.8 s script for a 45 s target. Research synthesis timed out (504 after 81 s, then 503) at the default thinking level; with `GEMINI_THINKING_LEVEL=low` the same call took 8.5 s (ADR 0002 1a).
- **Free-tier limit found:** `gemini-4-hydrogen` allows **20 requests per day** per project (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`). One video needs about 4-8 LLM calls (more with retries), so about 2-4 videos a day. `DAILY_LLM_CALL_LIMIT` defaults to 200, far above this. Decide: another model, billing, or a lower limit.
- Re-run research through Compose in real mode after the daily quota resets, to confirm the `low` thinking fix end to end.
- Known gap (spec W2 3.6): signed MinIO URLs use the in-network host `minio`; fix with a public endpoint setting before UI-4.
- Before week 9: the Gemini free-tier limit above also caps Story mode (a 3-episode Story needs about 15–20 calls).
- Before week 10: choose `GEMINI_IMAGE_MODEL` and confirm reference images, 9:16 output and the free-tier quota (PRD section 18).
