// Bundled OFL fonts only, loaded before the first frame (CAP-4). No system or web fonts.
import { loadFont } from "@remotion/fonts";
import { cancelRender, continueRender, delayRender, staticFile } from "remotion";
import { FONT_FAMILY, FONT_FILE, FONT_WEIGHT } from "./captionStyle.ts";

let loaded: Promise<void> | null = null;

export function ensureFonts(): void {
  if (loaded) return;
  const handle = delayRender("Loading bundled fonts");
  loaded = loadFont({
    family: FONT_FAMILY,
    url: staticFile(FONT_FILE),
    weight: FONT_WEIGHT,
  })
    .then(() => continueRender(handle))
    .catch((error: unknown) => {
      // Fail the render at once rather than fall back to a system font or wait for the
      // delayRender timeout (a rethrow here would only be an unhandled rejection).
      cancelRender(error instanceof Error ? error : new Error(String(error)));
    });
}
