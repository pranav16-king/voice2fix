import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import type { BrandColors } from "../../config";

interface OrbConfig {
  color: string;
  size: number;
  x: number;
  y: number;
  speed: number;
}

export type AmbientVariant = "light" | "medium" | "deep" | "dark";

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return `rgba(37, 99, 235, ${alpha})`;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function buildConfig(brand: BrandColors, variant: AmbientVariant) {
  const p = brand.primary;
  const pl = brand.primaryLight;
  const teal = brand.teal ?? "#0D9488";
  const violet = brand.violet ?? "#7C3AED";

  const configs: Record<AmbientVariant, { gradient: string; orbs: OrbConfig[]; dotColor: string }> = {
    light: {
      gradient: `linear-gradient(180deg, #FFFFFF 0%, ${brand.background} 55%, ${pl}33 100%)`,
      orbs: [
        { color: hexToRgba(p, 0.08), size: 700, x: 25, y: 20, speed: 0.08 },
        { color: hexToRgba(teal, 0.06), size: 550, x: 78, y: 72, speed: -0.05 },
        { color: hexToRgba(violet, 0.05), size: 480, x: 52, y: 85, speed: 0.06 },
      ],
      dotColor: "rgba(15, 23, 42, 0.035)",
    },
    medium: {
      gradient: `linear-gradient(180deg, #FFFFFF 0%, ${pl}55 45%, ${brand.background} 100%)`,
      orbs: [
        { color: hexToRgba(p, 0.1), size: 750, x: 20, y: 30, speed: 0.06 },
        { color: hexToRgba(teal, 0.08), size: 600, x: 75, y: 60, speed: -0.04 },
        { color: hexToRgba(p, 0.07), size: 450, x: 45, y: 15, speed: 0.07 },
      ],
      dotColor: "rgba(15, 23, 42, 0.04)",
    },
    deep: {
      gradient: `linear-gradient(180deg, ${pl} 0%, ${brand.background} 50%, ${pl}88 100%)`,
      orbs: [
        { color: hexToRgba(p, 0.14), size: 650, x: 25, y: 20, speed: 0.07 },
        { color: hexToRgba(violet, 0.1), size: 500, x: 65, y: 70, speed: -0.05 },
        { color: hexToRgba(teal, 0.1), size: 450, x: 80, y: 40, speed: 0.04 },
      ],
      dotColor: "rgba(15, 23, 42, 0.04)",
    },
    dark: {
      gradient: "linear-gradient(180deg, #0F172A 0%, #1E293B 50%, #0F172A 100%)",
      orbs: [
        { color: hexToRgba(p, 0.12), size: 600, x: 30, y: 25, speed: 0.08 },
        { color: hexToRgba(violet, 0.1), size: 500, x: 70, y: 65, speed: -0.05 },
      ],
      dotColor: "rgba(255,255,255,0.04)",
    },
  };

  return configs[variant];
}

export interface AmbientBackgroundProps {
  brand: BrandColors;
  variant?: AmbientVariant;
  showGrid?: boolean;
}

export const AmbientBackground: React.FC<AmbientBackgroundProps> = ({
  brand,
  variant = "light",
  showGrid = true,
}) => {
  const frame = useCurrentFrame();
  const config = buildConfig(brand, variant);

  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" style={{ background: config.gradient }}>
      {config.orbs.map((orb, i) => {
        const offsetX = Math.sin(frame * orb.speed * 0.02) * 40;
        const offsetY = Math.cos(frame * orb.speed * 0.025) * 30;
        const scale = interpolate(
          Math.sin(frame * 0.008 + i),
          [-1, 1],
          [0.92, 1.08]
        );

        return (
          <div
            key={i}
            className="absolute rounded-full"
            style={{
              width: orb.size,
              height: orb.size,
              left: `${orb.x}%`,
              top: `${orb.y}%`,
              transform: `translate(-50%, -50%) translate(${offsetX}px, ${offsetY}px) scale(${scale})`,
              background: `radial-gradient(circle, ${orb.color} 0%, transparent 70%)`,
              filter: "blur(60px)",
            }}
          />
        );
      })}

      {showGrid && (
        <div
          className="absolute inset-0"
          style={{
            backgroundImage: `radial-gradient(circle at 1px 1px, ${config.dotColor} 1px, transparent 0)`,
            backgroundSize: "32px 32px",
          }}
        />
      )}
    </div>
  );
};
