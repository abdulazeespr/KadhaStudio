# Spec W6: Remotion renderer and animated captions

**PRD:** `docs/PRD.md` section 18, week 6 | **Requirements:** `CAP-1` to `CAP-5`, `VOX-6`, `RND-3` to `RND-9`
**Status:** Draft | **Date:** 2026-12-10 | **ADR:** 0004 (Remotion), 0007 (this week's decisions, written during the week)

## 1. Goal

Replace the plain FFmpeg segments with Remotion, so a finished video has motion and word-by-word captions:

- A new `apps/renderer` project with one composition, `KadhaScene`, renders each scene into a silent segment: cover-fit footage, a Ken Burns move on images, a gradient fallback, captions with the spoken word highlighted, and the on-screen text for the first 3 seconds.
- Python builds the caption cues and the scene props (pure functions), runs the Remotion CLI from a bundle prebuilt in the worker image, and FFmpeg joins the segments, builds the audio and does the final encode (PRD 14).
- Unchanged scenes reuse their cached segment (RND-3). The render makes a thumbnail (RND-7).
- `RENDERER=ffmpeg` keeps the Week 2 renderer as a license-free fallback, now with static captions (RND-8).
- Word timings are checked before they are used (VOX-6).

## 2. Pre-build checks (PRD 18)

| Check | Result |
|---|---|
| Remotion license | The owner works alone. The Free License covers individuals, including commercial use and automated server renders. A Company License is needed at 4 or more people. The only excluded case is rendering Remotion projects that users submit, which Kadha Studio does not do. Checked 2026-12-10 against `LICENSE.md` and the license FAQ. Remotion 5.0 will change the license; stay on 4.x until it is reviewed. |
| Version | `remotion`, `@remotion/cli`, `@remotion/renderer`, `@remotion/fonts` pinned to exactly `4.0.549` (npm latest on 2026-12-10). `react` and `react-dom` `19.3.1` and `zod` `4.6.7`, the versions Remotion 4.0.549 itself is built with. |
| Chrome in the worker image | The worker image is `python:3.12-slim` (Debian bookworm, glibc), which Remotion supports. Chrome Headless Shell is installed at image build with `remotion browser ensure`; its shared libraries come from apt. Confirmed by the image build and W6-AC12. |
| NFR-2 benchmark | Measured in W6-AC14 and recorded in section 7 of this spec. |

## 3. Deliverables

| # | Deliverable | Location |
|---|---|---|
| D1 | Timing validation (VOX-6): `checked_timings(words, text, duration_s)` returns valid timings or even ones, with `estimated` | `core/voice.py` (pure) |
| D2 | Caption cues (CAP-1, CAP-5): `build_caption_cues(words, speaker_colors)` | `core/captions.py` (pure) |
| D3 | Scene props (PRD 14): `build_scene_props(scene, index, asset_file)` and the props models | `core/scene_props.py` (pure) |
| D4 | Render plan carries each scene's word timings, line texts, asset size and duration | `core/render_plan.py`, `worker/render.py` |
| D5 | Remotion project: `KadhaScene`, Zod props schema, caption and background components, `captionStyle.ts`, bundled Noto Sans Bold | `apps/renderer/` |
| D6 | `RemotionRenderer`: per-scene segment via the CLI, segment cache, then FFmpeg concat, audio and final encode | `adapters/remotion/` |
| D7 | Pure builders `build_remotion_cmd`, `build_thumbnail_cmd`; `segment_cache_key` | `adapters/remotion/commands.py`, `adapters/ffmpeg/commands.py` |
| D8 | FFmpeg fallback gains static ASS captions (`build_ass`, the `ass` filter with `fontsdir`) and the thumbnail | `adapters/ffmpeg/` |
| D9 | Renderer choice from `RENDERER`; settings `RENDERER`, `REMOTION_CONCURRENCY`, `REMOTION_BUNDLE_DIR` | `config/settings.py`, `worker/render.py` |
| D10 | Worker image: Node, the renderer project, its prebuilt bundle and Chrome Headless Shell; the API image unchanged | `backend/Dockerfile`, `docker-compose.yml` |
| D11 | CI renderer job: typecheck, props contract test, still-frame checks, 2-second smoke render; RND-2 check extended to Node and Chrome | `.github/workflows/ci.yml` |
| D12 | Tests (section 6) | `backend/tests/`, `apps/renderer/` |

New dependencies are the ones ADR 0004 approved, all in `apps/renderer`. None in `backend/`.

## 4. Behaviour

### 4.1 Word timings (VOX-6)

1. Timings are valid when there is at least one word, every word has `0 ≤ start_s ≤ end_s`, starts never go backwards, and the last `end_s` is at most `duration_s + 0.05`.
2. If they are not valid, the words of the line text are spread evenly over the line duration (`even_timings`) and `estimated` is true.
3. The voiceover step checks timings before it stores them and sets `timings_estimated`. The render checks them again when it reads them, because rows from older runs were stored without the check.

### 4.2 Caption cues (CAP-1, CAP-5)

1. Input: the scene's words in scene time, each with its speaker (`assemble_scene`), and a map from speaker to color. `narrator` is always white (`#FFFFFF`). In week 6 the only speaker is `narrator`; Story mode fills the map from `caption_color` in week 10.
2. Words go into cues in order. A new cue starts when adding the next word would make more than 3 words or more than 24 characters (words joined by single spaces), or when the speaker changes. A single word longer than 24 characters is a cue of its own.
3. A cue runs from its first word's start to its last word's end. If the next cue starts less than 0.5 s later, the cue is extended to that start, so captions do not flicker in short pauses.
4. Each cue: `{start_s, end_s, speaker, color, words: [{text, start_s, end_s}]}`, all relative to the scene start, rounded to 3 decimals.

### 4.3 Scene props (PRD 14)

`{asset: {file, kind, width, height, duration_s} | null, duration_s, cues, on_screen_text, fade_in, theme}`. `file` is a name inside the Remotion public folder (4.5.3). `fade_in` is false for the first scene. `theme` holds the accent color (`#FACC15`) and the two fallback gradient colors (`#1F2937`, `#111827`). Python writes the props with Pydantic models; the Zod schema in `apps/renderer` is the same shape, and a contract test validates the Python fixture JSON against it.

### 4.4 `KadhaScene` (CAP-2, CAP-3, CAP-4)

1. 1080x1920, 30 fps. `calculateMetadata` sets `durationInFrames = ceil(duration_s × 30)`.
2. **Video:** `OffthreadVideo`, `objectFit: cover`, centered, muted, looped when shorter than the scene. **Image:** cover-fit with a slow zoom from 1.0 to 1.12 and a small pan over the scene. **No asset:** a vertical gradient from the theme colors with the on-screen text large in the middle (AST-5); it is then not repeated at the top.
3. **Captions (CAP-2):** Noto Sans Bold, white fill, black outline, centered, placed at 70% of the frame height, about 84 px. The spoken word uses the accent color and scales in from 1.0 to 1.15 over 4 frames. A cue's text uses its `color` instead of white (CAP-5). All style constants live in `captionStyle.ts`.
4. **On-screen text (CAP-3):** top-aligned at 12% of the height, smaller (about 60 px), on a translucent dark band, from 0 s to 3 s of the scene, fading in over the first 8 frames and out over the last 8 frames before 3 s.
5. **Fade-in:** when `fade_in` is true, the scene fades from black over its first 6 frames.
6. **Text safety (CAP-4):** text is passed as React children, never as HTML, so braces, backslashes, quotes and emoji are safe. Fonts load from `public/fonts` with `@remotion/fonts` and the render waits for them (`delayRender`) before the first frame. No system or web fonts.

### 4.5 `RemotionRenderer` (RND-3 to RND-9)

1. Rejects a plan longer than `MAX_VIDEO_SECONDS` before doing anything (RND-6).
2. Per scene, in order: download the scene's audio parts and asset into the job's temp directory; build the props; compute `segment_cache_key = sha256(props + asset storage key + bundle hash)`; if `projects/{project_id}/segments/{key}.mp4` exists in storage, download it, otherwise render it and upload it; report progress `{done, total}` (RND-4). The bundle hash is the SHA-256 of the bundle's `index.html` and JS files, computed once per process.
3. **Offline media (RND-9, ADR 0007):** `remotion render` with a prebuilt bundle serves the bundle folder as it is and does not apply `--public-dir`. Each job therefore makes a work folder that links every file of the bundle except `public`, plus a `public` folder that links the bundled fonts and holds the job's media. Remotion serves that folder locally; nothing is fetched from the network.
4. Command (pure builder): `remotion render <work-folder> KadhaScene <segment.mp4> --props=<props.json> --codec=h264 --crf=18 --pixel-format=yuv420p --muted --concurrency=<REMOTION_CONCURRENCY> --log=error`.
5. Then, as in Week 2: concat the segments (`-c copy`), build the audio, final encode to PRD 14, upload.
6. **Thumbnail (RND-7):** one JPEG of the first frame of the final MP4 (`-frames:v 1 -q:v 3`), uploaded to `projects/{project_id}/renders/v{version}.jpg`; `RenderJob.thumbnail_key` is set.
7. **Errors (RND-5, RND-6):** each Remotion and FFmpeg process has a 10-minute timeout and is killed when it passes it. A failure raises `RENDER_FAILED` with the last 4 KB of its stderr, which the render step stores.

### 4.6 FFmpeg fallback (RND-8)

`RENDERER=ffmpeg` keeps the Week 2 segments and adds static captions: `build_ass` turns all scenes' cues into one ASS file (scene offsets added; braces and backslashes escaped; the cue color as the primary color), and the final pass burns it with `ass=<file>:fontsdir=<backend/assets/fonts>`. It makes the same thumbnail. No motion and no word highlight. Both renderers pass the same contract test (RND-1).

### 4.7 Images and CI

1. The worker image adds a Node stage that runs `npm ci`, `npm run bundle` (to `/app/renderer-bundle`) and `remotion browser ensure`, and copies Node, the renderer project and the bundle into the worker. Compose gives the worker build an extra context for `apps/renderer`. The API image gets none of it (RND-2).
2. CI: a new `renderer` job runs `npm ci`, typecheck, the contract test, the still-frame checks and a 2-second smoke render. The `images` job checks that `node` is in the worker image and absent from the API image.

## 5. Out of scope for week 6

- Retry policy changes, the progress UI and error states: week 7.
- Story speakers and their `caption_color` (the map takes them, but only `narrator` exists): week 10.
- Background music, transitions between scenes, Malayalam fonts.
- Audio preview and signed URL host fix (before UI-4, week 8).

## 6. Acceptance criteria

| ID | Criterion | Test |
|---|---|---|
| W6-AC1 | Invalid timings (empty, backwards, negative, past the duration) become even timings with `estimated=true`; valid ones pass unchanged; the voiceover step stores the flag (VOX-6) | unit (pure), integration |
| W6-AC2 | Cues have at most 3 words and 24 characters, never mix speakers, extend over short pauses, and carry the speaker color (CAP-1, CAP-5) | unit, golden cue JSON incl. a two-speaker scene |
| W6-AC3 | Scene props for video, image and no-asset scenes match golden JSON; the Zod schema accepts all three fixtures and rejects a broken one | unit (Python), contract test (renderer) |
| W6-AC4 | `build_remotion_cmd`, `build_thumbnail_cmd` and `build_ass` match golden files; ASS escapes braces and backslashes | unit, golden files |
| W6-AC5 | Still frames: a caption with the highlighted word at 1 s; on-screen text at 1 s but not at 3.5 s; the no-asset gradient; a cue with braces, backslashes and emoji renders without error (CAP-2 to CAP-4) | renderer CI job (`remotion still`, pixel checks) |
| W6-AC6 | Re-rendering after one scene edit renders one segment and reuses the rest (RND-3) | integration, fake segment runner counting calls |
| W6-AC7 | Progress goes 1/n to n/n (RND-4) | integration |
| W6-AC8 | A failing render stores `RENDER_FAILED` and the stderr tail (RND-5); a plan over 90 s is rejected; a hung process is killed at the timeout (RND-6) | unit, integration |
| W6-AC9 | `thumbnail_key` is set and the JPEG exists (RND-7) | integration, E2E-1 |
| W6-AC10 | `RENDERER` picks the renderer; both produce output that meets PRD 14 (RND-8, RND-1) | contract test in the worker image |
| W6-AC11 | The render passes with the worker's network cut off apart from storage (RND-9) | a fixture segment renders in the worker image run with `--network none` |
| W6-AC12 | E2E-1 passes in the worker image with `RENDERER=remotion`: ffprobe shows 1080x1920, H.264, AAC, 30 fps, duration within 1 s of the plan | E2E-1 in the worker image |
| W6-AC13 | The API image has no FFmpeg, Node, Remotion or Chrome (RND-2) | CI `images` job |
| W6-AC14 | NFR-2: a 60-second fake-mode video renders in under 5 minutes with 2 vCPUs and 4 GB (`docker run --cpus 2 --memory 4g`); result recorded in section 7 | manual benchmark |
| W6-AC15 | Manual run through Compose in fake mode: topic to `RENDERED`, the MP4 shows motion and word-by-word captions, editing one scene and re-rendering is faster | manual |
| W6-AC16 | AGENTS.md checks green; web typecheck and build; renderer typecheck | CI |

## 7. Results

To be filled in during the week (NFR-2 benchmark, image size, anything that changed the plan).
