# ADR 0004: Render with Remotion

**Status:** Accepted | **Date:** 2026-12-09 | **PRD:** v1.1, sections 6, 10.6, 10.7, 14, 15, 18, 20, 22

## Context

PRD 1.0 chose FFmpeg only for rendering, with ASS subtitles, and kept Remotion out of the PoC because of its license. Before Week 5 the owner reviewed this and chose Remotion. Short-form videos need motion graphics and animated word-by-word captions to hold viewers. Building those with FFmpeg filters and ASS is slow to write and hard to change. Remotion describes each frame with React components, so scenes, captions and transitions are ordinary TypeScript components.

Remotion is not MIT. It is free for individuals, non-profits and companies with up to 3 employees; larger companies need a paid company license (`VERIFY` the current terms). Kadha Studio's code stays MIT.

## Decisions

### 1. Remotion renders scene segments; FFmpeg does the rest

A new `apps/renderer` project holds one composition, `KadhaScene`. The worker renders it once per scene into a silent H.264 segment, so the RND-3 per-scene cache still works. FFmpeg then concatenates the segments, builds the audio track, muxes, and does the final encode to PRD 14. Transitions stay inside a scene (a fade-in at its start), so segments stay independent.

### 2. Python talks to Remotion only through the CLI

`RemotionRenderer` (an adapter behind the existing `Renderer` port) writes a props JSON file and runs `npx remotion render` from a bundle built into the worker image. No Node code runs inside Python, and `core/` is unchanged. A pure function builds the props and another builds the argument list; both have golden-file tests. A Zod schema in the renderer validates the same fixture props, so the two sides cannot drift.

### 3. Captions move from ASS to React

`build_caption_cues` (pure Python) groups word timings into cues of at most 3 words and 24 characters. Remotion draws them and highlights the spoken word. CAP-1 to CAP-4 are rewritten for this; the ASS escaping rule is no longer needed. Fonts are bundled OFL fonts in `apps/renderer/public/fonts`, loaded before the first frame.

### 4. FFmpeg-only renderer stays as a fallback

`RENDERER=remotion` is the default. `RENDERER=ffmpeg` keeps the Week 2 `FfmpegRenderer`, with static ASS captions and no motion, for self-hosters who cannot use the Remotion license and as an emergency fallback (RND-8).

### 5. Offline, prebuilt, worker-only

Media is served from the job's temp directory through `--public-dir`, with no network fetches (RND-9). The bundle and Chrome Headless Shell are installed at image build. Only the worker image has Node, Chrome and FFmpeg (RND-2).

## Consequences

- Owner approval covers the new dependencies: `remotion`, `@remotion/cli`, `@remotion/renderer`, `@remotion/fonts`, `react`, `react-dom` and `zod` in `apps/renderer`. All `@remotion/*` packages are pinned to one exact version.
- The worker image grows (Node, Chrome) and needs about 4 GB RAM. NFR-2 is benchmarked in Week 6.
- CI adds a renderer job: typecheck, a props contract test, and a 2-second smoke render.
- The README must explain Remotion's license and the `ffmpeg` fallback.
- Week 6 changes from "FFmpeg render" to "Remotion renderer and render on the worker". Weeks 5, 7 and 8 are unchanged.
- Rejected: Remotion for the whole video in one render (loses per-scene caching), and calling Remotion's Node API through a Node sidecar service (another service to run, for no gain over the CLI).
