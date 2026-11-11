import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { BrandColors } from "../../config";

export interface StatCardProps {
  label: string;
  before?: number;
  after: number;
  suffix?: string;
  prefix?: string;
  delay?: number;
  brand: BrandColors;
  accentColor?: string;
  className?: string;
  style?: React.CSSProperties;
}

export const StatCard: React.FC<StatCardProps> = ({
  label,
  before,
  after,
  suffix = "",
  prefix = "",
  delay = 0,
  brand,
  accentColor,
  className,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const entrance = spring({
    frame,
    fps,
    delay,
    config: { mass: 0.8, damping: 14, stiffness: 120 },
  });

  const counterProgress = spring({
    frame,
    fps,
    delay: delay + 8,
    config: { mass: 0.6, damping: 18, stiffness: 80 },
  });

  const startValue = before ?? 0;
  const currentValue = Math.round(
    interpolate(counterProgress, [0, 1], [startValue, after])
  );

  const highlightColor = accentColor ?? brand.primary;

  return (
    <div
      className={className}
      style={{
        opacity: entrance,
        transform: `translateY(${(1 - entrance) * 32}px)`,
        ...style,
      }}
    >
      <div
        className="flex flex-col items-center gap-2 rounded-2xl px-8 py-7"
        style={{
          background: brand.surface ?? "#FFFFFF",
          borderRadius: 16,
          border: `1px solid ${brand.border ?? "#E2E8F0"}`,
          boxShadow: "0 8px 30px rgba(15, 23, 42, 0.06)",
        }}
      >
        <span
          className="text-xs font-semibold uppercase tracking-wider"
          style={{ color: brand.textSecondary }}
        >
          {label}
        </span>

        {before !== undefined && (
          <span
            className="text-base line-through"
            style={{ color: brand.textSecondary, opacity: 0.55 }}
          >
            {prefix}{before.toLocaleString()}{suffix}
          </span>
        )}

        <span
          className="text-5xl font-bold tracking-tight"
          style={{
            color: highlightColor,
            fontFamily: "'Space Grotesk', system-ui, sans-serif",
          }}
        >
          {prefix}{currentValue.toLocaleString()}{suffix}
        </span>
      </div>
    </div>
  );
};
