import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";

export interface FadeInProps {
  children: React.ReactNode;
  delay?: number;
  immediate?: boolean;
  direction?: "up" | "down" | "left" | "right" | "none";
  distance?: number;
  className?: string;
  style?: React.CSSProperties;
}

export const FadeIn: React.FC<FadeInProps> = ({
  children,
  delay = 0,
  immediate = false,
  direction = "up",
  distance = 40,
  className,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const progress = immediate
    ? 1
    : spring({
        frame,
        fps,
        delay,
        config: { mass: 0.8, damping: 14, stiffness: 120 },
      });

  const translateMap = {
    up: `translateY(${(1 - progress) * distance}px)`,
    down: `translateY(${(1 - progress) * -distance}px)`,
    left: `translateX(${(1 - progress) * distance}px)`,
    right: `translateX(${(1 - progress) * -distance}px)`,
    none: "none",
  };

  return (
    <div
      className={className}
      style={{
        opacity: progress,
        transform: translateMap[direction],
        ...style,
      }}
    >
      {children}
    </div>
  );
};
