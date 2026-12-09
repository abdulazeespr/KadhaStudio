# Spec W1: Foundation

**PRD:** `docs/PRD.md` section 18, week 1 | **Requirements:** `OPS-4`, `OPS-5`, `NFR-8`, `NFR-9` (plus groundwork for `A1`-`A6`, `AUTH-1`, `SC-4`, `SC-5`)
**Status:** Implemented | **Date:** 2026-12-09

## 1. Goal

A repository where the whole stack starts with `docker compose up`, every provider port exists with a deterministic fake, the project state machine and step idempotency are implemented and tested in `core`, and `GET /health` reports database and storage reachability. No product features yet: week 2 builds the walking skeleton on top of this.

## 2. Deliverables

| # | Deliverable | Location |
|---|---|---|
| D1 | Monorepo layout per PRD section 7 | repo root |
| D2 | Python backend project (uv, Python 3.12+) with ruff, mypy, pytest, import-linter config | `backend/pyproject.toml` |
| D3 | Typed settings for every variable in PRD section 15 | `backend/src/kadha_studio/config/settings.py`, `.env.example` |
| D4 | Domain enums, error codes, ports (PRD section 12) | `core/` |
| D5 | Project state machine (PRD section 9.1) | `core/state_machine.py` |
| D6 | Canonical input hashing and idempotent step runner (PRD section 9.3) | `core/hashing.py`, `core/idempotency.py` |
| D7 | Fakes for every port; real S3 storage adapter | `adapters/fakes/`, `adapters/s3_storage.py` |
| D8 | Provider wiring by `PROVIDER_MODE` | `adapters/factory.py` |
| D9 | LLM output schemas (PRD section 13.1) | `prompts/schemas.py` |
| D10 | SQLAlchemy models for every entity in PRD section 8, initial Alembic migration | `db/` |
| D11 | FastAPI app: error envelope, `/health`, Inngest endpoint | `api/` |
| D12 | Worker app: Inngest endpoint, FFmpeg in its image only | `worker/` |
| D13 | Next.js UI shell that shows API health, typed client generated from OpenAPI | `apps/web/` |
| D14 | Docker Compose: Postgres, MinIO (+ bucket init), Inngest dev server, api, worker, web | `docker-compose.yml` |
| D15 | CI: lint, type check, import contract, tests, web build | `.github/workflows/ci.yml` |
| D16 | `AGENTS.md`, `CLAUDE.md`, ADR 0001 | repo root, `docs/adr/` |

## 3. Design decisions

### 3.1 Layers (A6)

The import-linter contract defines these layers, top to bottom. A module may import only from layers below it. Modules on one line are independent of each other.

```text
api | worker              composition roots (A1: never import each other)
adapters | db | prompts   infrastructure
config                    settings
core                      domain, ports, pure logic; no vendor or framework imports
```

A second contract forbids `core` from importing any third-party package except `pydantic`.

### 3.2 State machine

Statuses advance in rank order: `DRAFT(0) < RESEARCHED(1) < SCRIPTED(2) < VOICED(3) < ASSEMBLED(4) < RENDERED(5)`. `FAILED` sits outside the order.

| Step | May run when status is at least | Status on success |
|---|---|---|
| `research` | `DRAFT` | `max(current, RESEARCHED)`: research never moves a project backwards |
| `script` | `DRAFT` (custom topic) | `SCRIPTED` (a new script invalidates later steps, as in PRD 9.1) |
| `voiceover` | `SCRIPTED` | `VOICED` |
| `assets` | `VOICED` | `ASSEMBLED` |
| `render` | `ASSEMBLED` | `RENDERED` |

- `fail(step, code, message)`: any status moves to `FAILED`, recording `failed_step`, `error_code`, `error_message`.
- `retry()`: only from `FAILED`; the status becomes the minimum required to run `failed_step`, and the error fields clear. The caller then re-sends that step's event. Completed steps are not repeated because of idempotency (3.3).
- `script_edited()`: from `VOICED`, `ASSEMBLED` or `RENDERED`, the status moves back to `SCRIPTED`. Otherwise it is unchanged.
- No step may run while the status is `FAILED`. Use `retry()` first.
- Illegal moves raise `KadhaError(INVALID_STATE)`, mapped to HTTP 409. `INVALID_STATE` is a new error code; ADR 0001 records it.

### 3.3 Idempotency

- `canonical_json(value)`: JSON with sorted keys, no spaces, UTF-8, and support for Pydantic models, UUIDs, datetimes, enums, tuples and sets (sets sorted).
- `input_hash(value) = sha256(canonical_json(value))` as hex.
- `run_idempotent(store, project_id, step, inputs, fn)`: looks up `(project_id, step, input_hash)` in a `StepExecutionStore`. If the step succeeded before, it returns the stored `output_ref` without calling `fn`. Otherwise it records `running`, increments `attempts`, calls `fn`, then stores `succeeded` with `output_ref`, or stores `failed` with the error and re-raises.
- `StepExecutionStore` is a port. Week 1 ships an in-memory implementation for tests. The SQL implementation lands in week 2 with the first real step.

### 3.4 Storage selection

`PROVIDER_MODE` swaps the external providers (LLM, search, TTS, stock media). Storage is chosen separately: `S3Storage` when `S3_ENDPOINT_URL` is set (MinIO in Compose, R2 in production), otherwise `FakeStorage` in a local directory (`LOCAL_STORAGE_DIR`, default `.data/storage`). This keeps `docker compose up` on MinIO even in fake mode, and lets unit tests run with no services. ADR 0001 records it.

### 3.5 Health

`GET /health` and `GET /api/v1/health` both return:

```json
{"status": "ok", "checks": {"database": "ok", "storage": "ok"}}
```

Each check runs with a 3-second timeout. If either fails, the response is HTTP 503 with `"status": "unavailable"`, and the failing check's value is `"error"`. Error details go to the log, never the response (NFR-4). The storage check calls `exists("health/probe")`: a missing key is fine, an unreachable store is an error.

### 3.6 Errors

Every error uses the PRD section 11 envelope. `KadhaError` carries `code`, `message`, `details` and a `retryable` flag derived from PRD section 9.4. HTTP mapping: `VALIDATION_ERROR` 422, `QUOTA_EXCEEDED` 429, `INVALID_STATE` 409, `NOT_FOUND` 404, everything else 502. FastAPI's request validation errors are rewritten to `VALIDATION_ERROR`.

### 3.7 Fakes

| Fake | Behaviour |
|---|---|
| `FakeLlm` | Returns a JSON fixture keyed by the schema class name (`ResearchOutput`, `HookSet`, `ScriptOutput`), validated into the schema. Unknown schema raises `INVALID_MODEL_OUTPUT`. Counts calls. |
| `FakeSearch` | Returns a fixed list of 8 results, truncated to `max_results`. Records every query. |
| `FakeTts` | Silent 16-bit mono 24 kHz WAV, 1 second per 3 words (rounded up, minimum 1 s). Word timings are spread evenly and monotonic. `characters_used = len(text)`. |
| `FakeStock` | Returns up to 6 deterministic assets per query with attribution. `download` returns a bundled file: a small PNG for images. The bundled video clip arrives in week 2, when the worker image provides FFmpeg to produce it; until then video searches return an empty list, which exercises the `AST-5` fallback. |
| `FakeStorage` | Files in a local directory. Rejects keys with `..` or a leading `/`. `signed_url` returns a `file://` URL. |

## 4. Acceptance criteria

| ID | Criterion | Verified by |
|---|---|---|
| W1-AC1 | `docker compose up` starts Postgres, MinIO, Inngest dev server, api, worker, web; `GET localhost:8000/health` returns 200. | Manual run, recorded in the week's PR |
| W1-AC2 | Stopping Postgres makes `/health` return 503 with `database: error`. | `tests/unit/test_health.py`, manual |
| W1-AC3 | `uv run pytest` passes with no API keys and no network (integration tests need Docker and are skipped if it is missing). | CI |
| W1-AC4 | `ruff check`, `ruff format --check`, `mypy` (strict), `lint-imports` pass. | CI |
| W1-AC5 | Every port has a fake that passes a shared contract test. | `tests/contract/` |
| W1-AC6 | State machine table in 3.2 is fully covered, including illegal moves. | `tests/unit/test_state_machine.py` |
| W1-AC7 | `run_idempotent` calls `fn` once for repeated identical inputs and again for changed inputs; a failed run is retried. | `tests/unit/test_idempotency.py` |
| W1-AC8 | `alembic upgrade head` succeeds on an empty Postgres and `alembic check` reports no drift. | `tests/integration/test_migrations.py` |
| W1-AC9 | The API image has no `ffmpeg` binary; the worker image has one (RND-2). | `docker compose exec`, manual |
| W1-AC10 | The web page shows the API health returned by the generated typed client. | Manual |

## 5. Out of scope for week 1

Any pipeline step, Inngest function, project endpoint, real LLM/search/TTS/stock adapter, SQL `StepExecutionStore`, usage limits. These follow the PRD section 18 plan.
