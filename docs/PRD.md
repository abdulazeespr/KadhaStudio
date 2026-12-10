# Kadha Studio: Product Requirements Document

**Version:** 2.1 | **Status:** Approved for build | **License:** MIT (open source; the Remotion renderer has its own license, see section 20) | **Last updated:** 2026-12-10

> **Change in 2.1 (ADR 0006):** Week 5 details: `SpeechResult` reports the model actually used, and a new non-retryable error code `PROVIDER_REJECTED` covers provider refusals such as a bad key.

> **Change in 2.0 (ADR 0005):** Adds **Story mode**. A Story is a series of 1-3 episodes of 30-90 seconds each. The owner gives plain-text context, a research agent builds a sourced brief, and the AI proposes characters (look, reference image, voice) and an episode plan. Each episode has dialogue tagged by speaker, AI-generated scene images kept consistent with the character references, multi-voice voiceover and speaker-colored captions. Each episode continues from a "story so far" memory. Single videos (the v1.1 flow) stay unchanged. Story mode is English only for now.

> **Change in 1.1 (ADR 0004):** Rendering moves from FFmpeg only to **Remotion** (React video compositions) for scenes, motion and animated captions, with FFmpeg kept for concat, audio mux and the final encode. The FFmpeg-only renderer stays as a license-free fallback (`RENDERER=ffmpeg`).
**Owner:** Solo full-stack developer (part-time, evenings and weekends)

> **Name:** Kadha (കഥ) is Malayalam for "story". The product helps a creator turn an idea into a story, and then into a finished short video.

---

## 0. How to use this document with AI coding tools

This PRD is written to drive spec-based development with an AI coding agent.

1. Save it as `docs/PRD.md` and point the agent at it from `AGENTS.md` or `CLAUDE.md` (see Appendix A).
2. Requirements have stable IDs (for example `RES-2`). Ask the agent to implement requirements by ID, in the order of section 18.
3. Words **MUST**, **SHOULD**, and **MAY** follow RFC 2119. Every MUST has an acceptance criterion (AC) or is covered by a test in section 17.
4. Build only what section 4 marks "In the PoC" or "In Story mode", in the week order of section 18. Do not build "Out of scope" items.
5. `VERIFY` marks a third-party fact that was found in docs or articles in November 2026. Check the provider's current docs before coding against it.
6. If code and this document disagree, stop and ask the owner, then update this document.

---

## 1. Product summary

Kadha Studio is a web app that takes a short-form video creator from "what should I make?" to a finished 9:16 video in one place.

It has two project types:

- **Single** (one video): **topic (typed or researched) → hooks → script and storyboard → AI voiceover → stock footage → captions → rendered MP4 → download.**
- **Story** (a series of 1-3 episodes, ADR 0005): **context → research brief → characters (look and voice) → episode plan → for each episode: hook → script with dialogue → AI scene images → multi-voice voiceover → captions → rendered MP4 → finalize → next episode.**

Publishing to YouTube and Instagram comes later (section 19).

**Why it exists:** Idea, hook, structure, voiceover, captions, and rough edit take hours by hand. The target is minutes.

**Nature of the project:** A passion project built in public. No revenue target for version 1. Success is a tool the owner uses weekly for their own videos.

---

## 2. Goals, non-goals, success criteria

### 2.1 Goals

- **G1:** Go from a topic to a hook-first storyboard in under 2 minutes.
- **G2:** Go from a script to a captioned video with an AI voiceover in under 10 minutes.
- **G3:** Keep every external provider swappable so models and vendors can change based on measured results.
- **G4:** Run entirely on free tiers during the proof of concept (PoC), with the whole stack starting from one command.
- **G5:** Be a clean, tested, open-source codebase that demonstrates sound engineering.
- **G6:** Turn the owner's context into a short story series of 1-3 connected episodes, with consistent characters, distinct voices and continuity from one episode to the next (Story mode, v0.3).

### 2.2 Non-goals (version 1)

- Competing with CapCut, Descript, or Premiere on editing depth.
- Long-form (over 90 seconds) video.
- Team features, billing, multi-tenant administration.
- Native mobile apps.
- Fully automated, no-human-in-the-loop posting.

### 2.3 PoC success criteria

| ID | Criterion |
|---|---|
| SC-1 | Three videos on three unrelated topics are produced end to end. |
| SC-2 | Topic to finished MP4 takes under 15 minutes of wall time, with under 5 minutes of human edits. |
| SC-3 | At least 4 in 5 render jobs succeed without manual intervention. |
| SC-4 | `docker compose up` starts the whole stack. |
| SC-5 | With `PROVIDER_MODE=fake`, the full test suite and an end-to-end run need no API keys. |

---

## 3. Users

**Primary persona: the solo short-form creator.** Makes 60-90 second videos for YouTube Shorts and Instagram Reels. Niche is open: any topic works. Pain: runs out of ideas, weak openings, hours spent on voiceover, captions, and editing.

**Secondary persona: the short-form storyteller.** Tells stories (history, legends, fiction) as short episodic series. Pain: keeping characters looking and sounding the same across episodes, and keeping the plot consistent.

**First user:** the owner, who uses every feature for their own content.

**Language:** English first. Multilingual output is planned after the PoC, with Malayalam as the first non-English target (`VERIFY` provider support, see section 20).

---

## 4. Scope

### 4.1 In the PoC

| Area | Included requirements |
|---|---|
| Project and UI | `PRJ-*`, `UI-*`, `AUTH-1` |
| Topic research | `RES-*` |
| Hooks, script, storyboard | `SCR-*` |
| Stock footage | `AST-*` |
| AI voiceover | `VOX-*` |
| Captions | `CAP-*` |
| Render on the server worker | `RND-*` |
| Export | `EXP-*` |
| Operations | `OPS-*` |

### 4.1a In Story mode (v0.3, after the PoC, ADR 0005)

| Area | Included requirements |
|---|---|
| Story setup and research brief | `STY-*` |
| Characters | `CHR-*` |
| Episodes and continuity | `EPI-*`, `UI-6` |
| AI scene images | `IMG-*` |
| Multi-voice and speaker captions | `VOX-7`, `VOX-8`, `CAP-5` |

`VOX-7` and `CAP-5` are built early, in weeks 5 and 6 (section 18), so the data model does not change twice.

### 4.2 Out of scope for the PoC (do not build)

YouTube and Instagram publishing, scheduling, own-footage upload, Whisper transcription, color grading, silence removal, background music, timeline editor, multi-user auth, billing, topic backlog, competitor watch, voice cloning, multilingual output.

**Out of scope for Story mode (do not build):** non-English stories; links, files or PDFs as context (plain text only); more than 3 episodes per story; AI video generation; lip-sync or talking heads; editing a finalized episode after the next episode has started; AI images for Single projects.

---

## 5. Architecture

### 5.1 Components

```text
Browser
  |  HTTPS
  v
Web app (Next.js, UI only)
  |  REST + generated typed client
  v
API (FastAPI) ---- sends events ----> Inngest ---- runs light steps ----> API (Inngest endpoint)
                                         |
                                         +---- runs render step ------> Worker (Python + Remotion + FFmpeg)

API and Worker both read and write:  Postgres  and  Object storage (Cloudflare R2; MinIO locally)
API calls external providers:        Gemini (text and images), Tavily, ElevenLabs, Pexels
```

### 5.2 Responsibilities

| Component | Owns |
|---|---|
| Web app | UI only. Never calls a provider or the database. |
| API | REST routes, core use cases, light pipeline steps (research, script, voiceover, assets), status. |
| Worker | Heavy media work: the render (Remotion for scene segments, FFmpeg for concat, audio and final encode). Its own Inngest app. The worker image holds Python, Node, Remotion's headless Chrome and FFmpeg. |
| Inngest | Durable multi-step execution, retries, step progress. |
| Postgres | All structured data. |
| Object storage | Audio, footage, caption files, rendered MP4. |

### 5.3 Architecture rules (MUST hold)

- **A1:** The API and the worker never call each other. Inngest triggers each.
- **A2:** All providers sit behind ports (section 12). Core code never imports a vendor SDK.
- **A3:** Every pipeline step is idempotent (section 9.3).
- **A4:** Media files live in object storage, never in Postgres. The database stores keys.
- **A5:** Pipeline data is append-only. Each script edit creates a new version.
- **A6:** Dependencies point inward: `api` and `worker` depend on `adapters` and `core`; `adapters` depend on `core`; `core` depends on nothing in this repo. An `import-linter` contract enforces it.

---

## 6. Technology stack

Pin the latest stable versions at project start and record them in `pyproject.toml` and `package.json`.

| Layer | Choice | Notes |
|---|---|---|
| Frontend | Next.js, TypeScript, Tailwind | UI only. Typed client generated from the API's OpenAPI schema. |
| Backend | Python 3.12 or newer, FastAPI | Async. Pydantic v2 for all validation. |
| Database | Postgres, SQLAlchemy 2.0 (async), Alembic | Prisma ORM is built for TypeScript, so it is not used. |
| Jobs | Inngest with its Python SDK | `VERIFY` FastAPI support for the version you install. |
| Storage | Cloudflare R2 (S3-compatible); MinIO locally | Via `boto3` or `aioboto3`. |
| LLM | Google Gemini, default model `gemini-4-hydrogen` | Free tier. `google-genai` SDK, `generateContent` with a JSON response schema (ADR 0002). `VERIFY` model ID. Model is an env setting. |
| Voice | ElevenLabs, default model `eleven_v4`, fallback `eleven_multilingual_v2` | `VERIFY` availability on your plan and the timestamps option. |
| Research search | Tavily (`tavily-python` SDK) | Free plan has 1,000 credits a month. |
| Stock media | Pexels API | Free. Attribution rules apply. Single projects only. |
| Scene images | Gemini image generation with reference images, model in `GEMINI_IMAGE_MODEL` | Story episodes (ADR 0005). Same `google-genai` SDK. `VERIFY` the model name, reference-image support and free-tier quota. |
| Rendering | Remotion (React + TypeScript) for scene segments and animated captions; FFmpeg for concat, audio mux and final encode | ADR 0004. Remotion is not MIT: free for individuals and companies of up to 3 people, a paid company license above that (`VERIFY`, section 20). `RENDERER=ffmpeg` keeps a license-free fallback. Pin the Remotion version exactly; all `remotion` and `@remotion/*` packages must share one version. |
| Tooling | uv, Ruff, mypy, pytest, structlog, import-linter, Testcontainers | |
| Local runtime | Docker Compose | Postgres, MinIO, Inngest dev server, web, api, worker. |

---

## 7. Repository structure

```text
kadha-studio/
  apps/
    web/                Next.js UI (TypeScript); calls the API through a generated client
    renderer/           Remotion project (TypeScript, React): the KadhaScene composition,
                        caption and scene components, bundled fonts in public/fonts
  backend/              Python (uv workspace)
    pyproject.toml      Dependencies and tool config (ruff, mypy, pytest, import-linter)
    src/kadha_studio/
      core/             Domain models, use cases, ports (Protocols); no vendor imports
      adapters/         Gemini (text and image), Tavily, ElevenLabs, Pexels, R2/MinIO, Remotion, FFmpeg, and fakes
      db/               SQLAlchemy models, Alembic migrations, repositories
      prompts/          Versioned prompt templates and Pydantic output schemas
      config/           Settings (pydantic-settings)
      api/              FastAPI app: routes, dependencies, Inngest functions for light steps
      worker/           Inngest app for heavy jobs: Remotion and FFmpeg render
    assets/fonts/       Bundled fonts (OFL licensed)
    tests/              unit/, contract/, integration/, e2e/, fixtures/
  docs/
    PRD.md              This document
    adr/                Architecture decision records
  docker-compose.yml    Postgres, MinIO, Inngest dev server, web, api, worker
  .env.example          Every environment variable with a comment
  AGENTS.md             Rules for AI agents (Appendix A)
```

---

## 8. Domain model

All ids are UUIDs. All tables have `created_at` and `updated_at` (UTC). Media is referenced by storage key.

| Entity | Fields |
|---|---|
| **User** | id, email. PoC has one fixed user (`AUTH-1`). |
| **Project** | id, user_id, title, language (BCP-47, default `en`), topic_input (nullable, max 500 chars), selected_topic_id (nullable), selected_hook_id (nullable), target_seconds (default 60, range 30-90), status (enum, 9.1), failed_step (nullable), error_code (nullable), error_message (nullable), story_id (nullable), episode_number (nullable, 1-3). A Project with a `story_id` is a Story **episode**; without one it is a **Single**. |
| **ResearchRun** | id, project_id, query (nullable), state, queries_run (jsonb list), summary (nullable) |
| **Topic** | id, research_run_id (nullable for custom topics), project_id, title, angle, rationale, sources (jsonb list of `{title, url}`), rank, is_custom |
| **Hook** | id, project_id, text (max 20 words), style (`question`, `bold_claim`, `pattern_interrupt`, `story`, `stat`), score (nullable) |
| **Script** | id, project_id, version (int, increments), title, language, call_to_action (nullable), est_total_seconds |
| **Scene** | id, script_id, position (int from 0), lines (jsonb list of `{speaker, text}`, 1-6 lines; `speaker` is `narrator` or a Character id), visual_description, on_screen_text (nullable), search_keywords (list of 2-4 English strings), character_ids (jsonb list, 0-3, characters shown on screen; episodes only), image_prompt (nullable; episodes only), est_duration_s, locked (bool). A Single scene has exactly one `narrator` line. The API also exposes `narration`, the lines' text joined with spaces (ADR 0005). |
| **Asset** | id, scene_id, provider (`pexels` or `generated`), provider_asset_id, kind (`video` or `image`), source_url (nullable for generated), storage_key (nullable until downloaded), width, height, duration_s (nullable), attribution (jsonb `{author, page_url}`, nullable for generated), prompt (nullable; generated images only), is_selected, rank |
| **Voiceover** | id, scene_id, line_index, speaker, provider, model, voice_id, text_hash, storage_key, audio_format, duration_s, word_timings (jsonb list of `{word, start_s, end_s}`), timings_estimated (bool), characters_used. One row per scene line (VOX-7). |
| **Story** | id, user_id, title, language (`en` only for now), context (plain text, 20-4,000 chars), episode_count (1-3), target_seconds (30-90, per episode), visual_style (max 200 chars, for example "painterly, warm light, Kerala village"), narrator_voice_id, status (enum, 9.5), failed_step (nullable), error_code (nullable), error_message (nullable) |
| **StoryBrief** | id, story_id, version (int, append-only), logline, setting, tone, key_facts (jsonb list of `{text, source_urls, from_context}`), creative_notes, sources (jsonb list of `{title, url}`), queries_run (jsonb list) |
| **Character** | id, story_id, position, name, role (`protagonist`, `antagonist`, `supporting`), traits, visual_description, voice_id, caption_color, reference_image_key (nullable), reference_approved (bool) |
| **EpisodePlan** | id, story_id, number (1-3), title, beat_summary, cliffhanger (nullable; null for the last episode), project_id (nullable until the episode starts) |
| **StoryMemory** | id, story_id, episode_number, script_version, summary (max 120 words), character_changes (jsonb list of `{character_id, change}`), open_threads (jsonb list of strings) |
| **RenderJob** | id, project_id, script_version, state, output_key (nullable), thumbnail_key (nullable), duration_s (nullable), progress (`{done, total}`), error_code (nullable), error_message (nullable), started_at, finished_at |
| **StepExecution** | id, project_id, step, input_hash, state, output_ref (jsonb), attempts, error_code, error_message, started_at, finished_at. Unique on (project_id, step, input_hash). |
| **UsageRecord** | id, project_id, provider, operation, units (number), unit_type (`calls`, `characters`, `credits`, `seconds`), est_cost_usd (nullable) |

Rule: deleting a Project deletes its rows and its storage keys (`PRJ-3`). Deleting a Story deletes its episodes, characters, reference images and all their media.

---

## 9. Pipeline and state machine

### 9.1 Project status

```text
DRAFT -> RESEARCHED -> SCRIPTED -> VOICED -> ASSEMBLED -> RENDERED -> FINALIZED (episodes only)
Any state -> FAILED (records failed_step and error_code); retry resumes from failed_step.
```

- A user who supplies their own topic MAY go `DRAFT -> SCRIPTED` without running research.
- A Story episode starts at `DRAFT` and goes straight to `SCRIPTED`; its research lives on the Story (9.5). `FINALIZED` makes the episode read-only (EPI-6). Reopening moves it back to `RENDERED` (EPI-7).
- Editing the script after `VOICED` or later invalidates voiceover, assets, and render. The status moves back to `SCRIPTED`. Cached voiceovers and downloaded assets are reused when their inputs are unchanged.

### 9.2 Steps, owners, and events

| Step | Runs in | Inngest event | Reads | Writes | Provider |
|---|---|---|---|---|---|
| `research` | API | `project/research.requested` | topic_input, language | ResearchRun, Topic[] | Tavily, Gemini |
| `script` | API | `project/script.requested` | selected topic, language, target_seconds | Hook[], Script, Scene[] | Gemini |
| `voiceover` | API | `project/voiceover.requested` | Scene[] | Voiceover[] | ElevenLabs |
| `assets` | API | `project/assets.requested` | Scene[].search_keywords | Asset[] | Pexels |
| `render` | Worker | `project/render.requested` | Scene[], Voiceover[], Asset[] | RenderJob, MP4 | Remotion, FFmpeg |

Story mode steps (ADR 0005):

| Step | Runs in | Inngest event | Reads | Writes | Provider |
|---|---|---|---|---|---|
| `story_research` | API | `story/research.requested` | context | StoryBrief | Tavily, Gemini |
| `cast` | API | `story/cast.requested` | latest StoryBrief | Character[] | Gemini |
| `character_image` | API | `story/character_image.requested` | Character, visual_style | reference image | Image provider |
| `episode_plan` | API | `story/plan.requested` | brief, characters, episode_count | EpisodePlan[] | Gemini |
| `script` (episode) | API | `project/script.requested` | brief, characters, EpisodePlan[N], StoryMemory[1..N-1] | Hook[], Script, Scene[] | Gemini |
| `images` | API | `project/images.requested` | Scene[], approved reference images, visual_style | Asset[] (generated) | Image provider |
| `voiceover` (episode) | API | `project/voiceover.requested` | Scene[].lines, character and narrator voices | Voiceover[] per line | ElevenLabs |
| `memory` | API | `project/finalize.requested` | final Script | StoryMemory | Gemini |

Episodes use `images` in place of `assets`. `render` is the same for both project types.

Each step function uses `step.run` blocks, records a `StepExecution`, and updates Project (or Story) status only on success.

### 9.3 Idempotency

- `input_hash = sha256(canonical_json(inputs))` for the step.
- Before running, look up `StepExecution(project_id, step, input_hash)`. If it succeeded, return its stored `output_ref` and make no provider call.
- Paid provider calls MUST sit inside a step that is skipped on a successful re-run.

### 9.4 Retries and errors

| Error code | Retryable | Meaning |
|---|---|---|
| `PROVIDER_RATE_LIMITED` | Yes | Provider returned 429 or quota message. Exponential backoff, max 3 attempts. |
| `PROVIDER_UNAVAILABLE` | Yes | 5xx or timeout. Same policy. |
| `INVALID_MODEL_OUTPUT` | No (after one internal retry) | LLM output failed schema validation twice. |
| `QUOTA_EXCEEDED` | No | A daily limit from section 15 was reached. API returns HTTP 429. |
| `ASSET_NOT_FOUND` | No | Handled by fallback `AST-5`; only raised if the fallback fails. |
| `RENDER_FAILED` | Yes (once) | Remotion or FFmpeg exited non-zero or timed out. Last 4 KB of stderr stored. |
| `VALIDATION_ERROR` | No | Bad API input. HTTP 422. |
| `PROVIDER_REJECTED` | No | The provider refused the request: bad key, model not on the plan, or rejected input. HTTP 502 (ADR 0006). |

Non-retryable failures raise Inngest's `NonRetriableError`.

### 9.5 Story status (ADR 0005)

```text
DRAFT -> RESEARCHED -> CAST -> PLANNED -> IN_PRODUCTION -> COMPLETE
Any state -> FAILED (records failed_step and error_code); retry resumes from failed_step.
```

- `RESEARCHED`: a StoryBrief exists.
- `CAST`: 1-5 characters exist, and each has a voice and an approved reference image.
- `PLANNED`: an EpisodePlan exists for every episode.
- `IN_PRODUCTION`: episode 1 has started.
- `COMPLETE`: every planned episode is `FINALIZED`. Reopening an episode moves the Story back to `IN_PRODUCTION`.
- Editing the brief after `CAST` does not change existing characters or plans. The user regenerates them on purpose.

---

## 10. Functional requirements

Each requirement has an ID. "AC" is the acceptance criterion a test or demo MUST show.

### 10.1 Project and UI

| ID | Requirement | AC |
|---|---|---|
| PRJ-1 | MUST create a project with title, language (default `en`), optional topic_input, optional target_seconds. | `POST /projects` returns 201 with status `DRAFT`. |
| PRJ-2 | MUST persist every step output and expose live status. | Reloading the page restores the same step, data, and progress. |
| PRJ-3 | MUST delete a project and all its media. | After `DELETE`, no rows and no storage keys remain for the project. |
| PRJ-4 | SHOULD list projects newest first. | List endpoint returns descending `created_at`. |
| AUTH-1 | MUST run single-user when `AUTH_MODE=none`, using one fixed user. Data keeps `user_id`. | All requests work without login; rows carry the fixed user id. |
| UI-1 | MUST provide a single-page wizard: Topic, Hooks, Storyboard, Voice and Footage, Render, Export. | Each step is reachable and restored from API state. |
| UI-2 | MUST poll `GET /projects/{id}/status` every 2 seconds while a step runs, showing per-step progress and errors with a Retry button. | A failed step shows its error and Retry resumes from that step. |
| UI-3 | MUST provide a storyboard editor: inline text edit, lock, reorder, delete, regenerate. | Each action calls the matching endpoint and the list updates. |
| UI-4 | MUST preview the rendered video in the browser and offer download. | `<video>` plays the signed URL; Download saves the MP4. |
| UI-5 | SHOULD be responsive and keyboard-navigable. | All controls reachable by keyboard. |

### 10.2 Research (Topic Research Agent)

| ID | Requirement | AC |
|---|---|---|
| RES-1 | MUST accept a typed topic or run open exploration with no topic. | Both inputs return ideas. |
| RES-2 | MUST return 5-8 ideas, each with title, angle, rationale, and at least one source URL. Every source URL MUST come from the search results of that run. | A test asserts no returned URL is outside the run's search results. |
| RES-3 | MUST bound cost: at most 2 search rounds, at most 3 queries per round, at most 8 searches per run. | A fake-provider test counts search calls and never exceeds 8. |
| RES-4 | MUST expose progress: queries run so far appear in the status response while the run is active. | Status shows `research.queries_run` growing. |
| RES-5 | MUST let the user pick an idea or enter a custom topic. | Selection sets `selected_topic_id`. |
| RES-6 | SHOULD support "more ideas" that excludes titles already shown. | New run returns no duplicate titles. |

**Agent algorithm (MUST follow):**

1. Planner LLM call: with a topic, produce up to 3 queries about the topic, angles, common questions, and recent news. Without a topic, produce up to 3 queries for high-interest short-video subjects.
2. Run searches via `SearchProvider`. Optionally run one more round of up to 3 queries chosen from gaps in results.
3. Synthesizer LLM call: produce `ResearchOutput` (section 13) using only the retrieved snippets.
4. Drop any source URL not present in the retrieved results.

### 10.3 Hooks, script, storyboard

| ID | Requirement | AC |
|---|---|---|
| SCR-1 | MUST generate 5-10 hooks, each at most 20 words, each labeled with a style. | Schema validation passes; style is one of the five values. |
| SCR-2 | MUST let the user select or edit a hook. | `selected_hook_id` set, or hook text updated. |
| SCR-3 | MUST generate a script of 5-10 scenes whose total `est_duration_s` is within 15% of `target_seconds`, with each scene 3-15 seconds. Scene 0 narration MUST begin with the selected hook. | Code validates ranges; invalid output triggers the retry rule (section 13). |
| SCR-4 | MUST give every scene a `visual_description` and 2-4 `search_keywords` in English, even when narration is in another language. | Keywords are English; checked by schema and a fixture test. |
| SCR-5 | MUST let the user edit narration, visual description, and on-screen text. Each save creates a new Script version; earlier versions are never changed. | After two edits, three versions exist and the first is unchanged. |
| SCR-6 | MUST regenerate a single scene without touching locked scenes. | Locked scene rows are byte-identical after regeneration. |
| SCR-7 | MUST reorder and delete scenes, keeping at least 3. | Deleting below 3 returns 422. |
| SCR-8 | SHOULD export the plan as Markdown. | Export endpoint returns title, hook, and scenes. |

### 10.4 Assets (stock footage)

| ID | Requirement | AC |
|---|---|---|
| AST-1 | MUST search Pexels per scene using `search_keywords`, preferring portrait video at 720 px wide or more. | Adapter passes portrait orientation; results sorted by fit. |
| AST-2 | MUST auto-select the top candidate per scene and let the user swap among up to 6 candidates. | Exactly one `is_selected` asset per scene. |
| AST-3 | MUST store attribution for every asset and include it in the export notes. | Export includes author and page URL per asset. |
| AST-4 | MUST download selected assets to storage before render. | Every selected asset has a `storage_key` before `render` starts. |
| AST-5 | MUST fall back when no video is found: use an image; if no image either, use a solid-color background with the scene's on-screen text. The project MUST NOT fail for lack of footage. | A fake-provider test with empty results still renders. |

### 10.5 Voiceover

| ID | Requirement | AC |
|---|---|---|
| VOX-1 | MUST synthesize narration per scene through `TtsProvider`, store the audio, and store word timings. | Each scene has a Voiceover row with `storage_key` and timings. |
| VOX-2 | MUST cache by `(text_hash, voice_id, model, language)`. An unchanged scene MUST NOT call the provider again. | Re-running voiceover makes 0 provider calls for unchanged scenes. |
| VOX-3 | MUST record characters used in `UsageRecord` and enforce `DAILY_TTS_CHARACTER_LIMIT`. | Exceeding the limit returns 429 `QUOTA_EXCEEDED`. |
| VOX-4 | SHOULD let the user choose among a configured list of voice ids. | Voice dropdown lists configured voices. |
| VOX-5 | MUST fall back to `ELEVENLABS_FALLBACK_MODEL` if the primary model is rejected, and log the fallback. | Adapter test simulates rejection and succeeds with the fallback. |
| VOX-6 | MUST validate word timings (monotonic, within audio duration). If timings are missing or invalid, estimate them evenly across the duration and set `timings_estimated=true`. | Test with missing timings still produces captions. |
| VOX-7 | MUST synthesize each scene line with its speaker's voice (the narrator voice, or the character's voice) and build the scene audio by joining the lines with a 0.15 s gap. Word timings are offset into scene time and carry the speaker. A Single scene is one narrator line. | Fake test: a two-speaker scene has ordered timings, each tagged with its speaker, and the audio length equals the lines plus gaps. |
| VOX-8 | MUST count characters per line against `DAILY_TTS_CHARACTER_LIMIT` and cache each line on its own (VOX-2). | Editing one line re-synthesizes only that line. |

### 10.6 Captions

| ID | Requirement | AC |
|---|---|---|
| CAP-1 | MUST build caption cues from word timings in a pure Python function, grouping at most 3 words and 24 characters per cue. Each cue keeps its words with their timings, relative to the scene start. Remotion draws the cues. | Golden-file test on the cue JSON. |
| CAP-2 | MUST style captions: bold sans-serif, white fill, black outline, centered, placed in the lower-middle area (about 65-75% of frame height). The word being spoken MUST be highlighted (accent color and a short scale-in). | Golden still frame (`remotion still`) of a fixture scene; the style constants live in one `captionStyle.ts`. |
| CAP-3 | MUST show a scene's `on_screen_text` in a separate top-aligned style during the first 3 seconds of that scene, with a short fade or slide in and out. | Cue JSON golden file has the on-screen text with the right timing; a still frame at 1 s shows it, one at 3.5 s does not. |
| CAP-4 | MUST render any text safely (braces, backslashes, quotes, emoji) and MUST use only fonts bundled in `apps/renderer/public/fonts`, loaded and awaited before the first frame. No system or web fonts. | Fixture with braces, backslashes and emoji renders without error; the render works with networking off. |
| CAP-5 | MUST color dialogue captions with the speaker's `caption_color`. Narrator captions stay white. A cue never mixes two speakers. | Golden cue JSON for a two-speaker scene; a still frame shows a colored dialogue caption. |

### 10.7 Render

| ID | Requirement | AC |
|---|---|---|
| RND-1 | MUST produce an MP4 that meets section 14. | `ffprobe` shows 1080x1920, H.264, AAC, 30 fps, duration within 1 s of the sum of scene durations. |
| RND-2 | MUST run only in the worker. | The API image contains neither FFmpeg, Node, Remotion nor Chrome. |
| RND-3 | MUST cache per-scene segments by input hash so unchanged scenes are not re-rendered. The hash includes the renderer version (the Remotion bundle hash). | Re-render after one scene edit renders one segment. |
| RND-4 | MUST report progress as `{done, total}` scenes. | Status shows progress while rendering. |
| RND-5 | MUST fail with `RENDER_FAILED` and store the last 4 KB of the failing process's stderr (Remotion or FFmpeg). | Forced failure stores the stderr tail. |
| RND-8 | MUST pick the renderer from `RENDERER` (`remotion` default, `ffmpeg` fallback). Both implement the `Renderer` port and produce output that meets section 14. The `ffmpeg` fallback MAY use static captions and no motion. | Contract test runs against both renderers. |
| RND-9 | MUST render offline: Remotion reads media only from the job's temp directory (`--public-dir`), never from the network. | Render passes with the worker's network cut off, apart from storage. |
| RND-6 | MUST enforce a maximum of 90 seconds output and a 10 minute timeout. | Longer input is rejected; a hung process is killed. |
| RND-7 | SHOULD create a JPEG thumbnail from the first frame. | `thumbnail_key` set. |

### 10.8 Export and operations

| ID | Requirement | AC |
|---|---|---|
| EXP-1 | MUST return a signed URL for the MP4 (valid 1 hour) and the script as Markdown. | Both returned by `GET /projects/{id}/export`. |
| EXP-2 | SHOULD include an attribution text for stock assets. | Attribution lists author and URL. |
| OPS-1 | MUST log structured JSON with `project_id`, `step`, `duration_ms`. | Log lines parse as JSON with those keys. |
| OPS-2 | MUST write a `UsageRecord` for every paid or quota-limited provider call. | One record per call in fake and real mode. |
| OPS-3 | MUST enforce the daily limits in section 15 and return HTTP 429 `QUOTA_EXCEEDED` when exceeded. | Test sets a limit of 1 and the second call returns 429. |
| OPS-4 | MUST expose `GET /health` checking database and storage. | Returns 200 when both reachable, 503 otherwise. |
| OPS-5 | MUST start with `docker compose up`, and MUST work with `PROVIDER_MODE=fake` and no API keys. | SC-4 and SC-5 pass. |

### 10.9 Story setup (ADR 0005)

| ID | Requirement | AC |
|---|---|---|
| STY-1 | MUST create a Story with title, context (plain text, 20-4,000 chars), episode_count (1-3), target_seconds (30-90), visual_style and narrator_voice_id. The language MUST be `en`. | `POST /stories` returns 201 with status `DRAFT`; another language returns 422. |
| STY-2 | MUST run a research agent on the context. A planner call produces up to 3 queries; there are at most 2 rounds and at most 6 searches; a synthesizer call then produces a StoryBrief. Every fact's `source_urls` MUST come from this run's search results, or the fact MUST be marked `from_context` with no URLs. | A fake-provider test counts searches (6 or fewer) and checks every URL is in the run's results. |
| STY-3 | MUST let the user edit the brief. Every save creates a new StoryBrief version; earlier versions are never changed. | After two edits, three versions exist and the first is unchanged. |
| STY-4 | MUST keep facts and invention apart: `key_facts` hold sourced or context facts; `creative_notes` say what the story may invent. Both reach the script prompt, labeled. | Schema test and a prompt snapshot. |
| STY-5 | MUST expose research progress (`queries_run`) in the Story status while research runs, as RES-4 does. | Status shows the queries growing. |

### 10.10 Characters

| ID | Requirement | AC |
|---|---|---|
| CHR-1 | MUST suggest 2-5 characters from the brief, each with name, role, traits and visual_description. | Schema validation passes; the count is 2-5. |
| CHR-2 | MUST let the user add, edit, reorder and delete characters, keeping 1-5. | Adding a 6th or deleting the last returns 422. |
| CHR-3 | MUST give each character a voice from the configured list, distinct from the narrator voice and from every other character's voice. | A duplicate voice returns 422. |
| CHR-4 | MUST generate a reference portrait per character from its visual_description and the Story's visual_style. The user approves it or regenerates it with an optional instruction (at most 300 chars). Editing visual_description clears approval. | Approve sets `reference_approved`; an edit resets it to false. |
| CHR-5 | SHOULD play a short preview for each voice, cached per voice id. | A second preview of the same voice makes 0 provider calls. |
| CHR-6 | MUST assign each character a `caption_color` from a fixed palette that stays readable over images. | Colors are unique within a Story. |

### 10.11 Episodes and continuity

| ID | Requirement | AC |
|---|---|---|
| EPI-1 | MUST generate a plan for all episodes at once: title, beat_summary and cliffhanger (none for the last episode). The user can edit every field. | The plan count equals `episode_count`; the last cliffhanger is null. |
| EPI-2 | MUST allow starting episode N only when the Story is `PLANNED` or later and episodes 1 to N-1 are `FINALIZED`. Starting creates the episode's Project. | Starting episode 2 before episode 1 is finalized returns 409. |
| EPI-3 | MUST write the episode script from the brief, characters, EpisodePlan[N] and every earlier StoryMemory. Hooks work as in SCR-1 and SCR-2. Scene 0 opens with the selected hook. For N > 1, a recap of at most 20 words follows the hook within the first 2 scenes. Scene count and duration rules follow SCR-3. | A prompt snapshot contains the memories; a validator checks the hook position and recap length. |
| EPI-4 | MUST tag every line with a speaker: `narrator` or a character of the Story. A character line is at most 30 words, and a speaking character MUST be in that scene's `character_ids`. | Validation rejects unknown speakers, and the section 13 retry rule applies. |
| EPI-5 | MUST end a non-final episode on its plan's cliffhanger and resolve the main thread in the final episode. | Prompt rule snapshot-tested; judged in the manual review. |
| EPI-6 | MUST finalize a `RENDERED` episode by writing a StoryMemory (summary, character changes, open threads). The episode becomes `FINALIZED` and read-only. | After finalize, a scene PATCH returns 409 and a memory row exists. |
| EPI-7 | MUST allow reopening a finalized episode only while the next episode has not started. Reopening deletes that episode's StoryMemory. | Reopening episode N after episode N+1 started returns 409. |
| EPI-8 | MUST export the series as Markdown: brief with sources, characters, and every episode's script with speakers, plus a signed link to each rendered episode. | Export contains every section. |
| UI-6 | MUST provide a Story workspace with sections: Context and brief, Characters, Episode plan, Episodes (each opens the existing wizard, with Images in place of Footage), Export. The project list shows Singles and Stories. | Each section is restored from API state after a reload. |

### 10.12 AI scene images

| ID | Requirement | AC |
|---|---|---|
| IMG-1 | MUST generate one 9:16 image per episode scene through `ImageProvider`. The prompt combines the Story's visual_style and the scene's `image_prompt`. The approved reference images of the scene's `character_ids` (at most 3) are passed as references. | A fake-provider test checks the prompt and the reference images passed. |
| IMG-2 | MUST cache by `sha256(prompt, reference image keys, model)`. An unchanged scene MUST NOT call the provider again. | Re-running `images` makes 0 provider calls for unchanged scenes. |
| IMG-3 | MUST let the user regenerate one scene's image with an optional instruction (at most 300 chars), keep up to 4 candidates per scene, and select one. | Exactly one `is_selected` asset per scene. |
| IMG-4 | MUST enforce `DAILY_IMAGE_LIMIT` and write a `UsageRecord` per image. | With a limit of 1, the second call returns 429 `QUOTA_EXCEEDED`. |
| IMG-5 | MUST NOT fail the episode when an image cannot be made: fall back to the AST-5 solid background. | A fake provider error still renders. |
| IMG-6 | MUST NOT ask for the likeness of a real, identifiable person. Characters and scenes are described by look, never by a real person's name. | Prompt rule plus a snapshot test. |

---

## 11. API

Base path `/api/v1`. JSON in and out. Errors use `{"error": {"code": "<ERROR_CODE>", "message": "...", "details": {}}}`. Long operations return `202 Accepted` and the client polls status.

| Method and path | Purpose | Success |
|---|---|---|
| `POST /projects` | Create project. Body: `title?`, `language?`, `topic_input?`, `target_seconds?` | 201 Project |
| `GET /projects` | List projects, newest first | 200 |
| `GET /projects/{id}` | Get project with latest script summary | 200 |
| `DELETE /projects/{id}` | Delete project and media | 204 |
| `GET /projects/{id}/status` | Overall status, current step, per-step state, progress, error | 200 |
| `POST /projects/{id}/research` | Start research. Body: `query?`, `exclude_titles?` | 202 |
| `GET /projects/{id}/topics` | List topic ideas | 200 |
| `POST /projects/{id}/topics/select` | Body: `topic_id` or `custom_topic` | 200 |
| `POST /projects/{id}/script` | Generate hooks, script, and scenes | 202 |
| `GET /projects/{id}/hooks` | List hooks | 200 |
| `POST /projects/{id}/hooks/select` | Body: `hook_id`, optional `custom_text` (edits that hook). Scene 0 then opens with it in a new script version (ADR 0002) | 200 |
| `GET /projects/{id}/script` | Latest script version with scenes; `?version=N` reads an older one (ADR 0003) | 200 |
| `PATCH /projects/{id}/scenes/{scene_id}` | Edit narration, visual_description, on_screen_text, locked. Every scene change makes a new version; 409 while a step runs (ADR 0003) | 200 (new version) |
| `POST /projects/{id}/scenes/{scene_id}/regenerate` | Regenerate one scene, synchronously. Body: `instruction?` (at most 300 characters). Locked scene: 409 (ADR 0003) | 200 (new version) |
| `POST /projects/{id}/scenes/reorder` | Body: `scene_ids[]` | 200 |
| `DELETE /projects/{id}/scenes/{scene_id}` | Delete scene (minimum 3 remain) | 204 |
| `POST /projects/{id}/voiceover` | Body: `voice_id?` | 202 |
| `GET /voices` | Configured voice ids (`ELEVENLABS_VOICE_IDS`), first one marked default (VOX-4, spec W5) | 200 |
| `POST /projects/{id}/assets/search` | Find footage for all scenes | 202 |
| `GET /projects/{id}/scenes/{scene_id}/assets` | Up to 6 candidates | 200 |
| `POST /projects/{id}/scenes/{scene_id}/assets/select` | Body: `asset_id` | 200 |
| `POST /projects/{id}/render` | Start render | 202 |
| `POST /projects/{id}/retry` | Re-run the failed step of a `FAILED` project (UI-2, ADR 0003) | 202 |
| `GET /projects/{id}/export` | Signed MP4 URL, script Markdown, attribution. Works once a script exists; video fields are `null` before the render (ADR 0003) | 200 |
| `GET /health` | Database and storage check | 200 or 503 |

`PATCH /projects/{id}/scenes/{scene_id}` also accepts `lines` (and, for episodes, `character_ids` and `image_prompt`). For a Single, `narration` still works and sets the one narrator line.

Story mode routes (ADR 0005):

| Method and path | Purpose | Success |
|---|---|---|
| `POST /stories` | Create a Story. Body: `title`, `context`, `episode_count`, `target_seconds?`, `visual_style`, `narrator_voice_id?` | 201 Story |
| `GET /stories` | List Stories, newest first | 200 |
| `GET /stories/{id}` | Story with its brief, characters, plan and episode summaries | 200 |
| `DELETE /stories/{id}` | Delete the Story, its episodes and all media | 204 |
| `GET /stories/{id}/status` | Story status, current step, per-step state, per-episode status, error | 200 |
| `POST /stories/{id}/research` | Run the research agent on the context | 202 |
| `GET /stories/{id}/brief`, `PUT /stories/{id}/brief` | Read the latest brief (`?version=N` for older); save an edit as a new version | 200 |
| `POST /stories/{id}/characters/suggest` | AI suggests the cast | 202 |
| `GET /stories/{id}/characters`, `POST /stories/{id}/characters` | List; add one | 200 / 201 |
| `PATCH /stories/{id}/characters/{cid}`, `DELETE /stories/{id}/characters/{cid}` | Edit; delete | 200 / 204 |
| `POST /stories/{id}/characters/reorder` | Body: `character_ids[]` | 200 |
| `POST /stories/{id}/characters/{cid}/reference-image` | Generate the reference portrait. Body: `instruction?` | 202 |
| `POST /stories/{id}/characters/{cid}/reference-image/approve` | Approve the current reference | 200 |
| `GET /voices` | Configured voices | 200 |
| `POST /voices/{voice_id}/preview` | Signed URL of a cached preview clip | 200 |
| `POST /stories/{id}/plan` | Generate the episode plan | 202 |
| `GET /stories/{id}/plan`, `PATCH /stories/{id}/plan/{n}` | Read; edit one episode's plan | 200 |
| `POST /stories/{id}/episodes/{n}/start` | Create episode N's Project (EPI-2) | 201 Project |
| `POST /projects/{id}/images` | Generate scene images for an episode | 202 |
| `POST /projects/{id}/scenes/{scene_id}/images/regenerate` | Regenerate one scene's image. Body: `instruction?` | 202 |
| `POST /projects/{id}/scenes/{scene_id}/images/select` | Body: `asset_id` | 200 |
| `POST /projects/{id}/finalize` | Write StoryMemory and finalize the episode | 202 |
| `POST /projects/{id}/reopen` | Reopen a finalized episode (EPI-7) | 200 |
| `GET /stories/{id}/export` | Series Markdown and signed links to rendered episodes | 200 |

Status response shape:

```json
{
  "project_id": "uuid",
  "status": "SCRIPTED",
  "current_step": "voiceover",
  "steps": [
    {"name": "research", "state": "succeeded"},
    {"name": "script", "state": "succeeded"},
    {"name": "voiceover", "state": "running", "progress": {"done": 3, "total": 8}},
    {"name": "assets", "state": "pending"},
    {"name": "render", "state": "pending"}
  ],
  "research": {"queries_run": ["..."]},
  "error": null
}
```

---

## 12. Provider ports and adapters

Ports live in `core/ports.py`. Adapters live in `adapters/`. Every port has a real adapter and a fake. `PROVIDER_MODE=fake` wires the fakes.

```python
from typing import Literal, Protocol, TypeVar
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

class LlmProvider(Protocol):
    async def generate(self, *, system: str, user: str, schema: type[T],
                       temperature: float = 0.7) -> T: ...

class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str

class SearchProvider(Protocol):
    async def search(self, query: str, *, max_results: int = 8) -> list[SearchResult]: ...

class WordTiming(BaseModel):
    word: str
    start_s: float
    end_s: float

class SpeechResult(BaseModel):
    audio: bytes
    audio_format: Literal["mp3", "wav"]
    duration_s: float
    word_timings: list[WordTiming]   # may be empty; caller estimates (VOX-6)
    characters_used: int
    model: str                       # the model actually used, after any fallback (ADR 0006)

class TtsProvider(Protocol):
    async def synthesize(self, *, text: str, language: str, voice_id: str,
                         model: str | None = None) -> SpeechResult: ...

class StockAsset(BaseModel):
    provider: str
    provider_asset_id: str
    kind: Literal["video", "image"]
    source_url: str
    width: int
    height: int
    duration_s: float | None
    author: str
    page_url: str

class StockMediaProvider(Protocol):
    async def search(self, query: str, *, kind: Literal["video", "image"],
                     orientation: Literal["portrait", "landscape"] = "portrait",
                     max_results: int = 10) -> list[StockAsset]: ...
    async def download(self, asset: StockAsset) -> bytes: ...

class StorageProvider(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def exists(self, key: str) -> bool: ...
    async def signed_url(self, key: str, expires_s: int = 3600) -> str: ...
    async def delete(self, key: str) -> None: ...

class Renderer(Protocol):
    async def render(self, plan: "RenderPlan") -> "RenderResult": ...

class GeneratedImage(BaseModel):
    image: bytes
    mime_type: Literal["image/png", "image/jpeg"]
    width: int
    height: int
    model: str

class ImageProvider(Protocol):          # Story mode, ADR 0005
    async def generate(self, *, prompt: str, references: list[bytes],
                       aspect_ratio: Literal["9:16", "1:1"]) -> GeneratedImage: ...
```

`TtsProvider` does not change for multi-voice. Core synthesizes one line at a time with that speaker's voice (VOX-7).

**Adapter rules**

- `GeminiLlm`: request JSON that matches the Pydantic schema; parse and validate; map 429 to `PROVIDER_RATE_LIMITED`.
- `ElevenLabsTts`: call the timestamps variant of the endpoint for the configured model; convert character-level alignment into word timings; map failures to the error codes in 9.4. `VERIFY` that `eleven_v4` (Text to Dialogue API) returns timings; if not, use `eleven_multilingual_v2` or ElevenLabs forced alignment.
- `TavilySearch`: basic search depth; 1 credit per call.
- `PexelsMedia`: send the API key in the `Authorization` header; request portrait orientation; return author and page URL for attribution.
- `S3Storage`: works against R2 and MinIO through `S3_ENDPOINT_URL`.
- `RemotionRenderer` (default): a pure function builds each scene's input props (JSON) and the `npx remotion render` argument list; a subprocess runner with timeout runs it. It uses the FFmpeg command builders for concat, audio and the final pass. No Node code is imported into Python; the only interface is the CLI plus a props file.
- `FfmpegRenderer` (fallback): pure command builders (section 14) plus a subprocess runner with timeout.
- `GeminiImage`: Gemini image generation through the `google-genai` SDK, with reference images passed as image parts; model from `GEMINI_IMAGE_MODEL`; map 429 to `PROVIDER_RATE_LIMITED` and a safety block to a non-retryable error that triggers IMG-5. `VERIFY` the model name, reference-image support, the aspect-ratio option and the free-tier quota.

**Fakes (deterministic, no network)**

- `FakeLlm`: returns canned fixtures per schema.
- `FakeSearch`: returns a fixed result list.
- `FakeTts`: returns silent WAV of 1 second per 3 words with synthetic word timings.
- `FakeStock`: returns small bundled test clips.
- `FakeStorage`: local directory.
- `FakeImage`: returns small bundled fixture PNGs (no new dependency).

---

## 13. LLM output schemas and prompt rules

### 13.1 Schemas (Pydantic v2)

```python
class TopicIdea(BaseModel):
    title: str
    angle: str
    rationale: str
    source_urls: list[str]          # must be subset of retrieved URLs

class ResearchOutput(BaseModel):
    topics: list[TopicIdea]         # 5-8

class HookDraft(BaseModel):
    text: str                       # <= 20 words
    style: Literal["question", "bold_claim", "pattern_interrupt", "story", "stat"]

class HookSet(BaseModel):
    hooks: list[HookDraft]          # 5-10

class SceneDraft(BaseModel):
    narration: str
    visual_description: str
    on_screen_text: str | None
    search_keywords: list[str]      # 2-4, English
    est_duration_s: float           # 3-15

class ScriptOutput(BaseModel):
    title: str
    scenes: list[SceneDraft]        # 5-10
    call_to_action: str | None
```

Story mode schemas (ADR 0005):

```python
class BriefFact(BaseModel):
    text: str
    source_urls: list[str]          # subset of retrieved URLs; empty when from_context
    from_context: bool

class StoryBriefOutput(BaseModel):
    logline: str                    # <= 30 words
    setting: str
    tone: str
    key_facts: list[BriefFact]      # 5-12
    creative_notes: str

class CharacterDraft(BaseModel):
    name: str
    role: Literal["protagonist", "antagonist", "supporting"]
    traits: str
    visual_description: str         # look only, never a real person's likeness

class CastOutput(BaseModel):
    characters: list[CharacterDraft]    # 2-5

class EpisodeBeat(BaseModel):
    title: str
    beat_summary: str
    cliffhanger: str | None         # None only for the last episode

class EpisodePlanOutput(BaseModel):
    episodes: list[EpisodeBeat]     # exactly episode_count

class Line(BaseModel):
    speaker: str                    # "narrator" or a character name; code maps names to ids
    text: str                       # character lines <= 30 words

class EpisodeSceneDraft(BaseModel):
    lines: list[Line]               # 1-6
    character_names: list[str]      # 0-3, on screen
    image_prompt: str
    on_screen_text: str | None
    est_duration_s: float           # 3-15

class EpisodeScriptOutput(BaseModel):
    title: str
    scenes: list[EpisodeSceneDraft] # 5-10
    call_to_action: str | None

class CharacterChange(BaseModel):
    character_name: str
    change: str

class StoryMemoryOutput(BaseModel):
    summary: str                    # <= 120 words
    character_changes: list[CharacterChange]
    open_threads: list[str]
```

### 13.2 Rules

- Prompts live in `prompts/<name>/v<N>.md` (Jinja2 templates) with their schema in the same package. Prompts are versioned; a new version is a new file.
- Every LLM call goes through `LlmProvider.generate` with a schema.
- Validate ranges in code (word counts, scene counts, total duration). On failure, retry once with the validation error appended to the prompt. If it fails again, raise `INVALID_MODEL_OUTPUT`.
- Narration language equals `project.language`. `search_keywords` are always English.
- Speaking-rate estimate for `est_duration_s`: about 2.5 words per second in English. Recompute from real voiceover duration after `voiceover`.
- Snapshot-test the rendered prompts so changes show in review.
- Story prompts receive the brief's facts and creative notes labeled separately (STY-4), the characters by name with traits, and earlier StoryMemory in episode order. Speaker and character names in LLM output are mapped to ids in code; an unknown name fails validation (EPI-4).
- Image prompts describe look, setting, lighting and framing. They never name a real person (IMG-6).

---

## 14. Rendering specification

**Output:** MP4 container, H.264 video (`libx264`, `yuv420p`, CRF 20, preset medium), 1080x1920, 30 fps, AAC audio 48 kHz stereo (192 kbps), `-movflags +faststart`. Maximum 90 seconds.

**Timing:** For scene `i`, `duration_i = max(voiceover_i.duration_s + 0.25, 2.0)`. `start_i` is the sum of earlier durations. Caption times are offset by `start_i`.

**Pipeline (worker, `RENDERER=remotion`):**

1. Download assets and audio into the job's temp directory, which is passed to Remotion as `--public-dir`.
2. **Segment per scene (Remotion):** render the `KadhaScene` composition once per scene with that scene's props: `{asset: {file, kind, width, height, duration_s} | null, duration_s, cues, on_screen_text, theme}`. The composition is 1080x1920 at 30 fps, and its length comes from `duration_i` through `calculateMetadata`. Inside it:
   - **Video:** cover-fit and center (`objectFit: cover`); loop if shorter than the scene. Use `OffthreadVideo`.
   - **Image:** a slow Ken Burns zoom and pan over `duration_i`.
   - **No asset:** a solid or gradient background with the on-screen text large in the center (AST-5).
   - **Captions:** the CAP-1 cues, with the current word highlighted (CAP-2), plus the on-screen text for the first 3 s (CAP-3).
   - **Transitions:** a short fade-in over the first 6 frames of every scene after the first. Transitions stay inside the scene so segments can be cached and concatenated.
   Render a silent H.264 segment (`--codec h264 --crf 18 --muted`, `yuv420p`). Cache it by `sha256(scene props + asset_key + renderer bundle hash)`.
3. **Concatenate** the segments with the FFmpeg concat demuxer (`-c copy`).
4. **Audio (FFmpeg):** build each scene's audio from its line voiceovers joined with a 0.15 s gap (VOX-7), then concatenate the scenes, padding each to `duration_i` with silence. `voiceover_i.duration_s` in the timing rule is the joined scene audio length.
5. **Final pass (FFmpeg):** mux the audio and encode with the output settings above. Captions are already in the frames, so there is no subtitle burn.
6. Make the thumbnail (RND-7), upload the MP4 and the thumbnail, and update `RenderJob`.

With `RENDERER=ffmpeg`, step 2 uses `build_segment_cmd` (scale-to-cover, trim or loop, image zoom, solid fallback), and the final pass burns static ASS captions with the `ass` filter and `fontsdir`. This extends the Week 2 `FfmpegRenderer`.

**Pure builders, tested with golden files:**

- Python: `build_caption_cues`, `build_scene_props`, `build_remotion_cmd`, `build_concat_cmd`, `build_audio_cmd`, `build_final_cmd`.
- The renderer project: a few `remotion still` golden frames of fixture scenes (video, image, no asset, long caption), compared with a small pixel tolerance.

The subprocess runner is separate from the builders. `REMOTION_CONCURRENCY` sets Remotion's `--concurrency`.

**Remotion project (`apps/renderer`):**

- One composition, `KadhaScene`, with a Zod schema for its props. Python writes props that match that schema; a contract test validates the Python fixture JSON against the Zod schema.
- The worker image bundles the project once at build time (`npx remotion bundle`) and renders from the bundle, so there is no bundling per job.
- Remotion's Chrome Headless Shell is installed at image build (`npx remotion browser ensure`), never at runtime.

**Fonts and caption style:**

- SIL OFL fonts live in `apps/renderer/public/fonts` and load with `@remotion/fonts` (or `FontFace`) before the first frame. Start with Noto Sans Bold. For Malayalam later, add Noto Sans Malayalam; Chrome shapes complex scripts with HarfBuzz, so shaping comes with the renderer (still `VERIFY` with a test render). The FFmpeg fallback keeps its own copy in `backend/assets/fonts`.
- Caption style: bold, white, black outline, centered, lower-middle, with the spoken word highlighted. On-screen text style: top-aligned, smaller, shown for the first 3 seconds of its scene.
- Speaker colors (CAP-5): each cue carries `speaker_color`; dialogue cues use the character's `caption_color` for the fill, narrator cues stay white. Story episodes use generated images, which take the existing image (Ken Burns) path, so no new composition is needed.

---

## 15. Configuration (environment variables)

All settings load through `pydantic-settings` into one typed object. `.env.example` lists every variable.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `local` | `local`, `test`, `prod` |
| `LOG_LEVEL` | `INFO` | Logging level |
| `AUTH_MODE` | `none` | Single-user mode in the PoC |
| `PROVIDER_MODE` | `real` | `real` or `fake` |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | CORS origin |
| `DATABASE_URL` | none | Postgres URL (async driver) |
| `INNGEST_DEV` | `1` locally | Use the Inngest dev server |
| `INNGEST_EVENT_KEY`, `INNGEST_SIGNING_KEY` | none | Required outside dev |
| `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | MinIO locally | R2 or MinIO |
| `S3_REGION` | `auto` | R2 uses `auto` |
| `GEMINI_API_KEY` | none | Google AI key |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | LLM model |
| `GEMINI_THINKING_LEVEL` | `low` | Gemini thinking level: `minimal`, `low`, `medium` or `high` (ADR 0002) |
| `TAVILY_API_KEY` | none | Search key |
| `ELEVENLABS_API_KEY` | none | Voice key |
| `ELEVENLABS_MODEL` | `eleven_v4` | Primary TTS model |
| `ELEVENLABS_FALLBACK_MODEL` | `eleven_multilingual_v2` | Fallback model |
| `ELEVENLABS_VOICE_IDS` | none | Comma-separated voice ids; first is the default |
| `PEXELS_API_KEY` | none | Stock media key |
| `RENDERER` | `remotion` | `remotion` or `ffmpeg` (license-free fallback, RND-8) |
| `REMOTION_CONCURRENCY` | `2` | Remotion `--concurrency` per render; tune against NFR-2 |
| `REMOTION_BUNDLE_DIR` | `/app/renderer-bundle` | Prebuilt Remotion bundle in the worker image |
| `MAX_VIDEO_SECONDS` | `90` | Hard cap |
| `DAILY_LLM_CALL_LIMIT` | `200` | Per user per day |
| `DAILY_TTS_CHARACTER_LIMIT` | `10000` | Per user per day |
| `DAILY_RENDER_LIMIT` | `20` | Per user per day |
| `GEMINI_IMAGE_MODEL` | none (`VERIFY`) | Image model for Story mode (ADR 0005) |
| `DAILY_IMAGE_LIMIT` | `60` | Generated images per user per day (IMG-4) |
| `MAX_STORY_EPISODES` | `3` | Hard cap on `episode_count` |

`ELEVENLABS_VOICE_IDS` needs at least 6 voices for Story mode: a narrator and up to 5 characters (CHR-3).

---

## 16. Non-functional requirements

| ID | Area | Requirement |
|---|---|---|
| NFR-1 | Performance | Hooks and script return first results in under 15 seconds. |
| NFR-2 | Performance | A 60-second video renders in under 5 minutes on a modest 2-vCPU server with at least 4 GB RAM (Remotion's headless Chrome needs the memory). `VERIFY` with a benchmark in Week 6; if Remotion misses it, cache segments more aggressively, lower the segment quality, or raise the server size before falling back to `ffmpeg`. |
| NFR-3 | Reliability | Retried steps never repeat paid provider calls (section 9.3). |
| NFR-4 | Security | Media served only through signed URLs; secrets only in environment variables; never logged. |
| NFR-5 | Security | Input limits: topic_input 500 chars; scene text 600 chars; story context 4,000 chars; visual_style 200 chars; regenerate instructions 300 chars; reject larger with 422. |
| NFR-6 | Privacy | Deleting a project removes its data. Do not send private user content to free-tier LLM calls (`VERIFY` data-use terms). |
| NFR-7 | Cost | Free tiers first; every paid or limited call recorded in `UsageRecord`. |
| NFR-8 | Maintainability | `mypy` clean in strict mode for `core`; Ruff clean; import-linter contract passes. |
| NFR-9 | Portability | The whole stack runs from `docker compose up`. |
| NFR-10 | Accessibility | UI keyboard-navigable; captions burned into every video. |

---

## 17. Testing and definition of done

### 17.1 Test layers

- **Unit (pytest):** core use cases against fakes, no network.
- **Contract:** one shared suite per port, run against the fake and optionally the real adapter (marked `@pytest.mark.live`, skipped by default).
- **Integration:** repositories and the state machine against a real Postgres (Testcontainers).
- **Golden-file:** prompt rendering, caption cues, scene props and Remotion commands, FFmpeg commands, ASS output (fallback), and Remotion still frames of fixture scenes.
- **Renderer project (`apps/renderer`, runs in CI):** `npm run typecheck`, a Zod contract test against the Python fixture props, and a smoke render of a 2-second fixture scene.
- **End-to-end (fake mode, runs in CI):**
  - `E2E-1`: create project, research, pick topic, script, voiceover, assets, render, export. `ffprobe` confirms 1080x1920, H.264, AAC, 30 fps, duration within 1 second of the expected total.
  - `E2E-2`: delete project removes rows and storage keys.
  - `E2E-3`: failing step then retry resumes from the failed step without repeating completed steps.
  - `E2E-4` (Story mode): create a 2-episode Story, research, cast, approve reference images, plan, then episode 1 through render and finalize; episode 2's script prompt contains episode 1's memory and its scenes contain a recap; render episode 2, finalize, and the Story is `COMPLETE`.
- **Golden-file additions for Story mode:** story prompts (brief, cast, plan, episode script, memory), multi-speaker cue JSON, and a still frame with a colored dialogue caption.
- **Manual real-provider smoke test:** one real run before each release, recorded in the PR.

### 17.2 Definition of done (per task)

1. Implements the referenced requirement IDs and meets their ACs.
2. Tests added and passing; coverage of new core code is meaningful, not padded.
3. `ruff`, `mypy`, `pytest`, and import-linter pass; Alembic migration check passes.
4. No vendor import inside `core/`.
5. `.env.example` and docs updated when configuration changes.
6. An ADR in `docs/adr/` for any decision that changes this document.

---

## 18. Build plan

Build in vertical slices. Each week ends with something runnable.

| Week | Deliverable | Requirement IDs |
|---|---|---|
| 1 | Monorepo, Docker Compose (Postgres, MinIO, Inngest dev server), CI, config, ports with fakes, state machine, health endpoint | `OPS-4`, `OPS-5`, `NFR-8`, `NFR-9` |
| 2 | Walking skeleton: a fake-provider pipeline that renders a placeholder MP4 end to end (`E2E-1` in fake mode) | `PRJ-1`, `PRJ-2`, `RND-1`, `RND-2` |
| 3 | Real research and script: Tavily and Gemini adapters, agent, hooks, script, storyboard | `RES-*`, `SCR-1` to `SCR-4` |
| 4 | Storyboard editor UI, script versions, export of the plan. **Release v0.1.** | `SCR-5` to `SCR-8`, `UI-1` to `UI-3` |
| 5 | Pexels assets and ElevenLabs voiceover **per line** (Scene `narration` becomes `lines`; a Single scene is one narrator line) | `AST-*`, `VOX-1` to `VOX-5`, `VOX-7` |
| 6 | Remotion renderer (`apps/renderer`, `KadhaScene`), animated captions from word timings with speaker colors, and the render on the worker; FFmpeg kept as the fallback | `CAP-*` (incl. `CAP-5`), `VOX-6`, `RND-3` to `RND-9` |
| 7 | Hardening: retries, idempotency, usage limits, progress UI, error states | `OPS-1` to `OPS-3`, `UI-2`, `NFR-3`, `NFR-5` |
| 8 | PoC review against SC-1 to SC-5, recorded demo, README. **Release v0.2 (PoC complete).** | `SC-*`, `UI-4`, `EXP-*` |
| 9 | Story setup: Story and StoryBrief, story research agent, brief editor, Story workspace shell | `STY-*`, `UI-6` (part) |
| 10 | Characters: cast suggestion, character editor, voices and previews, `ImageProvider` with Gemini and fake adapters, reference portraits | `CHR-*`, `IMG-6` |
| 11 | Episode plan, episode script with dialogue and continuity, scene images | `EPI-1` to `EPI-5`, `IMG-1` to `IMG-5`, `VOX-8` |
| 12 | Finalize and StoryMemory, episodes 2 and 3, reopen, series export, `E2E-4`. **Release v0.3 (Story mode).** | `EPI-6` to `EPI-8`, `UI-6` |

Build-time checks:

- [ ] Before week 1: confirm the Inngest Python SDK version you install supports FastAPI and your Python version.
- [ ] Before week 3: check the free-tier limits for `gemini-4-hydrogen` in Google AI Studio and which API style your SDK uses.
- [ ] Week 5: confirm `eleven_v4` works on your ElevenLabs plan and returns usable word timings; if not, use `eleven_multilingual_v2` or forced alignment.
- [ ] Before week 6: read the current Remotion license and confirm you qualify for the free tier; pin the latest stable Remotion version; check that its headless Chrome runs in the worker's base image (Debian/Ubuntu, not Alpine).
- [ ] Week 6: benchmark a 60-second render against NFR-2 and record the result in the spec.
- [ ] Before week 9: decide on the Gemini text quota. The free tier allows 20 requests a day, and a 3-episode Story needs about 15-20 LLM calls (billing, another model, or a lower `DAILY_LLM_CALL_LIMIT`).
- [ ] Before week 10: pick `GEMINI_IMAGE_MODEL`; confirm it accepts reference images and a 9:16 aspect ratio, and check its free-tier quota and data-use terms.
- [ ] Before week 10: configure at least 6 ElevenLabs voices and check the monthly credits against about 5,000 characters per 3-episode Story.

---

## 19. Roadmap after the PoC

| Phase | Items |
|---|---|
| v0.3 (weeks 9-12) | Story mode (ADR 0005): sections 4.1a and 10.9-10.12 |
| v0.4 | YouTube publishing (OAuth, upload as a Short, test mode first), color grading with LUT presets, silence removal, own-footage upload with Whisper, background music |
| Later | Instagram Reels publishing, scheduling, timeline editor (evaluate open-source foundations first), topic backlog, competitor watch, voice cloning with consent checks, multilingual output (Malayalam first, including Story mode), stories longer than 3 episodes, links and files as story context, AI images for Single projects, ElevenLabs Text to Dialogue for multi-voice scenes, performance analytics, multi-user auth and billing |

**Multilingual groundwork already in the PoC:** a language code on every project, script, and voiceover; scripts generated directly in the target language; English `search_keywords`; fonts and prompts kept in configuration. Before enabling any language: test the voice, word timings, and caption rendering in that language.

**Provider switching:** switch a provider only after a benchmark.

| Measure | How | Switch when |
|---|---|---|
| Voice quality | Blind 1-5 rating of 10 clips per provider per language | An alternative averages 0.5 or more higher |
| Reliability | Share of runs finishing without retry | Free-tier failures exceed 1 in 10 runs |
| Language coverage | Target languages rated 3 or higher out of 5 | A target language falls below 3 |
| Cost | Cost per finished video minute from `UsageRecord` | A paid option fixes a quality or reliability gap |

These are starting thresholds; adjust after the first benchmark.

---

## 20. Third-party constraints (`VERIFY` before relying on them)

- **Gemini API:** free tier has rate and daily limits, and free-tier data may be used to improve Google products. Keep private user content out of PoC prompts. Model names and limits change often.
- **ElevenLabs:** the free plan gives about 10,000 credits a month, has no commercial license, and needs attribution. Use a paid plan before monetized videos. Malayalam support in the chosen model is unconfirmed.
- **Gemini image generation:** image models may have little or no free tier, and generated images may carry a watermark (for example SynthID). Check the model name, quota, reference-image support and terms before week 10.
- **Tavily:** the free plan gives 1,000 credits a month; searches stop at the limit.
- **Pexels:** free API with attribution and usage rules; show attribution in exports.
- **YouTube Data API:** daily quota units, costly uploads, and unverified projects may be limited to private uploads until audited. Use test mode first.
- **Instagram Graph API:** needs a Business or Creator account linked to a Facebook Page, plus app review.
- **Remotion:** used for rendering (ADR 0004). It is source-available under the Remotion License, not MIT. It is free for individuals, non-profits, and for-profit companies with up to 3 employees; larger companies need a paid company license. Kadha Studio's own code stays MIT. The README MUST say that `apps/renderer` depends on Remotion under its own terms, and that `RENDERER=ffmpeg` avoids it. Re-check the terms before each release.
- **Open source:** never commit API keys or OAuth secrets. People who self-host bring their own keys.
- **Policies change.** Re-check current terms for every integration before building it.

---

## 21. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Scope creep | Nothing ships | Strict weekly slices; section 4 is binding |
| Rendering complexity and cost | Slow or failing jobs; a heavier worker image (Node and Chrome) | Per-scene caching, a prebuilt bundle, caps, timeouts, a benchmark in Week 6, and the `ffmpeg` fallback |
| Remotion license | Self-hosters at companies of 4 or more need a paid license | Document it in the README; `RENDERER=ffmpeg` fallback; Remotion code only in `apps/renderer` and the `RemotionRenderer` adapter |
| Free-tier limits (Gemini, Tavily, ElevenLabs, YouTube quota) | Features throttled | Ports, caching, backoff, usage caps, paid tier later |
| Weak research or script quality | Poor output | Source-bound research, schema validation, user edits |
| Voice or language quality (later languages) | Poor multilingual output | Benchmark before enabling a language |
| Employer IP clause | Legal conflict, worse once open source | Review the employment contract; use personal time and equipment |
| Leaked keys in a public repo | Account abuse | Env-only secrets, secret scanning, rotate on any leak |
| Platform policy on AI-generated content | Reduced reach | Keep human review and original input central |
| Stock and music copyright | Takedowns | License-clear sources, show attribution |
| Limited time (full-time job) | Slow progress | Small weekly goals, build in public |
| Gemini text free tier (20 requests a day) | A 3-episode Story needs about 15-20 calls, so one Story a day at most | Decide before week 9; cache every step; usage caps |
| Image model has no free tier | Story mode cannot run on free tiers | `VERIFY` before week 10; fake provider for development; IMG-5 fallback keeps renders working |
| Character drift between images | Characters look different from scene to scene | Approved reference images, a fixed visual_style, at most 3 references per scene, per-scene regenerate |
| Stories about real history or people | Misinformation or likeness problems | Sourced facts kept apart from invention (STY-4); no real-person likeness (IMG-6) |
| ElevenLabs credits with many voices | Voiceover throttled | Per-line cache (VOX-8), cached previews (CHR-5), usage caps |

---

## 22. Decisions log

| Decision | Choice | Reason |
|---|---|---|
| Name | Kadha Studio | "Story" in Malayalam |
| Niche | Open and general | Topics come from the user or the research agent |
| Backend | Python with FastAPI | Owner likes Python; Pydantic typing; Python SDKs for all providers |
| Database access | SQLAlchemy 2.0 async with Alembic | Standard in Python; Prisma ORM is built for TypeScript |
| Frontend | Next.js, UI only | Separates UI from the Python API |
| Jobs | Inngest | Durable steps, retries, simple local dev |
| Storage | Cloudflare R2; MinIO locally | S3-compatible, cheap |
| LLM | Gemini free tier (`gemini-4-hydrogen`) | Free; model is an env setting |
| Voice | ElevenLabs (`eleven_v4`, fallback `eleven_multilingual_v2`) | Owner's choice; many languages |
| Word timings | ElevenLabs timestamps | No extra tool; Whisper later for uploads |
| Search | Tavily free plan | Built for agents; Gemini grounding has little free quota |
| Rendering | Remotion for scenes and captions; FFmpeg for concat, audio and final encode; `ffmpeg` fallback (ADR 0004, replaces "FFmpeg only") | Richer motion and animated word-level captions that hold viewers on Shorts and Reels; a solo owner fits the free license tier (`VERIFY`); the fallback keeps a license-free path |
| Hosting | Docker Compose locally, one VPS later | Cheapest and reproducible |
| License | MIT | Simple and reusable |
| YouTube publishing | After the PoC review | Keeps the PoC slice small |
| Provider changes | After measured benchmarks | Avoid churn |
| Story mode (ADR 0005) | A Story of 1-3 episodes; each episode is a Project, so the v1.1 pipeline is reused | Owner wants episodic stories; reuse keeps the change small |
| Story visuals | AI images with approved character reference images (Gemini) | Stock footage cannot keep a character consistent; AI video is too costly |
| Story voices | Narrator plus one distinct voice per character, synthesized per line | Owner's choice; per-line synthesis reuses `TtsProvider` and its cache |
| Story continuity | Plan every episode up front; write scripts one at a time; StoryMemory written on finalize | Cliffhangers line up, and episode 1 can be fixed before episode 2 is written |
| Story language and context | English only; plain-text context | Keeps v0.3 small; Malayalam and files later |
| Build order | Single PoC first (v0.2), then Story mode (v0.3); YouTube publishing moves to v0.4 | Finish the working pipeline before extending it |

---

## 23. Glossary

- **Hook:** the first line of a video, designed to stop the scroll.
- **Scene:** one beat of the video with narration, visual, and optional on-screen text.
- **Storyboard:** the ordered list of scenes.
- **Port:** an interface in `core` that describes a capability (for example `TtsProvider`).
- **Adapter:** a concrete implementation of a port for one vendor.
- **Step:** one durable unit of the pipeline (for example `voiceover`).
- **Segment:** a rendered, silent, normalized video clip for one scene.
- **PoC:** proof of concept, the first release (v0.2).
- **Single:** a project that makes one standalone video.
- **Story:** a series of 1-3 connected episodes with shared characters (Story mode).
- **Episode:** one video of a Story; a Project with a `story_id`.
- **Story brief:** the researched summary of the owner's context: logline, setting, tone, sourced facts and creative notes.
- **Line:** one spoken sentence or passage in a scene, by the narrator or a character.
- **Reference image:** an approved portrait of a character, passed to the image model to keep the character consistent.
- **Story memory:** the summary, character changes and open threads written when an episode is finalized, read by later episodes.

---

## Appendix A: Suggested `AGENTS.md`

```markdown
# Rules for AI agents working on Kadha Studio

- Read docs/PRD.md first. Implement requirements by ID. Do not build anything in PRD section 4.2.
- Python 3.12+, fully type-hinted, async I/O. `mypy --strict` must pass for `core`.
- `core/` imports no vendor SDK and no framework. Use the ports in `core/ports.py`.
- Every external call goes through an adapter with a fake. Tests use fakes; no network in unit tests.
- Pydantic models validate all input, settings, and LLM output.
- Keep functions small and single-purpose. Prefer pure functions for logic (for example the FFmpeg command builders).
- Do not add a dependency without asking the owner. Do not commit secrets.
- Run `ruff`, `mypy`, `pytest`, and the import-linter contract before declaring a task done.
- If a requirement is unclear or conflicts with the code, stop and ask; then update docs/PRD.md.
- Write an ADR in docs/adr/ for any decision that changes the PRD.
```
