import React from "react";
import { Img, staticFile, interpolate, useCurrentFrame } from "remotion";

export interface AppIconProps {
  src: string;
  size?: number;
  glow?: boolean;
  glowColor?: string;
  borderRadius?: number;
  className?: string;
  style?: React.CSSProperties;
}

export const AppIcon: React.FC<AppIconProps> = ({
  src,
  size = 120,
  glow = false,
  glowColor = "rgba(37, 99, 235, 0.4)",
  borderRadius,
  className,
  style,
}) => {
  const frame = useCurrentFrame();
  const cornerRadius = borderRadius ?? size * 0.22;

  const glowPulse = glow
    ? interpolate(Math.sin(frame * 0.08), [-1, 1], [0.4, 0.85])
    : 0;

  const resolvedSrc = src.startsWith("http://") || src.startsWith("https://") || src.startsWith("data:")
    ? src
    : staticFile(src.replace(/^\//, ""));

  return (
    <Img
      className={className}
      src={resolvedSrc}
      width={size}
      height={size}
      style={{
        borderRadius: cornerRadius,
        boxShadow: glow
          ? `0 0 ${20 + glowPulse * 40}px ${glowColor}, 0 20px 40px rgba(15, 23, 42, 0.16)`
          : "0 16px 36px rgba(15, 23, 42, 0.12)",
        objectFit: "contain",
        ...style,
      }}
    />
  );
};
