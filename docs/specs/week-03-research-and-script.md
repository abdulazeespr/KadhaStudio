# Spec W3: Real research and script

**PRD:** `docs/PRD.md` section 18, week 3 | **Requirements:** `RES-1` to `RES-6`, `SCR-1` to `SCR-4`
**Status:** Done (live provider check pending keys) | **Date:** 2026-12-09 | **ADR:** 0002

## 1. Goal

Replace the walking-skeleton research and script steps with the real ones:

- the Topic Research Agent (PRD 10.2);
- hooks and a script that meet the SCR ranges, with one retry on bad output (PRD 13.2);
- Gemini and Tavily adapters;
- a basic web UI to run research, pick a topic, write the script and choose a hook.

## 2. Deliverables

| # | Deliverable | Location |
|---|---|---|
| D1 | `GeminiLlm` (google-genai, JSON schema output, error mapping) | `adapters/gemini_llm.py` |
| D2 | `TavilySearch` (tavily-python, basic depth, error mapping) | `adapters/tavily_search.py` |
| D3 | Real-mode wiring; week-5 stand-ins for TTS and stock | `adapters/factory.py`, `adapters/not_ready.py` |
| D4 | Versioned prompts and renderer | `prompts/<name>/v1.md`, `prompts/render.py` |
| D5 | Range checks and retry-once helper | `prompts/rules.py`, `prompts/generation.py` |
| D6 | Research agent (plan, up to 2 rounds, synthesize, URL filter) | `api/steps/research_agent.py`, `api/steps/research.py` |
| D7 | Script step: hooks, script, hook opening | `api/steps/script.py`, `core/text.py`, `db/scripts.py` |
| D8 | `POST /projects/{id}/hooks/select` (SCR-2) | `api/projects.py`, `api/schemas.py` |
| D9 | FakeLlm payload sequences; planner and gap fixtures | `adapters/fakes/llm.py`, `adapters/fakes/fixtures/` |
| D10 | Web UI: project list and create, project page | `apps/web/src/app/` |
| D11 | Regenerated typed client | `apps/web/openapi.json`, `src/lib/api-schema.ts` |

## 3. Design

### 3.1 Research agent (PRD 10.2)

```text
planner (ResearchPlan, ≤3 queries) → round 1 searches
  if < 10 distinct URLs: gaps (ResearchGaps, ≤3 new queries) → round 2 searches
synthesizer (ResearchOutput) on retrieved snippets only (600 chars each)
drop URLs not retrieved; drop ideas with no URL left, or with an excluded or repeated title; keep ≤ 8
```

- Budget: 2 rounds, 3 queries per round, at most 8 searches in total (RES-3). Each Tavily call asks for 8 results.
- Each query is committed to `ResearchRun.queries_run` as soon as its search returns, so the status shows the list growing (RES-4).
- With no topic, the planner looks for high-interest subjects (RES-1). A `query` in the request body overrides `topic_input`.
- Step inputs: topic, language, sorted `exclude_titles`, prompt versions.

### 3.2 Hooks and script

- `HookSet`: 5-10 hooks, each at most 20 words (SCR-1). The style is checked by the schema.
- `ScriptOutput`: 5-10 scenes, each 3-15 s, with a total within 15% of `target_seconds` (SCR-3). Each scene needs non-empty narration and a `visual_description`, plus 2-4 ASCII `search_keywords` (SCR-4).
- If the model output fails the schema or a range check, the call is retried once with the problems appended. A second failure raises `INVALID_MODEL_OUTPUT`, with the problems in `details` (PRD 13.2).
- Scene 0 opens with the first hook; if it doesn't, the code prepends the hook. Hook choice and editing afterwards: ADR 0002 §2.

### 3.3 Prompts

`prompts/<name>/v<N>.md` is a Jinja2 template holding the system text, a `===USER===` line, then the user text. Undefined variables raise an error. `VERSIONS` in `prompts/render.py` names the version in use. Snapshot tests are in `tests/unit/snapshots/prompts/`; refresh them with `UPDATE_SNAPSHOTS=1`.

### 3.4 Web UI

- `/` lists projects and creates one (title, optional topic, language, length).
- `/projects/{id}` has three sections:
  - Research: explore ideas or research the topic, plus "More ideas"; shows the queries run, and the topics with their sources.
  - Topic choice: use a researched topic or write your own.
  - Hooks and script: write hooks and the script, then use or edit a hook; shows the script's scenes.
- The page polls the status every 2 s while a step runs.

## 4. Acceptance criteria

| ID | Criterion | Verified by |
|---|---|---|
| W3-AC1 | Research returns 5-8 ideas, with a topic and without (RES-1, RES-2). | `tests/unit/test_research_agent.py` |
| W3-AC2 | No returned URL is outside the run's search results (RES-2). | same, `test_prompt_rules.py`, `integration/test_projects_api.py` |
| W3-AC3 | A fake planner asking for 10 queries per round makes at most 8 searches (6: 2 x 3) (RES-3). | `test_research_agent.py` |
| W3-AC4 | `research.queries_run` lists every query as it runs (RES-4). | same, and integration |
| W3-AC5 | Selecting an idea sets `selected_topic_id`, and the script uses it (RES-5). | `integration/test_research_and_script.py` |
| W3-AC6 | "More ideas" returns no duplicate titles (RES-6). | same, and unit |
| W3-AC7 | Hooks: 5-10, at most 20 words, valid style (SCR-1). | `test_prompt_rules.py`, integration |
| W3-AC8 | Selecting or editing a hook updates `selected_hook_id` or the text, and adds a script version whose scene 0 opens with the hook (SCR-2). | integration |
| W3-AC9 | Script ranges hold; scene 0 begins with the selected hook; bad output is retried once, then the step fails with `INVALID_MODEL_OUTPUT` (SCR-3). | `test_generation.py`, integration |
| W3-AC10 | Every scene has a `visual_description` and 2-4 English keywords (SCR-4). | `test_prompt_rules.py`, integration |
| W3-AC11 | Gemini and Tavily adapters send the right request and map 429 / 5xx / timeouts to PRD 9.4 codes. | `test_gemini_llm.py`, `test_tavily_search.py` |
| W3-AC12 | Rendered prompts match the snapshots. | `test_prompts.py` |
| W3-AC13 | `docker compose up` (fake mode) runs research, more ideas, script and hook select through Inngest. | Manual run, logged in `docs/PROGRESS.md` |
| W3-AC14 | The live contract tests pass against Gemini and Tavily. | `uv run pytest --live` (**pending: needs keys**) |

## 5. Out of scope for week 3

- Scene editing, locking, reordering, deleting and single-scene regeneration (SCR-5 to SCR-8, week 4).
- Usage limits and `UsageRecord` (week 7).
- The ElevenLabs and Pexels adapters (week 5).
- Hook scoring.
