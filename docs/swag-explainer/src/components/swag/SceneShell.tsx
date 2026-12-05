import React from "react";
import { Img, staticFile } from "remotion";
import { FadeIn } from "../appshot";

export interface SceneShellProps {
  eyebrow: string;
  eyebrowColor?: string;
  title: string;
  subtitle?: string;
  rightBadge?: React.ReactNode;
  immediate?: boolean;
  children: React.ReactNode;
}

export const SceneShell: React.FC<SceneShellProps> = ({
  eyebrow,
  eyebrowColor = "#2563EB",
  title,
  subtitle,
  rightBadge,
  immediate = false,
  children,
}) => {
  return (
    <div
      style={{
        position: "relative",
        width: "100%",
        height: "100%",
        padding: "36px 68px 124px 68px",
        display: "flex",
        flexDirection: "column",
        boxSizing: "border-box",
      }}
    >
      {/* Top Header Strip */}
      <FadeIn direction="down" distance={18} immediate={immediate} delay={0}>
        <div
          style={{
            display: "flex",
            alignItems: "flex-start",
            justifyContent: "space-between",
            marginBottom: 18,
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 6 }}>
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "4px 12px",
                  borderRadius: 999,
                  backgroundColor: `${eyebrowColor}15`,
                  border: `1px solid ${eyebrowColor}33`,
                  color: eyebrowColor,
                  fontSize: 13,
                  fontWeight: 700,
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                  fontFamily: "'Space Grotesk', sans-serif",
                }}
              >
                {eyebrow}
              </span>
            </div>
            <h1
              style={{
                margin: 0,
                fontSize: 44,
                fontWeight: 700,
                lineHeight: 1.12,
                color: "#0F172A",
                fontFamily: "'Space Grotesk', sans-serif",
                letterSpacing: "-0.02em",
              }}
            >
              {title}
            </h1>
            {subtitle && (
              <p
                style={{
                  margin: "6px 0 0 0",
                  fontSize: 19,
                  color: "#475569",
                  fontFamily: "'Inter', 'Manrope', sans-serif",
                  fontWeight: 500,
                }}
              >
                {subtitle}
              </p>
            )}
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            {rightBadge}
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "8px 14px",
                borderRadius: 12,
                backgroundColor: "#FFFFFF",
                border: "1px solid #E2E8F0",
                boxShadow: "0 2px 8px rgba(15,23,42,0.04)",
              }}
            >
              <Img
                src={staticFile("assets/svg/voice2fix-logo-emblem.svg")}
                style={{ width: 26, height: 26 }}
              />
              <span
                style={{
                  fontSize: 15,
                  fontWeight: 700,
                  color: "#0F172A",
                  fontFamily: "'Space Grotesk', sans-serif",
                  whiteSpace: "nowrap",
                }}
              >
                Voice2Fix
              </span>
            </div>
          </div>
        </div>
      </FadeIn>

      {/* Main Content Workspace */}
      <div style={{ flex: 1, minHeight: 0, position: "relative" }}>
        {children}
      </div>
    </div>
  );
};
