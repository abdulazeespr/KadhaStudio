# Build progress

Tracks the PRD section 18 build plan. Each week has a spec in `docs/specs/`. A week is **Done** when its spec's acceptance criteria pass, the AGENTS.md checks are green, and the work is committed.

| Week | Deliverable | Requirement IDs | Spec | Status |
|---|---|---|---|---|
| 1 | Foundation: monorepo, Compose, CI, config, ports with fakes, state machine, health | `OPS-4`, `OPS-5`, `NFR-8`, `NFR-9` | [week-01](specs/week-01-foundation.md) | ✅ Done (2026-12-09) |
| 2 | Walking skeleton: fake pipeline renders a placeholder MP4 end to end | `PRJ-1`, `PRJ-2`, `RND-1`, `RND-2` | [week-02](specs/week-02-walking-skeleton.md) | ✅ Done (2026-12-09) |
| 3 | Real research and script (Tavily, Gemini) | `RES-*`, `SCR-1`–`SCR-4` | — | ⏳ Next |
| 4 | Storyboard editor, script versions, plan export. **v0.1** | `SCR-5`–`SCR-8`, `UI-1`–`UI-3` | — | Not started |
| 5 | Pexels assets, ElevenLabs voiceover | `AST-*`, `VOX-1`–`VOX-5` | — | Not started |
| 6 | Captions and FFmpeg render | `CAP-*`, `VOX-6`, `RND-3`–`RND-7` | — | Not started |
| 7 | Hardening: retries, idempotency, limits, progress UI | `OPS-1`–`OPS-3`, `UI-2`, `NFR-3`, `NFR-5` | — | Not started |
| 8 | PoC review, demo, README. **v0.2** | `SC-*`, `UI-4`, `EXP-*` | — | Not started |

## Log

- **2026-12-09, week 1:** checks green (ruff, mypy strict, import-linter, 124 tests, web typecheck and build).
- **2026-12-09, week 2:** checks green (165 tests; E2E-1 skips without FFmpeg on the host, so it was run inside the worker image: passed). W2-AC9 manual run through Compose and the Inngest dev server: every step `succeeded`, render progress 5/5, and the MP4 in MinIO probes as h264 1080x1920 at 30 fps, AAC 48 kHz stereo, 27.27 s against a 27.25 s plan. The API image has no FFmpeg (RND-2).

## Before week 3

- Check the free-tier limits for `gemini-4-hydrogen` and which API style the SDK uses (PRD 18 build-time check).
- Adding the Gemini and Tavily SDKs (or `httpx` as a runtime dependency) needs the owner's approval (AGENTS.md).
- Known gap (spec W2 3.6): signed MinIO URLs use the in-network host `minio`; fix with a public endpoint setting before UI-4.
