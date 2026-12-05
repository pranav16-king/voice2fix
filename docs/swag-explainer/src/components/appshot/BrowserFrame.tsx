import React from "react";
import { spring, useCurrentFrame, useVideoConfig } from "remotion";

const variants = {
  light: {
    titleBarBg: "linear-gradient(180deg, #F8FAFC 0%, #F1F5F9 100%)",
    titleBarBorder: "#E2E8F0",
    outerBorder: "1px solid rgba(15, 23, 42, 0.08)",
    addressBarBg: "#FFFFFF",
    addressBarBorder: "1px solid #E2E8F0",
    urlColor: "#475569",
    contentBg: "#FFFFFF",
  },
  dark: {
    titleBarBg: "linear-gradient(180deg, #1E293B 0%, #0F172A 100%)",
    titleBarBorder: "#334155",
    outerBorder: "1px solid #334155",
    addressBarBg: "rgba(255,255,255,0.06)",
    addressBarBorder: "1px solid rgba(255,255,255,0.1)",
    urlColor: "#FFFFFF",
    contentBg: "#0F172A",
  },
} as const;

export interface BrowserFrameProps {
  children: React.ReactNode;
  url?: string;
  delay?: number;
  className?: string;
  scale?: number;
  variant?: "light" | "dark";
  width?: number;
  height?: number;
  style?: React.CSSProperties;
}

export const BrowserFrame: React.FC<BrowserFrameProps> = ({
  children,
  url = "voice2fix.civic.gov.in/dashboard",
  delay = 0,
  className,
  scale = 1,
  variant = "light",
  width,
  height,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    delay,
    config: { mass: 1.2, damping: 16, stiffness: 80 },
  });

  const v = variants[variant];

  return (
    <div
      className={className}
      style={{
        opacity: enter,
        transform: `scale(${0.92 + enter * 0.08}) scale(${scale})`,
        width: width ? `${width}px` : undefined,
        ...style,
      }}
    >
      <div
        className="overflow-hidden"
        style={{
          borderRadius: 14,
          boxShadow:
            "0 25px 65px -12px rgba(15, 23, 42, 0.12), 0 12px 24px -8px rgba(15, 23, 42, 0.08)",
          border: v.outerBorder,
        }}
      >
        {/* Title bar */}
        <div
          className="flex items-center gap-2 px-5 py-3"
          style={{
            background: v.titleBarBg,
            borderBottom: `1px solid ${v.titleBarBorder}`,
          }}
        >
          {/* macOS traffic lights */}
          <div className="flex" style={{ gap: 7 }}>
            <div
              className="rounded-full shadow-sm"
              style={{ width: 12, height: 12, background: "#FF5F57" }}
            />
            <div
              className="rounded-full shadow-sm"
              style={{ width: 12, height: 12, background: "#FEBC2E" }}
            />
            <div
              className="rounded-full shadow-sm"
              style={{ width: 12, height: 12, background: "#28C840" }}
            />
          </div>

          {/* Address bar */}
          <div
            className="ml-4 flex flex-1 items-center gap-2 rounded-lg px-3 py-1.5 shadow-xs"
            style={{
              background: v.addressBarBg,
              border: v.addressBarBorder,
            }}
          >
            <svg
              width="13"
              height="13"
              viewBox="0 0 24 24"
              fill="none"
              stroke="#64748B"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
              <path d="M7 11V7a5 5 0 0 1 10 0v4" />
            </svg>
            <span
              className="font-mono text-xs tracking-tight"
              style={{ color: v.urlColor }}
            >
              {url}
            </span>
          </div>
        </div>

        {/* Content */}
        <div
          className="relative overflow-hidden"
          style={{
            background: v.contentBg,
            height: height ? `${height}px` : undefined,
          }}
        >
          {children}
        </div>
      </div>
    </div>
  );
};
