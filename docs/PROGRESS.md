# Build progress

Tracks the PRD section 18 build plan. Each week has a spec in `docs/specs/`. A week is **Done** when its spec's acceptance criteria pass, the AGENTS.md checks are green, and the work is committed.

| Week | Deliverable | Requirement IDs | Spec | Status |
|---|---|---|---|---|
| 1 | Foundation: monorepo, Compose, CI, config, ports with fakes, state machine, health | `OPS-4`, `OPS-5`, `NFR-8`, `NFR-9` | [week-01](specs/week-01-foundation.md) | ✅ Done (2026-12-09) |
| 2 | Walking skeleton: fake pipeline renders a placeholder MP4 end to end | `PRJ-1`, `PRJ-2`, `RND-1`, `RND-2` | [week-02](specs/week-02-walking-skeleton.md) | ✅ Done (2026-12-09) |
| 3 | Real research and script (Tavily, Gemini) | `RES-*`, `SCR-1`–`SCR-4` | [week-03](specs/week-03-research-and-script.md) | ✅ Done (2026-12-09); live check pending keys |
| 4 | Storyboard editor, script versions, plan export. **v0.1** | `SCR-5`–`SCR-8`, `UI-1`–`UI-3` | — | ⏳ Next |
| 5 | Pexels assets, ElevenLabs voiceover | `AST-*`, `VOX-1`–`VOX-5` | — | Not started |
| 6 | Captions and FFmpeg render | `CAP-*`, `VOX-6`, `RND-3`–`RND-7` | — | Not started |
| 7 | Hardening: retries, idempotency, limits, progress UI | `OPS-1`–`OPS-3`, `UI-2`, `NFR-3`, `NFR-5` | — | Not started |
| 8 | PoC review, demo, README. **v0.2** | `SC-*`, `UI-4`, `EXP-*` | — | Not started |

## Log

- **2026-12-09, week 1:** checks green (ruff, mypy strict, import-linter, 124 tests, web typecheck and build).
- **2026-12-09, week 2:** checks green (165 tests; E2E-1 skips without FFmpeg on the host, so it was run inside the worker image: passed). W2-AC9 manual run through Compose and the Inngest dev server: every step `succeeded`, render progress 5/5, and the MP4 in MinIO probes as h264 1080x1920 at 30 fps, AAC 48 kHz stereo, 27.27 s against a 27.25 s plan. The API image has no FFmpeg (RND-2).
- **2026-12-09, week 3:** checks green (232 tests, 5 skipped: live provider tests and E2E-1 without FFmpeg on the host; web typecheck and build). Owner approved `google-genai` and `tavily-python` (ADR 0002). W3-AC13 manual run through Compose and the Inngest dev server in fake mode: research ran 5 queries in 2 rounds, "more ideas" added 5 new titles (10 distinct), script reached `SCRIPTED`, selecting hook 4 created script v2 opening with that hook; the same project then went through voiceover, assets and render to `RENDERED` (5/5).

## Open items

- W3-AC14: put `GEMINI_API_KEY` and `TAVILY_API_KEY` in `backend/.env`, run `uv run pytest --live`, and check the `gemini-4-hydrogen` model ID and free-tier limits in Google AI Studio (PRD 18).
- Known gap (spec W2 3.6): signed MinIO URLs use the in-network host `minio`; fix with a public endpoint setting before UI-4.
