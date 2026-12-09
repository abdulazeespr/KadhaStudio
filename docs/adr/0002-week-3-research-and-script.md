# ADR 0002: Week 3 research and script decisions

**Status:** Accepted | **Date:** 2026-12-09 | **Spec:** `docs/specs/week-03-research-and-script.md`

## Context

Week 3 adds the real research agent and script generation. Four points were open in the PRD or needed the owner's approval (AGENTS.md: new dependencies; PRD 17: an ADR for any decision that changes the PRD).

## Decisions

### 1. Official SDKs: `google-genai` and `tavily-python`

The owner approved both. Only `adapters/` imports them; import-linter forbids `google` and `tavily` in `core`.

- `GeminiLlm` calls `generateContent` through `client.aio.models.generate_content` with `response_mime_type="application/json"` and `response_json_schema` set from the Pydantic schema. It then validates the text with the Pydantic schema. This answers the PRD 6 `VERIFY` on API style: `generateContent`, not Interactions.
- The SDK makes one attempt per call (`HttpRetryOptions(attempts=1)`, 90 s timeout); retries stay with Inngest (PRD 9.4).
- `tavily-python` ships no type hints; mypy ignores its imports.
- Both adapters accept an injected `httpx.AsyncClient`, so unit tests use `httpx.MockTransport` and never touch the network.

### 1a. Gemini thinking level `low` (added after the first live run)

The first live run failed at research synthesis. With the model's default thinking, the call on an 18,000-character prompt (about 23 search snippets) ran for 81 s, then returned 504 `DEADLINE_EXCEEDED`; under load it also returned 503 'high demand'. With `thinking_level=LOW`, the same call took 8.5 s and returned 6 valid topics. Every LLM call here fills a fixed JSON schema, so heavy reasoning adds delay, not quality. New setting `GEMINI_THINKING_LEVEL` (`minimal`, `low`, `medium` or `high`), default `low`, added to PRD 15, `.env.example` and Compose.

### 2. Hook selection writes a new script version (SCR-2 with SCR-3)

`POST /projects/{id}/script` still makes hooks and the script in one step (PRD 11). The step picks the first, strongest hook, and scene 0 opens with it. If the model leaves the hook out, the code prepends it instead of spending a retry.

`POST /projects/{id}/hooks/select` takes `hook_id` (required) and `custom_text` (optional, at most 20 words). The PRD's "`hook_id` or `custom_text`" becomes "`hook_id`, and optionally `custom_text`", so a custom hook keeps a style and an id. The endpoint:

1. Optionally rewrites the hook's text, then selects it.
2. Swaps the old hook at the start of scene 0 for the new one. If the user rewrote the opening, it puts the new hook in front.
3. If scene 0 changed, saves a new script version (earlier versions are never edited, as SCR-5 requires). Scene 0's `est_duration_s` changes by the word difference at 2.5 words per second. A project past `SCRIPTED` moves back to `SCRIPTED` (PRD 9.1).

### 3. Research budget details (RES-3)

- 8 results per Tavily query: basic depth costs 1 credit whatever the count, and more snippets help the synthesizer.
- Round 2 (gap queries, one extra LLM call) runs only when round 1 found fewer than 10 distinct URLs. This saves free-tier LLM calls when round 1 is already rich.
- "More ideas" (RES-6) is a new research run with `exclude_titles`. The prompts list the excluded titles, and code drops ideas whose title repeats one (case- and space-insensitive).

### 4. `PROVIDER_MODE=real` before week 5

Real mode needs `GEMINI_API_KEY` and `TAVILY_API_KEY` and fails at start-up without them. Voiceover and assets use stand-ins that fail with a non-retryable `INVALID_STATE` until the ElevenLabs and Pexels adapters land in week 5. They don't fall back to fakes silently.

## Consequences

- The PRD 11 row for `hooks/select` is updated.
- Prompts are versioned files `prompts/<name>/v1.md`. Their version numbers are part of each step's idempotency inputs, so a new prompt version re-runs the step.
- Verified with live keys: `gemini-4-hydrogen` exists and its `generateContent` returns valid JSON for every schema; Tavily basic search works. Free tier: 20 `generateContent` requests per day for this model (found by hitting the limit), so about 2-4 videos a day.
- Each Inngest retry of research repeats the searches, spending Tavily credits again. Caching search results per run is a week 7 item (OPS-1 to OPS-3).
