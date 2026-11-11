import React from "react";
import { interpolate, useCurrentFrame } from "remotion";

export interface FlowConnectorProps {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  color?: string;
  active?: boolean;
  dashed?: boolean;
  startFrame?: number;
  packetLoopFrames?: number;
  strokeWidth?: number;
}

export const FlowConnector: React.FC<FlowConnectorProps> = ({
  x1,
  y1,
  x2,
  y2,
  color = "#2563EB",
  active = true,
  dashed = false,
  startFrame = 0,
  packetLoopFrames = 45,
  strokeWidth = 3,
}) => {
  const frame = useCurrentFrame();
  const dx = x2 - x1;
  const dy = y2 - y1;
  const length = Math.sqrt(dx * dx + dy * dy);
  if (length < 1) return null;

  const drawProgress = interpolate(frame, [startFrame, startFrame + 18], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const angle = (Math.atan2(dy, dx) * 180) / Math.PI;
  const packetT = active ? ((frame - startFrame) % packetLoopFrames) / packetLoopFrames : -1;
  const px = x1 + dx * Math.max(0, packetT);
  const py = y1 + dy * Math.max(0, packetT);

  return (
    <g opacity={drawProgress}>
      <line
        x1={x1}
        y1={y1}
        x2={x1 + dx * drawProgress}
        y2={y1 + dy * drawProgress}
        stroke={active ? color : "#CBD5E1"}
        strokeWidth={strokeWidth}
        strokeDasharray={dashed ? "8 6" : undefined}
        strokeLinecap="round"
      />
      {drawProgress > 0.85 && (
        <polygon
          points="-10,-6 0,0 -10,6"
          fill={active ? color : "#CBD5E1"}
          transform={`translate(${x2}, ${y2}) rotate(${angle})`}
        />
      )}
      {active && drawProgress > 0.9 && frame >= startFrame && (
        <circle
          cx={px}
          cy={py}
          r={5.5}
          fill={color}
          stroke="#FFFFFF"
          strokeWidth={2}
        />
      )}
    </g>
  );
};
