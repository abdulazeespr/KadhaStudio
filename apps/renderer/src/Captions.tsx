// Word-by-word captions (CAP-2, CAP-5) and the top on-screen text (CAP-3).
// Text is always a React child, never HTML, so braces, backslashes and emoji are safe (CAP-4).
import type React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_FAMILY, HEIGHT, caption, onScreenText } from "./captionStyle.ts";
import type { Cue } from "./schema.ts";

const outlined = (color: string): React.CSSProperties => ({
  color,
  WebkitTextStroke: `${caption.outlineWidth}px ${caption.outline}`,
  paintOrder: "stroke fill",
});

const Word: React.FC<{
  text: string;
  startFrame: number;
  endFrame: number;
  color: string;
  accent: string;
}> = ({ text, startFrame, endFrame, color, accent }) => {
  const frame = useCurrentFrame();
  const spoken = frame >= startFrame && frame < endFrame;
  const scale = spoken
    ? interpolate(frame, [startFrame, startFrame + caption.highlightFrames], [1, caption.highlightScale], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 1;
  return (
    <span
      style={{
        ...outlined(spoken ? accent : color),
        display: "inline-block",
        transform: `scale(${scale})`,
        margin: `0 ${caption.wordGap / 2}px`,
      }}
    >
      {text}
    </span>
  );
};

export const Captions: React.FC<{ cues: Cue[]; accent: string }> = ({ cues, accent }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cue = cues.find((c) => frame >= c.start_s * fps && frame < c.end_s * fps);
  if (!cue) return null;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: HEIGHT * caption.centerY,
          left: 0,
          right: 0,
          transform: "translateY(-50%)",
          display: "flex",
          justifyContent: "center",
        }}
      >
        <div
          style={{
            maxWidth: caption.maxWidth,
            textAlign: "center",
            fontFamily: FONT_FAMILY,
            fontWeight: 700,
            fontSize: caption.fontSize,
            lineHeight: caption.lineHeight,
          }}
        >
          {cue.words.map((word, index) => (
            <Word
              key={`${index}-${word.start_s}`}
              text={word.text}
              startFrame={Math.round(word.start_s * fps)}
              endFrame={Math.round(word.end_s * fps)}
              color={cue.color}
              accent={accent}
            />
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const OnScreenText: React.FC<{ text: string }> = ({ text }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const end = onScreenText.visibleSeconds * fps;
  if (frame >= end) return null;
  const opacity = interpolate(
    frame,
    [0, onScreenText.fadeFrames, end - onScreenText.fadeFrames, end],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );
  return (
    <AbsoluteFill style={{ alignItems: "center" }}>
      <div
        style={{
          position: "absolute",
          top: HEIGHT * onScreenText.top,
          maxWidth: onScreenText.maxWidth,
          padding: `${onScreenText.paddingY}px ${onScreenText.paddingX}px`,
          borderRadius: onScreenText.radius,
          background: onScreenText.band,
          color: onScreenText.fill,
          fontFamily: FONT_FAMILY,
          fontWeight: 700,
          fontSize: onScreenText.fontSize,
          textAlign: "center",
          lineHeight: 1.15,
          opacity,
          transform: `translateY(${(1 - opacity) * -20}px)`,
        }}
      >
        {text}
      </div>
    </AbsoluteFill>
  );
};
