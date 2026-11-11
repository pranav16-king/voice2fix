import React from "react";
import { interpolate, useCurrentFrame, Easing } from "remotion";

export type CursorKeyframe = {
  frame: number;
  x: number;
  y: number;
  click?: boolean;
};

export interface AnimatedCursorProps {
  keyframes: CursorKeyframe[];
  visible?: boolean;
  rippleColor?: string;
}

export const AnimatedCursor: React.FC<AnimatedCursorProps> = ({
  keyframes,
  visible = true,
  rippleColor = "rgba(37, 99, 235, 0.35)",
}) => {
  const frame = useCurrentFrame();

  if (!visible || keyframes.length === 0) return null;

  let x = keyframes[0].x;
  let y = keyframes[0].y;
  let clicking = false;
  let clickAge = -1;

  for (let i = 0; i < keyframes.length - 1; i++) {
    const curr = keyframes[i];
    const next = keyframes[i + 1];

    if (frame >= curr.frame && frame <= next.frame) {
      x = interpolate(frame, [curr.frame, next.frame], [curr.x, next.x], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
        easing: Easing.bezier(0.25, 0.1, 0.25, 1),
      });
      y = interpolate(frame, [curr.frame, next.frame], [curr.y, next.y], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
        easing: Easing.bezier(0.25, 0.1, 0.25, 1),
      });
      if (next.click && frame >= next.frame - 3) {
        clicking = true;
        clickAge = frame - (next.frame - 3);
      }
      break;
    }

    if (frame > next.frame) {
      x = next.x;
      y = next.y;
      if (next.click && frame <= next.frame + 9) {
        clickAge = frame - (next.frame - 3);
      }
    }
  }

  const scale = clicking ? 0.85 : 1;
  const showRipple = clickAge >= 0 && clickAge <= 12;
  const rippleProgress = showRipple
    ? interpolate(clickAge, [0, 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 0;

  return (
    <div
      className="pointer-events-none absolute z-50"
      style={{
        left: x,
        top: y,
        transform: `scale(${scale})`,
        transformOrigin: "5px 3px",
      }}
    >
      {showRipple && (
        <div
          className="absolute rounded-full"
          style={{
            left: 5,
            top: 3,
            width: 36,
            height: 36,
            border: `2px solid ${rippleColor}`,
            background: rippleColor,
            opacity: 1 - rippleProgress,
            transform: `translate(-50%, -50%) scale(${0.3 + rippleProgress * 1.1})`,
          }}
        />
      )}
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" style={{ filter: "drop-shadow(0 2px 4px rgba(15,23,42,0.25))" }}>
        <path
          d="M5 3L19 12L12 13L9 20L5 3Z"
          fill="#0F172A"
          stroke="#FFFFFF"
          strokeWidth="1.75"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
};
