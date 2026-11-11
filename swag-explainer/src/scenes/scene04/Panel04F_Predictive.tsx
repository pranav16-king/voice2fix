import React from "react";
import {
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Icon } from "../../components/appshot";
import { AGENTS_META } from "../../components/swag";
import { FONTS } from "../../fonts";

/**
 * Panel 04F — Agent 5: Predictive SLA Intelligence (local 0 .. 541f = scene 3152 .. 3693f)
 */

const RISK_SIGNALS = [
  { label: "Historical Resolution Patterns", sub: "Empirical p75/p90 duration", at: 96, icon: "chart-bar" as const },
  { label: "Category-Level SLA Baselines", sub: "e.g. Roads 7d · Water 2d", at: 132, icon: "book" as const },
  { label: "Ticket Age (Elapsed)", sub: "Time since ticket created", at: 168, icon: "clock" as const },
  { label: "Department Workload", sub: "Open queue saturation", at: 204, icon: "users" as const },
  { label: "Assignment Delays", sub: "Unacknowledged handoff gap", at: 240, icon: "zap" as const },
  { label: "Recurrence Signals", sub: "Chronic spatial hotspots", at: 274, icon: "trending-up" as const },
];

const RISK_TIERS = [
  { tier: "LOW", range: "< 0.45", color: "#16A34A", bg: "#DCFCE7", border: "#86EFAC" },
  { tier: "WATCH", range: "0.45 – 0.69", color: "#D97706", bg: "#FEF3C7", border: "#FCD34D" },
  { tier: "HIGH", range: "0.70 – 0.84", color: "#EA580C", bg: "#FFEDD5", border: "#FDBA74" },
  { tier: "CRITICAL", range: "≥ 0.85", color: "#DC2626", bg: "#FEE2E2", border: "#FCA5A5" },
];

export const Panel04F_Predictive: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [529, 541], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const meta = AGENTS_META.agent5;
  const alertActive = frame >= 331;
  const mitigated = frame >= 425;

  // Marker position along SLA Timeline: starts climbing into HIGH zone (72%), then mitigated safely before deadline!
  const timelinePos = interpolate(frame, [90, 325], [32, 72], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const alertEnter = spring({
    frame,
    fps,
    delay: 331,
    config: { mass: 0.7, damping: 14, stiffness: 125 },
  });

  const actionEnter = spring({
    frame,
    fps,
    delay: 425,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "1.12fr 0.98fr",
        gap: 24,
        opacity: Math.min(fadeIn, fadeOut),
      }}
    >
      {/* LEFT COLUMN: 6 Signals + Live SLA Timeline & 4 Risk Tier Badges */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #FDE68A",
          borderRadius: 20,
          padding: 22,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          boxShadow: "0 10px 28px rgba(217, 119, 6, 0.08)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Img src={staticFile(meta.badgeSvg)} style={{ width: 42, height: 42 }} />
            <div>
              <div style={{ fontSize: 12, fontWeight: 800, color: meta.color, fontFamily: FONTS.heading }}>
                AGENT 5 · PREDICTIVE SLA INTELLIGENCE (PARALLEL)
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                Continuous Open-Ticket Risk Estimation
              </div>
            </div>
          </div>

          <span
            style={{
              padding: "5px 11px",
              borderRadius: 999,
              background: "#FFFBEB",
              border: "1px solid #FCD34D",
              color: "#B45309",
              fontSize: 12,
              fontWeight: 700,
            }}
          >
            ● Scanning 15m / Event
          </span>
        </div>

        {/* 6 Signal Chips Grid */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 10 }}>
          {RISK_SIGNALS.map((sig) => {
            const lit = frame >= sig.at;
            return (
              <div
                key={sig.label}
                style={{
                  padding: "12px 13px",
                  borderRadius: 14,
                  background: lit ? "#FFFBEB" : "#F8FAFC",
                  border: `1.5px solid ${lit ? "#D97706" : "#E2E8F0"}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                  boxShadow: lit ? "0 6px 16px -6px rgba(217, 119, 6, 0.22)" : "none",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
                  <Icon name={sig.icon} size={15} color={lit ? "#D97706" : "#64748B"} />
                  <span style={{ fontSize: 13, fontWeight: 700, color: "#0F172A", lineHeight: 1.25 }}>
                    {sig.label}
                  </span>
                </div>
                <div style={{ fontSize: 11.5, color: "#475569" }}>{sig.sub}</div>
              </div>
            );
          })}
        </div>

        {/* Live SLA Timeline + 4 Risk Tier Badges */}
        <div
          style={{
            padding: 18,
            borderRadius: 16,
            background: "#F8FAFC",
            border: "1.5px solid #E2E8F0",
            display: "flex",
            flexDirection: "column",
            gap: 14,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 13, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
              LIVE SLA BREACH TIMELINE · #GRV-20261109-0017
            </span>
            <div style={{ display: "flex", gap: 7 }}>
              {RISK_TIERS.map((t) => {
                const currentTier =
                  mitigated
                    ? t.tier === "WATCH"
                    : timelinePos >= 68
                      ? t.tier === "HIGH"
                      : t.tier === "WATCH";
                return (
                  <span
                    key={t.tier}
                    style={{
                      padding: "3px 9px",
                      borderRadius: 8,
                      background: currentTier ? t.color : t.bg,
                      border: `1.5px solid ${currentTier ? t.color : t.border}`,
                      color: currentTier ? "#FFFFFF" : t.color,
                      fontSize: 11,
                      fontWeight: 800,
                      fontFamily: "'JetBrains Mono', monospace",
                    }}
                  >
                    {t.tier}
                  </span>
                );
              })}
            </div>
          </div>

          {/* Visual SLA Bar with T-2d Alert Pin & Deadline Marker */}
          <div style={{ position: "relative", paddingTop: 26, paddingBottom: 18 }}>
            {/* Current Ticket Pin */}
            <div
              style={{
                position: "absolute",
                left: `${timelinePos}%`,
                top: 0,
                transform: "translateX(-50%)",
                padding: "3px 9px",
                borderRadius: 8,
                background: mitigated ? "#16A34A" : "#EA580C",
                color: "#FFFFFF",
                fontSize: 11,
                fontWeight: 800,
                fontFamily: "'JetBrains Mono', monospace",
                whiteSpace: "nowrap",
              }}
            >
              {mitigated ? "Mitigated (T-2d)" : "T-2d · Risk 0.78 (HIGH)"}
            </div>

            {/* Gradient Track */}
            <div
              style={{
                height: 14,
                borderRadius: 999,
                background: "linear-gradient(90deg, #16A34A 0%, #D97706 48%, #EA580C 74%, #DC2626 100%)",
                position: "relative",
              }}
            >
              {/* Marker Dot */}
              <div
                style={{
                  position: "absolute",
                  left: `${timelinePos}%`,
                  top: "50%",
                  width: 20,
                  height: 20,
                  borderRadius: 999,
                  background: "#FFFFFF",
                  border: `4px solid ${mitigated ? "#16A34A" : "#EA580C"}`,
                  transform: "translate(-50%, -50%)",
                  boxShadow: "0 2px 8px rgba(15,23,42,0.28)",
                }}
              />
            </div>

            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: 11.5,
                fontWeight: 700,
                color: "#475569",
                marginTop: 8,
              }}
            >
              <span>Day 0 (Ticket Created)</span>
              <span style={{ color: "#B45309" }}>T-2d Pre-Breach Alert Window</span>
              <span style={{ color: "#DC2626" }}>SLA Deadline (Day 7)</span>
            </div>
          </div>
        </div>
      </div>

      {/* RIGHT COLUMN: Pre-Breach Supervisor Alert -> Proactive Reassignment */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: 16,
        }}
      >
        {/* TOP: Pre-Breach Supervisor Alert (331f+) */}
        <div
          style={{
            backgroundColor: alertActive ? "#FFFBEB" : "#FFFFFF",
            border: alertActive ? "2px solid #D97706" : "1.5px solid #E2E8F0",
            borderRadius: 20,
            padding: 22,
            boxShadow: alertActive
              ? "0 16px 36px -10px rgba(217, 119, 6, 0.25)"
              : "0 6px 18px rgba(15, 23, 42, 0.04)",
            opacity: alertActive ? 0.35 + alertEnter * 0.65 : 0.45,
            display: "flex",
            flexDirection: "column",
            gap: 12,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span
              style={{
                padding: "5px 12px",
                borderRadius: 999,
                background: "#EA580C",
                color: "#FFFFFF",
                fontSize: 12,
                fontWeight: 800,
                fontFamily: FONTS.heading,
              }}
            >
              ⚠ PRE-BREACH SUPERVISOR ALERT
            </span>
            <span
              style={{
                fontFamily: "'JetBrains Mono', monospace",
                fontSize: 13,
                fontWeight: 800,
                color: "#B45309",
              }}
            >
              T-2d before deadline
            </span>
          </div>

          <h3 style={{ margin: 0, fontSize: 22, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
            Early Warning Sent to Officer & Supervisor
          </h3>

          <div
            style={{
              padding: 14,
              borderRadius: 14,
              background: "#FFFFFF",
              border: "1px solid #FDE68A",
              fontSize: 14,
              color: "#334155",
              lineHeight: 1.45,
            }}
          >
            “<strong>GRV-20261109-0017</strong> (Roads · Gate 4) is predicted at <strong>HIGH breach risk</strong> due to PWD queue load and 2d assignment lag. <strong>2 days remain before SLA deadline.</strong>”
          </div>

          <div style={{ display: "flex", gap: 10 }}>
            <span
              style={{
                padding: "6px 12px",
                borderRadius: 10,
                background: "#FEF3C7",
                color: "#92400E",
                fontSize: 12.5,
                fontWeight: 700,
              }}
            >
              Command Center Escalation L2
            </span>
            <span
              style={{
                padding: "6px 12px",
                borderRadius: 10,
                background: "#FFFFFF",
                border: "1px solid #FCD34D",
                color: "#92400E",
                fontSize: 12.5,
                fontWeight: 700,
              }}
            >
              Proactive Citizen Delay Notice
            </span>
          </div>
        </div>

        {/* BOTTOM: Proactive Reassignment Before Breach (425f+) */}
        <div
          style={{
            flex: 1,
            backgroundColor: mitigated ? "#F0FDF4" : "#FFFFFF",
            border: mitigated ? "2px solid #16A34A" : "1.5px solid #E2E8F0",
            borderRadius: 20,
            padding: 22,
            boxShadow: mitigated
              ? "0 16px 36px -10px rgba(22, 163, 74, 0.2)"
              : "0 6px 18px rgba(15, 23, 42, 0.04)",
            opacity: mitigated ? 0.35 + actionEnter * 0.65 : 0.45,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span
              style={{
                padding: "5px 12px",
                borderRadius: 999,
                background: mitigated ? "#16A34A" : "#F1F5F9",
                color: mitigated ? "#FFFFFF" : "#475569",
                fontSize: 12,
                fontWeight: 800,
                fontFamily: FONTS.heading,
              }}
            >
              ✓ PROACTIVE INTERVENTION
            </span>
            <span style={{ fontSize: 12.5, fontWeight: 700, color: "#15803D" }}>
              Before Deadline Missed
            </span>
          </div>

          <div
            style={{
              padding: 14,
              borderRadius: 14,
              background: "#FFFFFF",
              border: "1.5px solid #BBF7D0",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 12,
            }}
          >
            <div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "#64748B" }}>ACTION TAKEN AT T-2d</div>
              <div style={{ fontSize: 16, fontWeight: 700, color: "#0F172A", marginTop: 2 }}>
                Reassigned to Field Relief Team
              </div>
              <div style={{ fontSize: 12.5, color: "#166534", marginTop: 2 }}>
                Logged under HUMAN Supervisor Actor
              </div>
            </div>
            <div
              style={{
                width: 42,
                height: 42,
                borderRadius: 999,
                background: "#DCFCE7",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexShrink: 0,
              }}
            >
              <Icon name="check" size={22} color="#16A34A" strokeWidth={2.6} />
            </div>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              padding: "10px 14px",
              borderRadius: 12,
              background: "#FFFFFF",
              border: "1px solid #BBF7D0",
              fontSize: 12.5,
              fontWeight: 700,
            }}
          >
            <span style={{ color: "#475569" }}>Example Ticket Risk State</span>
            <span style={{ fontFamily: "'JetBrains Mono', monospace", color: "#15803D" }}>
              HIGH (0.78) → WATCH · 2d Buffer Saved
            </span>
          </div>

          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              paddingTop: 8,
              borderTop: "1px dashed #BBF7D0",
              fontSize: 13.5,
              fontWeight: 700,
            }}
          >
            <span style={{ color: "#94A3B8", textDecoration: "line-through" }}>
              Discovering delays only after breach
            </span>
            <span style={{ color: "#15803D" }}>Acted Proactively ✓</span>
          </div>
        </div>
      </div>
    </div>
  );
};
