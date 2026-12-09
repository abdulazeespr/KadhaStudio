# Rules for AI agents working on Kadha Studio

- Read `docs/PRD.md` first. Implement requirements by ID. Do not build anything in PRD section 4.2.
- Each week has a spec in `docs/specs/`. Follow it; update its status when done.
- Python 3.12+, fully type-hinted, async I/O. `mypy --strict` must pass.
- `core/` imports no vendor SDK and no framework. Use the ports in `core/ports.py`.
- Layers (import-linter enforces them): `api | worker` → `adapters | db | prompts` → `config` → `core`. `api` and `worker` never import each other.
- Every external call goes through an adapter with a fake. Tests use fakes; no network in unit tests.
- Pydantic models validate all input, settings, and LLM output.
- Keep functions small and single-purpose. Prefer pure functions for logic (for example the FFmpeg command builders).
- Do not add a dependency without asking the owner. Do not commit secrets.
- After changing an API route, run `npm run gen:api` in `apps/web` and commit `openapi.json` and `src/lib/api-schema.ts`.
- Before declaring a task done, run in `backend/`: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run lint-imports`, `uv run pytest`; and in `apps/web/`: `npm run typecheck`, `npm run build`.
- If a requirement is unclear or conflicts with the code, stop and ask; then update `docs/PRD.md`.
- Write an ADR in `docs/adr/` for any decision that changes the PRD.
