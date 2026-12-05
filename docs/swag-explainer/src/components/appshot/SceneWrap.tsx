import React from "react";
import { AbsoluteFill, useCurrentFrame, interpolate } from "remotion";

const DEFAULT_FADE_FRAMES = 12;

export interface SceneWrapProps {
  children: React.ReactNode;
  durationInFrames: number;
  fadeIn?: boolean;
  fadeOut?: boolean;
  fadeFrames?: number;
}

export const SceneWrap: React.FC<SceneWrapProps> = ({
  children,
  durationInFrames,
  fadeIn = true,
  fadeOut = true,
  fadeFrames = DEFAULT_FADE_FRAMES,
}) => {
  const frame = useCurrentFrame();

  const enterOpacity = fadeIn
    ? interpolate(frame, [0, fadeFrames], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 1;

  const exitOpacity = fadeOut
    ? interpolate(frame, [durationInFrames - fadeFrames, durationInFrames], [1, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      })
    : 1;

  return (
    <AbsoluteFill style={{ opacity: Math.min(enterOpacity, exitOpacity) }}>
      {children}
    </AbsoluteFill>
  );
};
