// W6-AC3: the props Python writes (backend/tests/fixtures/scene_props) match the Zod schema.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { scenePropsSchema } from "../src/schema.ts";

const FIXTURES = join(import.meta.dirname, "..", "..", "..", "backend", "tests", "fixtures", "scene_props");
const names = readdirSync(FIXTURES).filter((name) => name.endsWith(".json"));

const load = (name: string): unknown => JSON.parse(readFileSync(join(FIXTURES, name), "utf-8"));

test("the Python fixtures exist", () => {
  assert.deepEqual(names.sort(), ["image.json", "no_asset.json", "video.json"]);
});

for (const name of names) {
  test(`${name} matches the schema`, () => {
    const result = scenePropsSchema.safeParse(load(name));
    assert.ok(result.success, result.success ? "" : JSON.stringify(result.error.issues));
  });
}

test("a broken fixture is rejected", () => {
  const broken = load("video.json") as Record<string, unknown>;
  for (const change of [
    { duration_s: 0 },
    { asset: { file: "x.mp4", kind: "gif", width: 1, height: 1, duration_s: null } },
    { cues: [{ start_s: 0, end_s: 1, speaker: "narrator", color: "white", words: [] }] },
    { on_screen_text: "" },
  ]) {
    assert.equal(scenePropsSchema.safeParse({ ...broken, ...change }).success, false);
  }
  const { theme: _theme, ...withoutTheme } = broken;
  assert.equal(scenePropsSchema.safeParse(withoutTheme).success, false);
});
