import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { FLAT_CAPTIONS } from "../../data/captions";

export const SyncedSubtitle: React.FC = () => {
  const frame = useCurrentFrame();

  const active = FLAT_CAPTIONS.find(
    (c) => frame >= c.startFrame && frame <= c.endFrame + 4,
  );

  if (!active) {
    return null;
  }

  const fadeIn = interpolate(
    frame,
    [active.startFrame, active.startFrame + 5],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  const fadeOut = interpolate(
    frame,
    [active.endFrame, active.endFrame + 5],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
  );

  const opacity = Math.min(fadeIn, fadeOut);
  if (opacity <= 0.01) {
    return null;
  }

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: 18,
        zIndex: 100,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        opacity,
      }}
    >
      <div
        style={{
          background: "rgba(15, 23, 42, 0.90)",
          border: "1px solid rgba(255, 255, 255, 0.14)",
          borderRadius: 14,
          padding: "10px 26px",
          maxWidth: 1580,
          boxShadow: "0 10px 30px rgba(15, 23, 42, 0.22)",
        }}
      >
        <p
          style={{
            margin: 0,
            color: "#FFFFFF",
            fontSize: 23,
            fontWeight: 500,
            lineHeight: 1.3,
            textAlign: "center",
            fontFamily: "'Inter', 'Manrope', system-ui, sans-serif",
            letterSpacing: "-0.005em",
          }}
        >
          {active.text}
        </p>
      </div>
    </div>
  );
};
