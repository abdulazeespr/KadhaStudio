# ADR 0001: Week 1 foundation decisions

**Status:** Accepted | **Date:** 2026-12-09 | **Spec:** `docs/specs/week-01-foundation.md`

## Context

Building week 1 surfaced three points where the PRD was silent or no longer matched reality. PRD section 17 asks for an ADR for any decision that changes the PRD.

## Decisions

### 1. New error code `INVALID_STATE`

PRD section 11 lists no code for "this action is not allowed in the project's current status". The state machine (PRD 9.1, spec 3.2) needs one. We add `INVALID_STATE`, mapped to HTTP 409 Conflict, not retryable. It appears in `core/errors.py`, the API error mapping and the `projects.error_code` check constraint.

### 2. Storage is selected by `S3_ENDPOINT_URL`, not by `PROVIDER_MODE`

`PROVIDER_MODE` swaps only the external, paid providers (LLM, search, TTS, stock media). Storage is chosen separately:

- `S3_ENDPOINT_URL` set: `S3Storage` (MinIO in Compose, Cloudflare R2 in production).
- unset: `FakeStorage`, files under `LOCAL_STORAGE_DIR` (new setting, default `.data/storage`).

**Why:** `docker compose up` in fake mode still exercises real object storage, and unit tests run with no services at all. `LOCAL_STORAGE_DIR` is added to PRD section 15's variable list via `.env.example`.

### 3. MinIO image from Chainguard

The `minio/minio` image is no longer published on Docker Hub. Compose uses `cgr.dev/chainguard/minio:latest`, with the same `server` command and S3 API. A one-shot `minio-init` service creates the bucket before `api` and `worker` start.

## Consequences

- Clients must handle 409 with `INVALID_STATE` (retry after the project reaches the right status).
- Production must set `S3_ENDPOINT_URL`; otherwise files land on the container's local disk. The `prod` deployment checklist should verify it.
- If Chainguard's free image tag changes policy, swap the image; nothing else depends on it.
