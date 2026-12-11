// Every caption and on-screen text style constant (CAP-2, CAP-3). Frame: 1080x1920 at 30 fps.

export const FPS = 30;
export const WIDTH = 1080;
export const HEIGHT = 1920;

export const FONT_FAMILY = "Noto Sans";
export const FONT_FILE = "fonts/NotoSans-Bold.ttf";
export const FONT_WEIGHT = "700";

export const caption = {
  centerY: 0.7, // caption block centred at 70% of the frame height
  fontSize: 84,
  lineHeight: 1.15,
  maxWidth: 940,
  fill: "#FFFFFF",
  outline: "#000000",
  outlineWidth: 10, // drawn as a stroke behind the fill
  highlightScale: 1.15,
  highlightFrames: 4,
  wordGap: 18,
};

export const onScreenText = {
  top: 0.12, // top of the band at 12% of the frame height
  fontSize: 60,
  maxWidth: 960,
  fill: "#FFFFFF",
  band: "rgba(0, 0, 0, 0.55)",
  paddingX: 36,
  paddingY: 20,
  radius: 24,
  visibleSeconds: 3,
  fadeFrames: 8,
};

export const fallbackText = {
  fontSize: 96,
  maxWidth: 920,
  fill: "#FFFFFF",
};

export const motion = {
  sceneFadeFrames: 6,
  imageZoomFrom: 1.0,
  imageZoomTo: 1.12,
  imagePanPx: 40,
};
