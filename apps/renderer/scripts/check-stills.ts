// W6-AC5: still frames from the prebuilt bundle, checked by pixel (CAP-2 to CAP-4).
// Run after `npm run bundle`: `npm run stills`.
import assert from "node:assert/strict";
import { readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { renderStill, selectComposition } from "@remotion/renderer";
import { caption, FPS, HEIGHT, onScreenText } from "../src/captionStyle.ts";
import { type SceneProps, scenePropsSchema } from "../src/schema.ts";
import { countRows, decodePng, hex, near, type Raster, type Rgb, serveFolder, solidPng } from "./support.ts";

const THEME = { accent: "#FACC15", background_top: "#1F2937", background_bottom: "#111827" };
const GREY: Rgb = [128, 128, 128];
const IMAGE = "grey.png";

const serve = serveFolder({ [IMAGE]: solidPng(108, 192, GREY) });

async function still(name: string, props: SceneProps, seconds: number): Promise<Raster> {
  const inputProps = scenePropsSchema.parse(props);
  const composition = await selectComposition({ serveUrl: serve, id: "KadhaScene", inputProps });
  const output = join(serve, `${name}.png`);
  await renderStill({
    serveUrl: serve,
    composition,
    inputProps,
    output,
    frame: Math.round(seconds * FPS),
    imageFormat: "png",
  });
  return decodePng(readFileSync(output));
}

const isWhite = (p: Rgb): boolean => p.every((v) => v >= 235);
const isAccent = (p: Rgb): boolean => near(p, hex(THEME.accent), 40);
const isBand = (p: Rgb): boolean => p.every((v) => v <= 80); // grey under the dark band

const captionTop = Math.round(HEIGHT * caption.centerY - caption.fontSize * 1.5);
const captionBottom = Math.round(HEIGHT * caption.centerY + caption.fontSize * 1.5);
const bandTop = Math.round(HEIGHT * onScreenText.top) - 30;
const bandBottom = bandTop + 220;

const checks: Array<[string, () => Promise<void>]> = [
  [
    "caption: the spoken word is highlighted at 1 s (CAP-2)",
    async () => {
      const frame = await still(
        "caption",
        {
          asset: null,
          duration_s: 2,
          cues: [
            {
              start_s: 0,
              end_s: 2,
              speaker: "narrator",
              color: "#FFFFFF",
              words: [
                { text: "Kadha", start_s: 0, end_s: 0.8 },
                { text: "STORY", start_s: 0.8, end_s: 1.6 },
                { text: "now", start_s: 1.6, end_s: 2 },
              ],
            },
          ],
          on_screen_text: null,
          fade_in: false,
          theme: THEME,
        },
        1,
      );
      assert.ok(countRows(frame, captionTop, captionBottom, isAccent) > 500, "no highlighted word");
      assert.ok(countRows(frame, captionTop, captionBottom, isWhite) > 500, "no white caption words");
      assert.equal(countRows(frame, 0, captionTop - 100, isAccent), 0, "accent outside the caption");
    },
  ],
  [
    "on-screen text: shown at 1 s, gone at 3.5 s (CAP-3)",
    async () => {
      const props: SceneProps = {
        asset: { file: IMAGE, kind: "image", width: 108, height: 192, duration_s: null },
        duration_s: 4,
        cues: [],
        on_screen_text: "Top text",
        fade_in: false,
        theme: THEME,
      };
      const shown = await still("text-1s", props, 1);
      assert.ok(countRows(shown, bandTop, bandBottom, isWhite) > 300, "no on-screen text at 1 s");
      assert.ok(countRows(shown, bandTop, bandBottom, isBand) > 2000, "no dark band at 1 s");
      assert.ok(near(shown.pixel(20, HEIGHT - 20), GREY, 6), "image asset not drawn");
      const gone = await still("text-3.5s", props, 3.5);
      assert.equal(countRows(gone, bandTop, bandBottom, isWhite), 0, "on-screen text still at 3.5 s");
      assert.equal(countRows(gone, bandTop, bandBottom, isBand), 0, "dark band still at 3.5 s");
    },
  ],
  [
    "no asset: the theme gradient fills the frame (AST-5)",
    async () => {
      const frame = await still(
        "gradient",
        { asset: null, duration_s: 1, cues: [], on_screen_text: null, fade_in: false, theme: THEME },
        0.5,
      );
      assert.ok(near(frame.pixel(540, 2), hex(THEME.background_top), 6), `top ${frame.pixel(540, 2)}`);
      const bottom = frame.pixel(540, HEIGHT - 3);
      assert.ok(near(bottom, hex(THEME.background_bottom), 6), `bottom ${bottom}`);
    },
  ],
  [
    "braces, backslashes, quotes and emoji render without error (CAP-4)",
    async () => {
      const fixture = join(import.meta.dirname, "..", "..", "..", "backend", "tests", "fixtures", "scene_props");
      const props = JSON.parse(readFileSync(join(fixture, "no_asset.json"), "utf-8")) as SceneProps;
      for (const seconds of [0.5, 1.5, 2.6, 3.5]) {
        const frame = await still(`unsafe-${seconds}`, props, seconds);
        assert.ok(countRows(frame, 0, HEIGHT, isWhite) > 300, `no text at ${seconds} s`);
      }
    },
  ],
];

let failed = 0;
try {
  for (const [name, check] of checks) {
    try {
      await check();
      console.log(`ok   ${name}`);
    } catch (error) {
      failed++;
      console.error(`FAIL ${name}\n     ${error instanceof Error ? error.message : String(error)}`);
    }
  }
} finally {
  rmSync(serve, { recursive: true, force: true });
}
if (failed > 0) process.exit(1);
