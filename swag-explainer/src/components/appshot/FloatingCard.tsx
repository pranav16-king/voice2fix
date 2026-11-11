import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";

const VARIANTS = {
  glass: {
    background: "rgba(255, 255, 255, 0.88)",
    backdropFilter: "blur(20px)",
    WebkitBackdropFilter: "blur(20px)",
    border: "1px solid rgba(226, 232, 240, 0.9)",
    boxShadow: "0 12px 32px rgba(15, 23, 42, 0.07)",
  },
  solid: {
    background: "#FFFFFF",
    boxShadow: "0 8px 28px rgba(15, 23, 42, 0.06)",
    border: "1px solid #E2E8F0",
  },
  surface: {
    background: "#F1F5F9",
    boxShadow: "0 4px 16px rgba(15, 23, 42, 0.04)",
    border: "1px solid #E2E8F0",
  },
  dark: {
    background: "#0F172A",
    border: "1px solid rgba(255, 255, 255, 0.12)",
    boxShadow: "0 16px 40px rgba(15, 23, 42, 0.25)",
  },
} as const;

export interface FloatingCardProps {
  children: React.ReactNode;
  delay?: number;
  immediate?: boolean;
  variant?: keyof typeof VARIANTS;
  className?: string;
  style?: React.CSSProperties;
}

export const FloatingCard: React.FC<FloatingCardProps> = ({
  children,
  delay = 0,
  immediate = false,
  variant = "solid",
  className,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const entrance = immediate
    ? 1
    : spring({
        frame,
        fps,
        delay,
        config: { mass: 0.8, damping: 14, stiffness: 120 },
      });

  return (
    <div
      className={className}
      style={{
        borderRadius: 16,
        padding: 24,
        ...VARIANTS[variant],
        opacity: entrance,
        transform: `translateY(${(1 - entrance) * 20}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};
