// One scene of a Kadha Studio video (PRD 14). Rendered once per scene into a silent segment.
import type React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { Background } from "./Background.tsx";
import { Captions, OnScreenText } from "./Captions.tsx";
import { motion } from "./captionStyle.ts";
import { ensureFonts } from "./fonts.ts";
import type { SceneProps } from "./schema.ts";

const FadeIn: React.FC = () => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, motion.sceneFadeFrames], [1, 0], {
    extrapolateRight: "clamp",
  });
  if (opacity <= 0) return null;
  return <AbsoluteFill style={{ backgroundColor: "#000000", opacity }} />;
};

export const KadhaScene: React.FC<SceneProps> = (props) => {
  ensureFonts();
  const { asset, cues, on_screen_text: text, fade_in: fadeIn, theme } = props;
  return (
    <AbsoluteFill style={{ backgroundColor: theme.background_bottom }}>
      <Background asset={asset} theme={theme} onScreenText={text} />
      {/* Without an asset the on-screen text is already large in the middle (AST-5). */}
      {text && asset !== null ? <OnScreenText text={text} /> : null}
      <Captions cues={cues} accent={theme.accent} />
      {fadeIn ? <FadeIn /> : null}
    </AbsoluteFill>
  );
};
