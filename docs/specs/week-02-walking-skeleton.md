# Spec W2: Walking skeleton

**PRD:** `docs/PRD.md` section 18, week 2 | **Requirements:** `PRJ-1`, `PRJ-2`, `RND-1`, `RND-2`, `E2E-1` (fake mode)
**Status:** Done | **Date:** 2026-12-09

## 1. Goal

With `PROVIDER_MODE=fake`, one project travels the whole pipeline: create, research, pick a topic, script, voiceover, assets, render, export. Each step runs as an Inngest function (light steps in the API, render in the worker), records a `StepExecution`, and moves the project status. The worker renders a real 1080x1920 H.264/AAC MP4 with FFmpeg. The quality rules of later weeks (research algorithm, script range checks, captions, segment cache, usage limits) are out of scope; the skeleton only has to be correct in shape so later weeks fill it in.

## 2. Deliverables

| # | Deliverable | Location |
|---|---|---|
| D1 | Event names per step and the scene timing rule (PRD 14) | `core/events.py`, `core/timing.py` |
| D2 | SQL `StepExecutionStore` (upsert on `(project_id, step, input_hash)`) | `db/step_store.py` |
| D3 | Step runner: state check, idempotent run, status update on success, `FAILED` on final failure | `db/step_runner.py` |
| D4 | Project API: create, list, get, status, research, topics, topic select, script, hooks, get script, voiceover, assets search, render, export | `api/projects.py`, `api/schemas.py` |
| D5 | Event sender port with an Inngest implementation | `api/events.py` |
| D6 | Light step handlers: research, script, voiceover, assets | `api/steps/` |
| D7 | API Inngest functions for the four light steps | `api/inngest_app.py` |
| D8 | Pure FFmpeg command builders, subprocess runner with timeout, `FfmpegRenderer` | `adapters/ffmpeg/` |
| D9 | Render step handler and worker Inngest function | `worker/render.py`, `worker/main.py` |
| D10 | Bundled fake video clip; `FakeStock` returns it for video searches | `adapters/fakes/fixtures/clip.mp4` |
| D11 | E2E-1 test in fake mode (Postgres via Testcontainers, FFmpeg required) | `tests/e2e/test_pipeline.py` |
| D12 | Regenerated typed web client | `apps/web/openapi.json`, `src/lib/api-schema.ts` |

## 3. Design decisions

### 3.1 Step execution

```text
POST /projects/{id}/<step>  -> ensure_can_run (409 INVALID_STATE) -> send event -> 202
Inngest function            -> step.run(<step>, run_project_step(...))
run_project_step            -> load project, ensure_can_run
                            -> run_idempotent(SqlStepStore, inputs, handler)
                            -> success: status = step_succeeded(...)
                            -> failure: if final attempt or not retryable: status FAILED,
                               raise NonRetriableError; otherwise re-raise (Inngest retries)
```

- Functions use `retries=2` (3 attempts, PRD 9.4).
- Each `StepExecutionStore` call commits on its own, so the status endpoint sees `running` while a step works.
- Step inputs (hashed for idempotency) are the data the step reads, not just ids, so an edit later changes the hash.

| Step | Inputs | Output ref |
|---|---|---|
| research | `topic_input`, `language`, `query` | `{research_run_id}` |
| script | selected topic title and angle, `language`, `target_seconds` | `{script_id, version}` |
| voiceover | script id, per scene `(scene_id, narration)`, voice id, model | `{voiceover_ids}` |
| assets | script id, per scene `(scene_id, search_keywords)` | `{asset_ids}` |
| render | script version, per scene `(voiceover key, asset key, duration)` | `{render_job_id, output_key}` |

### 3.2 Event sending (rule A1)

The API depends on an `EventSender` protocol. Production uses the Inngest client. Tests use an inline sender that calls the step handlers directly; the E2E test wires the worker's render handler into it. Only the test imports both `api` and `worker`, so A1 still holds in the package.

### 3.3 Skeleton behaviour per step

| Step | Week 2 behaviour | Completed in |
|---|---|---|
| research | One search with the topic (or a default query), one `ResearchOutput` call, topics saved; source URLs outside the results are dropped. | Week 3 (RES-*) |
| topic select | `topic_id` or `custom_topic` (creates a custom `Topic`). | Week 3 (RES-5) |
| script | `HookSet` and `ScriptOutput` calls; hooks, `Script` v1 (or next version) and scenes saved; first hook selected if none. | Weeks 3-4 (SCR-*) |
| voiceover | `TtsProvider` per scene; audio stored at `projects/{id}/voice/{scene_id}.{ext}`. | Week 5 (VOX-*) |
| assets | Per scene: video search, else image search, else none; up to 6 candidates saved, top one selected and downloaded to `projects/{id}/assets/{asset_id}.{ext}`. | Week 5 (AST-*) |
| render | Plan from scenes, voiceovers and selected assets; `duration_i = max(voice_i + 0.25, 2.0)`. Segments (video: cover-crop and loop; image: still; none: solid colour), concat, audio padded per scene, final encode per PRD 14 without captions. Output at `projects/{id}/renders/v{version}.mp4`. | Week 6 (CAP-*, RND-3..7) |
| export | Signed MP4 URL, script as Markdown, attribution list. | Week 8 (EXP-*) |

### 3.4 Status (PRJ-2)

`GET /projects/{id}/status` follows PRD section 11. A step's state comes from its latest `StepExecution`; a `succeeded` step whose result status is above the project's current status is reported as `pending` (it was invalidated by a later edit). `current_step` is the running step, if any. `render.progress` comes from the latest `RenderJob`. `research.queries_run` comes from the latest `ResearchRun`.

### 3.5 FFmpeg

Command builders are pure functions returning argument lists (`build_segment_cmd`, `build_concat_cmd`, `build_audio_cmd`, `build_final_cmd`), covered by golden tests. All segments share one encoder setting (H.264 CRF 18, yuv420p, 30 fps, 1080x1920) so concat can stream-copy. The runner kills FFmpeg after 10 minutes and raises `RENDER_FAILED` with the last 4 KB of stderr. Plans over `MAX_VIDEO_SECONDS` are rejected with `VALIDATION_ERROR`.

### 3.6 Known gap

In Compose, `S3_ENDPOINT_URL` is `http://minio:9000`, so signed URLs use a host name the browser cannot resolve. In-browser playback (UI-4) is week 8; the fix will be a public endpoint setting, recorded in an ADR then.

## 4. Acceptance criteria

| ID | Criterion | Verified by |
|---|---|---|
| W2-AC1 | `POST /api/v1/projects` returns 201 with status `DRAFT`; list is newest first. | `tests/integration/test_projects_api.py` |
| W2-AC2 | A step requested in the wrong status returns 409 `INVALID_STATE`. | same |
| W2-AC3 | Status reports each step's state, `current_step`, `research.queries_run` and the error. | same |
| W2-AC4 | Re-running a succeeded step with the same inputs makes no provider call. | same |
| W2-AC5 | A failing step sets `FAILED` with `failed_step` and `error_code`. | same |
| W2-AC6 | `SqlStepStore` passes the same behaviour tests as the in-memory store. | `tests/integration/test_step_store.py` |
| W2-AC7 | FFmpeg command builders match golden argument lists. | `tests/unit/test_ffmpeg_commands.py` |
| W2-AC8 | E2E-1: the fake pipeline produces an MP4 that `ffprobe` reports as 1080x1920, H.264, AAC, 30 fps, duration within 1 s of the plan. | `tests/e2e/test_pipeline.py` (needs Docker and FFmpeg; CI installs FFmpeg) |
| W2-AC9 | `docker compose up` runs the same flow through the Inngest dev server and the worker. | Manual run, logged in `docs/PROGRESS.md` |
| W2-AC10 | The API image still has no FFmpeg (RND-2). | CI `images` job |

## 5. Out of scope for week 2

Research algorithm and source checks beyond dropping unknown URLs, LLM range validation and retry, scene editing, voice caching, real adapters, captions, segment cache, thumbnails, usage limits, project delete, retry endpoint, wizard UI.
