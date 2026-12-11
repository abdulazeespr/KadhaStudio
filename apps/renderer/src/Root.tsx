import type React from "react";
import { Composition } from "remotion";
import { KadhaScene } from "./KadhaScene.tsx";
import { FPS, HEIGHT, WIDTH } from "./captionStyle.ts";
import { type SceneProps, scenePropsSchema } from "./schema.ts";

// Shown in Remotion Studio only; renders always pass --props.
const defaultProps: SceneProps = {
  asset: null,
  duration_s: 3,
  cues: [
    {
      start_s: 0,
      end_s: 1.5,
      speaker: "narrator",
      color: "#FFFFFF",
      words: [
        { text: "Kadha", start_s: 0, end_s: 0.6 },
        { text: "Studio", start_s: 0.6, end_s: 1.5 },
      ],
    },
  ],
  on_screen_text: "Preview",
  fade_in: false,
  theme: { accent: "#FACC15", background_top: "#1F2937", background_bottom: "#111827" },
};

export const RemotionRoot: React.FC = () => (
  <Composition
    id="KadhaScene"
    component={KadhaScene}
    fps={FPS}
    width={WIDTH}
    height={HEIGHT}
    durationInFrames={Math.ceil(defaultProps.duration_s * FPS)}
    defaultProps={defaultProps}
    calculateMetadata={({ props }) => {
      // Reject props that do not match the contract before rendering a frame.
      const parsed = scenePropsSchema.parse(props);
      return { props: parsed, durationInFrames: Math.ceil(parsed.duration_s * FPS) };
    }}
  />
);
