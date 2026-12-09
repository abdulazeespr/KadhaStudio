# CLAUDE.md

Follow @AGENTS.md. It holds the project rules for every AI agent.

## Quick reference

- Whole stack: `docker compose up --build` (fake providers, no API keys). API http://localhost:8000/health, web http://localhost:3000, Inngest http://localhost:8288, MinIO console http://localhost:9001.
- Backend (`backend/`): `uv sync`, then `uv run pytest`. Integration tests need Docker and skip without it.
- Web (`apps/web/`): `npm ci`, `npm run dev`. Regenerate the typed client with `npm run gen:api`.
- The project lives in WSL (Ubuntu-22.04); run tools there, not from Windows.
