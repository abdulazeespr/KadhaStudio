# Kadha Studio

**Kadha** (കഥ) is Malayalam for "story". Kadha Studio is a web app that takes a short-form creator from an idea to a finished 9:16 video for YouTube Shorts and Instagram Reels.

It has two project types:

- **Single** makes one video: topic (typed or researched) → hooks → script and storyboard → AI voiceover → stock footage → captions → MP4.
- **Story** (planned, v0.3) makes a series of 1-3 connected episodes. You give the context, a research agent builds a sourced brief, and the AI proposes characters, each with a reference image and their own voice, and an episode plan. Each episode has dialogue, AI scene images and multi-voice narration, and continues from the one before.

It is a passion project, built in public by one developer in evenings and on weekends.

## Status

| Version | What | State |
|---|---|---|
| v0.1 | Research agent, hooks, script, storyboard editor, plan export; a walking-skeleton render in fake mode | ✅ Done |
| v0.2 | Stock footage, ElevenLabs voiceover, Remotion renderer with animated captions, hardening (the Single PoC) | In progress (week 5 next) |
| v0.3 | Story mode | Planned |
| v0.4 | YouTube publishing, color grading, music | Planned |

Week-by-week progress is in [`docs/PROGRESS.md`](docs/PROGRESS.md).

## Quick start

You need Docker with Compose. No API keys are needed: the stack starts with fake providers.

```bash
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API health | http://localhost:8000/health |
| Inngest dev server | http://localhost:8288 |
| MinIO console | http://localhost:9001 (user `kadha`, password `kadha-secret`) |

### Using real providers

Create a `.env` in the repo root. Compose reads it automatically. Set `PROVIDER_MODE=real` and the keys you have:

```bash
PROVIDER_MODE=real
GEMINI_API_KEY=...       # Google AI Studio
TAVILY_API_KEY=...       # research search
ELEVENLABS_API_KEY=...   # voiceover
ELEVENLABS_VOICE_IDS=... # comma-separated; the first is the default
PEXELS_API_KEY=...       # stock footage
```

Every setting is listed and explained in [`.env.example`](.env.example). Never commit `.env`.

The free tiers are tight. For example, the Gemini free tier allows about 20 requests a day, which is a few videos. See PRD section 20.

## Architecture

```text
Browser → Web (Next.js, UI only) → API (FastAPI) → Inngest → API steps (research, script, voice, assets)
                                                          └→ Worker (render: Remotion + FFmpeg)
API and Worker share Postgres and object storage (MinIO locally, Cloudflare R2 in production).
```

- The web app never calls a provider or the database. It uses a typed client generated from the API's OpenAPI schema.
- Every external provider (Gemini, Tavily, ElevenLabs, Pexels) sits behind a port in `core/`, with a real adapter and a deterministic fake.
- Pipeline steps are durable and idempotent, so a retry never repeats a paid call.
- Rendering runs only in the worker.

```text
apps/web/        Next.js UI (TypeScript, Tailwind)
backend/         Python 3.12+ (uv): core, adapters, db, prompts, config, api, worker
docs/PRD.md      Product requirements; the source of truth
docs/adr/        Architecture decision records
docs/specs/      One spec per build week
```

## Development

The project lives in WSL (Ubuntu 22.04). Run the tools there.

**Backend** (`backend/`):

```bash
uv sync
uv run pytest                 # integration tests need Docker and skip without it
uv run pytest --live          # also call real providers (needs keys)
uv run ruff check && uv run ruff format --check
uv run mypy
uv run lint-imports           # layer rules
```

**Web** (`apps/web/`):

```bash
npm ci
npm run dev
npm run gen:api               # regenerate the typed API client after an API change
npm run typecheck && npm run build
```

### Working with AI coding agents

The project is built spec-first with AI coding agents. Start with [`AGENTS.md`](AGENTS.md) for the rules and [`docs/PRD.md`](docs/PRD.md) for the requirements. Requirements have stable IDs (for example `SCR-3`), and every decision that changes the PRD gets an ADR.

## Tech stack

Next.js, TypeScript, Tailwind · FastAPI, Pydantic v2, SQLAlchemy 2.0 (async), Alembic · Postgres · Inngest · MinIO / Cloudflare R2 · Gemini · Tavily · ElevenLabs · Pexels · Remotion and FFmpeg · uv, Ruff, mypy, pytest, import-linter, Testcontainers · Docker Compose.

## License

Kadha Studio's own code is MIT licensed. See [`LICENSE`](LICENSE).

**Remotion is not MIT.** The renderer (`apps/renderer`, arriving in week 6) depends on [Remotion](https://www.remotion.dev/), which has its own license. It is free for individuals, non-profits and companies with up to 3 employees. Larger companies need a paid company license, so check the current terms. To avoid Remotion, set `RENDERER=ffmpeg` for the license-free FFmpeg renderer, which has static captions and no motion.

Stock footage comes from Pexels and needs attribution, which exports include. Voices from the ElevenLabs free plan cannot be used commercially.
