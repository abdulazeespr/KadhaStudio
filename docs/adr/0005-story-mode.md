# ADR 0005: Story mode (series, characters, AI images, multi-voice)

**Status:** Accepted | **Date:** 2026-12-09 | **PRD:** v2.0, sections 1, 2, 3, 4, 6, 8, 9, 10.5, 10.6, 10.9-10.12, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 22, 23

## Context

PRD 1.1 makes one standalone video per project, from a topic. The owner also wants to tell stories as short series: give some context, let an agent research it, define characters, and produce connected episodes of 30-90 seconds, where each episode follows from the last. Weeks 1-4 are built; weeks 5-8 (voiceover, footage, Remotion render, hardening) are not.

## Decisions

### 1. Two project types; an episode is a Project

A **Single** is today's flow, unchanged. A **Story** is a new entity holding the context, a versioned brief, characters, an episode plan and the story memory. Each episode is a Project with `story_id` and `episode_number`, so the existing script, storyboard, voiceover, render, retry and export pipeline is reused. Episodes skip topic research (the Story owns research) and use an `images` step in place of `assets`.

### 2. Research from owner context

The owner writes plain-text context (20-4,000 chars). The research agent from RES reads it, searches with the same bounds (at most 6 searches), and writes a StoryBrief. Facts carry source URLs from the run's results or are marked `from_context`. Facts and creative notes stay separate, so history-based stories do not blur fact and invention.

### 3. AI scene images with character references

Stock footage cannot show the same character twice, and AI video is too costly for free tiers. Each character gets a reference portrait that the owner approves. Every scene image is generated with the references of the characters on screen (at most 3) and the Story's visual_style. A new `ImageProvider` port has a Gemini adapter (the `google-genai` SDK we already use, so no new dependency) and a fake that returns fixture PNGs. Remotion animates the stills with the existing Ken Burns path. If an image cannot be made, the AST-5 solid background is used, so an episode never fails for lack of a picture.

### 4. Multi-voice by line

Scene `narration` becomes `lines`, a list of `{speaker, text}`. The speaker is `narrator` or a character. Each line is synthesized with its speaker's voice through the unchanged `TtsProvider`, cached per line, and joined with a 0.15 s gap. Word timings carry the speaker, so captions color dialogue by character (CAP-5). A Single scene is one narrator line. This change lands in week 5, before voiceover exists, so the data model changes only once. ElevenLabs' Text to Dialogue endpoint (one call per scene) is deferred until its timings are verified.

### 5. Continuity: plan up front, script one at a time, memory on finalize

The AI plans every episode at once (beat and cliffhanger), so the arc holds together. Scripts are written one episode at a time, so the owner can fix episode 1 before episode 2 exists. Finalizing a rendered episode writes a StoryMemory (summary, character changes, open threads) that later episodes read. Episode N+1 can start only after episode N is finalized. A finalized episode can be reopened only while the next one has not started.

### 6. Limits for this phase

English only; plain-text context; 1-3 episodes; 1-5 characters, each with a distinct voice; at most 3 characters on screen per scene. No real person's likeness in image prompts.

### 7. Build order

The Single PoC finishes first (weeks 5-8, v0.2), with week 5 building per-line voiceover and week 6 speaker caption colors. Story mode follows in weeks 9-12 (v0.3). YouTube publishing and the other former v0.3 items move to v0.4.

## Consequences

- New tables: Story, StoryBrief, Character, EpisodePlan, StoryMemory. Changed: Project (`story_id`, `episode_number`, `FINALIZED` status), Scene (`lines`, `character_ids`, `image_prompt`), Asset (`generated` provider, `prompt`), Voiceover (one row per line).
- New requirement groups `STY`, `CHR`, `EPI`, `IMG`, plus `VOX-7`, `VOX-8`, `CAP-5` and `UI-6`; new end-to-end test `E2E-4`.
- New settings: `GEMINI_IMAGE_MODEL`, `DAILY_IMAGE_LIMIT`, `MAX_STORY_EPISODES`; at least 6 configured voices.
- Free tiers may not be enough: the Gemini text free tier allows 20 requests a day (about one 3-episode Story), and the image model may have no free tier. Both are build-time checks before weeks 9 and 10.
- Rejected:
  - stock footage for stories (no character consistency)
  - AI video generation (cost)
  - one dialogue TTS call per scene (timings unverified)
  - writing every episode script at once (episode 1 cannot be fixed before episode 2 is written)
  - a separate pipeline for episodes (duplicates the v1.1 pipeline)
