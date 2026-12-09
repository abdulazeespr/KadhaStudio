# Build progress

Tracks the PRD section 18 build plan. One spec per week in `docs/specs/`; a week is **Done** when its spec's acceptance criteria pass and the AGENTS.md checks are green, and it is committed.

| Week | Deliverable | Requirement IDs | Spec | Status |
|---|---|---|---|---|
| 1 | Foundation: monorepo, Compose, CI, config, ports with fakes, state machine, health | `OPS-4`, `OPS-5`, `NFR-8`, `NFR-9` | [week-01](specs/week-01-foundation.md) | ✅ Done (2026-12-09) |
| 2 | Walking skeleton: fake pipeline renders a placeholder MP4 end to end | `PRJ-1`, `PRJ-2`, `RND-1`, `RND-2` | — | ⏳ Next |
| 3 | Real research and script (Tavily, Gemini) | `RES-*`, `SCR-1`–`SCR-4` | — | Not started |
| 4 | Storyboard editor, script versions, plan export. **v0.1** | `SCR-5`–`SCR-8`, `UI-1`–`UI-3` | — | Not started |
| 5 | Pexels assets, ElevenLabs voiceover | `AST-*`, `VOX-1`–`VOX-5` | — | Not started |
| 6 | Captions and FFmpeg render | `CAP-*`, `VOX-6`, `RND-3`–`RND-7` | — | Not started |
| 7 | Hardening: retries, idempotency, limits, progress UI | `OPS-1`–`OPS-3`, `UI-2`, `NFR-3`, `NFR-5` | — | Not started |
| 8 | PoC review, demo, README. **v0.2** | `SC-*`, `UI-4`, `EXP-*` | — | Not started |

## Log

- **2026-12-09, week 1:** checks green (ruff, mypy strict, import-linter, 124 tests, web typecheck and build).
