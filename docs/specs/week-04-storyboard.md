# Spec W4: Storyboard editor and wizard (v0.1)

**PRD:** `docs/PRD.md` section 18, week 4 | **Requirements:** `SCR-5` to `SCR-8`, `UI-1` to `UI-3`
**Status:** Done | **Date:** 2026-12-09 | **ADR:** 0003

## 1. Goal

Let the user shape the script before producing it, and walk through the whole pipeline in one wizard page:

- edit, lock, reorder, delete and regenerate scenes, with every change saved as a new script version;
- export the plan as Markdown;
- a single-page wizard that restores its step from the API, polls status, and offers Retry after a failure.

## 2. Deliverables

| # | Deliverable | Location |
|---|---|---|
| D1 | Scene edit, delete, reorder and regenerate endpoints | `api/storyboard.py` |
| D2 | Retry endpoint, export before render, `script?version=N` | `api/projects.py` |
| D3 | Editing guard while a step runs | `db/projects.py` (`ensure_editable`) |
| D4 | An edit clears a later step's failure | `core/state_machine.py` (`script_edited`) |
| D5 | Scene prompt v1 and per-scene check | `prompts/scene/v1.md`, `prompts/rules.py` (`check_scene`) |
| D6 | Wizard page, per-step panels, polling, Retry | `apps/web/src/app/projects/[id]/` |
| D7 | Tests | `tests/integration/test_storyboard.py`, unit tests for the state machine and prompts |

## 3. Behaviour

1. **Versions (SCR-5):** each change copies the latest script into a new version; older versions stay byte-identical. Scene ids are per version (ADR 0003 §1).
2. **Edit:** `PATCH /scenes/{id}` with any of `narration`, `visual_description`, `on_screen_text` (`""` clears it) and `locked`. Narration and visual may not be blank. A narration change recomputes `est_duration_s` from the word count.
3. **Regenerate (SCR-6):** synchronous, 200 (ADR 0003 §2). A locked scene returns 409; the other scenes are copied unchanged.
4. **Reorder and delete (SCR-7):** reorder needs an exact permutation of the current ids (422 otherwise). Deleting below 3 scenes returns 422.
5. **Export (SCR-8):** title, hook, scenes and CTA as Markdown; a video URL only after the render.
6. **Guards:** any edit while a step runs returns 409 (ADR 0003 §3).
7. **Wizard (UI-1):** steps Topic, Hooks, Storyboard, Voice & Footage, Render and Export. The page opens on the step that matches the status, follows the pipeline when the status changes, and keeps the user's choice otherwise.
8. **Status (UI-2):** polls every 2 s while a step runs; step chips and the render progress bar update. A failure shows the error and a Retry button.
9. **Storyboard (UI-3):** per scene: Edit (one editor open at a time), Lock or Unlock, up and down, Regenerate with an optional instruction, and Delete (disabled at 3 scenes).

## 4. Acceptance criteria

| ID | Criterion | Result |
|---|---|---|
| W4-AC1 | Two edits make versions 2 and 3; version 1 is unchanged | ✅ integration test |
| W4-AC2 | Regenerating leaves locked scenes byte-identical; a locked scene returns 409 | ✅ integration tests |
| W4-AC3 | Deleting down to 3 works; the next delete returns 422 | ✅ integration test |
| W4-AC4 | A reorder that drops or repeats an id returns 422 | ✅ integration test |
| W4-AC5 | Export returns the Markdown plan before a render | ✅ integration test |
| W4-AC6 | Editing while a step runs returns 409; an edit after `VOICED` returns to `SCRIPTED` | ✅ integration tests |
| W4-AC7 | Retry re-runs the failed step and the project recovers | ✅ integration test and browser |
| W4-AC8 | Wizard walk-through in fake mode: script, edit, lock, reorder, regenerate, voiceover, footage, render with progress, export | ✅ manual run in Chrome |
| W4-AC9 | AGENTS.md checks green; web typecheck and build | ✅ |
