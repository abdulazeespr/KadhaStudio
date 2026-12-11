// Spec W6 4.7: a 2-second render of `KadhaScene` from the prebuilt bundle, with the same
// flags the worker uses (build_remotion_cmd). Run after `npm run bundle`: `npm run smoke`.
import assert from "node:assert/strict";
import { readFileSync, rmSync, statSync } from "node:fs";
import { join } from "node:path";
import { renderMedia, selectComposition } from "@remotion/renderer";
import { FPS } from "../src/captionStyle.ts";
import { scenePropsSchema } from "../src/schema.ts";
import { serveFolder } from "./support.ts";

const serve = serveFolder();
try {
  const inputProps = scenePropsSchema.parse({
    asset: null,
    duration_s: 2,
    cues: [
      {
        start_s: 0,
        end_s: 2,
        speaker: "narrator",
        color: "#FFFFFF",
        words: [
          { text: "Smoke", start_s: 0, end_s: 1 },
          { text: "test", start_s: 1, end_s: 2 },
        ],
      },
    ],
    on_screen_text: "Kadha Studio",
    fade_in: true,
    theme: { accent: "#FACC15", background_top: "#1F2937", background_bottom: "#111827" },
  });
  const composition = await selectComposition({ serveUrl: serve, id: "KadhaScene", inputProps });
  assert.equal(composition.durationInFrames, 2 * FPS);
  assert.equal(`${composition.width}x${composition.height}`, "1080x1920");
  const output = join(serve, "smoke.mp4");
  const started = Date.now();
  await renderMedia({
    serveUrl: serve,
    composition,
    inputProps,
    outputLocation: output,
    codec: "h264",
    crf: 18,
    pixelFormat: "yuv420p",
    muted: true,
    concurrency: 2,
    logLevel: "error",
  });
  const size = statSync(output).size;
  assert.ok(size > 1000, `segment too small: ${size} bytes`);
  assert.equal(readFileSync(output).toString("ascii", 4, 8), "ftyp", "not an MP4");
  console.log(`ok   2-second segment, ${size} bytes, ${((Date.now() - started) / 1000).toFixed(1)} s`);
} finally {
  rmSync(serve, { recursive: true, force: true });
}
