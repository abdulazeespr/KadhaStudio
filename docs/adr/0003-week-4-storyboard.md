# ADR 0003: Week 4 storyboard decisions

**Status:** Accepted | **Date:** 2026-12-09 | **Spec:** `docs/specs/week-04-storyboard.md`

## Context

Week 4 adds the storyboard editor (SCR-5 to SCR-8) and the wizard UI (UI-1 to UI-3). This completes release v0.1. Several API details in PRD 14 were open or did not fit the rest of the design. PRD 17 asks for an ADR for any decision that changes the PRD.

## Decisions

### 1. Every scene change writes a new script version

Edit, lock, unlock, reorder, delete and regenerate all copy the latest version into a new `Script` row, with new `Scene` rows (SCR-5). Earlier versions never change. Scene ids therefore change with every version. A client must use the ids from the latest script, and an id from an older version returns 404. `GET /projects/{id}/script?version=N` reads an older version.

### 2. Regenerating a scene is synchronous

`POST /projects/{id}/scenes/{scene_id}/regenerate` makes one LLM call and returns **200** with the new script, instead of the PRD's 202. One scene takes seconds, and the editor needs the result straight away. A full step run through Inngest would add polling for no gain. The body has an optional `instruction` of at most 300 characters (for example "shorter"). The check is the per-scene SCR-3 range (`check_scene`), with the usual single retry (PRD 13.2).

- A locked scene returns 409; it must be unlocked first (SCR-6).
- Scene 0 keeps the selected hook as its opening (SCR-3).
- If the script gained a new version during the LLM call, the result is dropped with 409 instead of overwriting that newer edit.

### 3. Editing is blocked while a step runs

While any step is `running`, every script edit returns 409 `INVALID_STATE` with `details.running_step`. A step reads the script when it starts, so an edit made mid-step would be silently missing from its output.

### 4. An edit clears a later step's failure

If voiceover, assets or render failed, editing the script moves the project back to `SCRIPTED`. Those steps must run again on the new script anyway. A research or script failure stays `FAILED`; Retry or a new script run clears it.

### 5. Retry endpoint (UI-2)

New `POST /projects/{id}/retry` returns 202. It needs a `FAILED` project and runs the failed step again with its last inputs. Otherwise it returns 409. The PRD listed Retry in UI-2 but gave it no route.

### 6. Export works before a render

`GET /projects/{id}/export` returns the Markdown plan as soon as a script exists (SCR-8). `video_url`, `video_expires_s` and `duration_s` are `null` until the project is `RENDERED`.

## Consequences

- PRD 14 table: regenerate returns 200 with an optional `instruction`, plus new rows for `retry` and `script?version=N`, and the export fields are noted as nullable.
- Many edits make many versions. That is acceptable for a single-user PoC; pruning is out of scope.
- The web client reloads the script after every change and never keeps scene ids across versions.
