// Scene background (PRD 14): cover-fit video, Ken Burns image, or the gradient fallback (AST-5).
import type React from "react";
import {
  AbsoluteFill,
  Img,
  Loop,
  OffthreadVideo,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_FAMILY, fallbackText, motion } from "./captionStyle.ts";
import type { SceneAsset, Theme } from "./schema.ts";

const cover: React.CSSProperties = { width: "100%", height: "100%", objectFit: "cover" };

const VideoBackground: React.FC<{ asset: SceneAsset }> = ({ asset }) => {
  const { fps, durationInFrames } = useVideoConfig();
  const clipFrames = asset.duration_s ? Math.floor(asset.duration_s * fps) : 0;
  const video = <OffthreadVideo src={staticFile(asset.file)} muted style={cover} />;
  if (clipFrames > 0 && clipFrames < durationInFrames) {
    return <Loop durationInFrames={clipFrames}>{video}</Loop>;
  }
  return video;
};

const ImageBackground: React.FC<{ asset: SceneAsset }> = ({ asset }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const progress = interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [0, 1], {
    extrapolateRight: "clamp",
  });
  const scale = motion.imageZoomFrom + (motion.imageZoomTo - motion.imageZoomFrom) * progress;
  const pan = -motion.imagePanPx * progress;
  return (
    <Img
      src={staticFile(asset.file)}
      style={{ ...cover, transform: `scale(${scale}) translateX(${pan}px)` }}
    />
  );
};

export const GradientBackground: React.FC<{ theme: Theme; text: string | null }> = ({
  theme,
  text,
}) => (
  <AbsoluteFill
    style={{
      background: `linear-gradient(180deg, ${theme.background_top}, ${theme.background_bottom})`,
      justifyContent: "center",
      alignItems: "center",
    }}
  >
    {text ? (
      <div
        style={{
          fontFamily: FONT_FAMILY,
          fontWeight: 700,
          fontSize: fallbackText.fontSize,
          color: fallbackText.fill,
          maxWidth: fallbackText.maxWidth,
          textAlign: "center",
          lineHeight: 1.15,
          // Leave the lower part of the frame to the captions.
          marginBottom: 360,
        }}
      >
        {text}
      </div>
    ) : null}
  </AbsoluteFill>
);

export const Background: React.FC<{
  asset: SceneAsset | null;
  theme: Theme;
  onScreenText: string | null;
}> = ({ asset, theme, onScreenText }) => {
  if (asset === null) return <GradientBackground theme={theme} text={onScreenText} />;
  return (
    <AbsoluteFill style={{ backgroundColor: theme.background_bottom }}>
      {asset.kind === "video" ? (
        <VideoBackground asset={asset} />
      ) : (
        <ImageBackground asset={asset} />
      )}
    </AbsoluteFill>
  );
};
