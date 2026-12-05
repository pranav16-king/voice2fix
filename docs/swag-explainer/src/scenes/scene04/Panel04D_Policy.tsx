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
import { AGENTS_META, FlowConnector } from "../../components/swag";
import { FONTS } from "../../fonts";

/**
 * Panel 04D — Agent 2: Safety & Policy Gatekeeper (local 0 .. 675f = scene 1911 .. 2586f)
 */

const POLICY_INPUTS = [
  { label: "Category Master (Truth)", val: "CAT-001..060 Lookup", at: 66 },
  { label: "Sensitive & Identity Flags", val: "sensitive · identity_hiding", at: 102 },
  { label: "Confidence & Cross-Check", val: "Score ≥ 0.60 / 0.85", at: 144 },
  { label: "RAG Evidence Pack", val: "Precedents & Similarity", at: 184 },
  { label: "Configured Rules (R-01..R-10)", val: "Deterministic Guardrails", at: 218 },
];

const DECISION_PATHS = [
  {
    id: "AUTO_ROUTE",
    title: "1. AUTO_ROUTE",
    criteria: "Routine category (sensitive=false) · Confidence ≥ 0.60",
    action: "Routes to Dept & Default Assignee · Dispatches Work Order",
    color: "#2563EB",
    bg: "#EFF6FF",
    border: "#BFDBFE",
    at: 260,
  },
  {
    id: "AUTO_RESOLVE",
    title: "2. AUTO_RESOLVE (Proposal)",
    criteria: "Strictly qualified routine · Conf ≥ 0.85 · Sim ≥ 0.78 · ≥2 Precedents",
    action: "Sends AI-generated resolution proposal · Citizen Confirm / Dispute",
    color: "#0D9488",
    bg: "#F0FDFA",
    border: "#99F6E4",
    at: 347,
  },
  {
    id: "HUMAN_REVIEW",
    title: "3. HUMAN_REVIEW",
    criteria: "Unmapped category · Conf < 0.60 · Cross-check mismatch / Reopened",
    action: "Placed in General Officer Review Queue with AI reasoning trace",
    color: "#D97706",
    bg: "#FFFBEB",
    border: "#FDE68A",
    at: 468,
  },
  {
    id: "HUMAN_REVIEW_RESTRICTED",
    title: "4. HUMAN_REVIEW_RESTRICTED",
    criteria: "Sensitive = true OR Identity-Hiding = true (Ragging, Harassment, etc.)",
    action: "Sensitive Cell Queue Only · Reporter masked as ANON-xxxx",
    color: "#DC2626",
    bg: "#FEF2F2",
    border: "#FECACA",
    at: 528,
  },
];

export const Panel04D_Policy: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [663, 675], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const meta = AGENTS_META.agent2;
  const hardLockActive = frame >= 594;
  const hardLockEnter = spring({
    frame,
    fps,
    delay: 594,
    config: { mass: 0.65, damping: 13, stiffness: 135 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        gap: 14,
        opacity: Math.min(fadeIn, fadeOut),
      }}
    >
      {/* Main Grid: Policy Checks (Left) -> Branch Connectors (Center) -> 4 Decision Paths (Right) */}
      <div
        style={{
          flex: 1,
          minHeight: 0,
          display: "grid",
          gridTemplateColumns: "0.95fr 84px 1.35fr",
          alignItems: "center",
        }}
      >
        {/* LEFT: Policy Inputs + Deterministic Rules Engine */}
        <div
          style={{
            height: "100%",
            backgroundColor: "#FFFFFF",
            border: "1.5px solid #BFDBFE",
            borderRadius: 20,
            padding: 20,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            boxShadow: "0 10px 28px rgba(37, 99, 235, 0.08)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Img src={staticFile(meta.badgeSvg)} style={{ width: 42, height: 42 }} />
            <div>
              <div style={{ fontSize: 12, fontWeight: 800, color: meta.color, fontFamily: FONTS.heading }}>
                AGENT 2 · POLICY GATEKEEPER
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                Deterministic Rules Engine
              </div>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
            {POLICY_INPUTS.map((inp) => {
              const lit = frame >= inp.at;
              return (
                <div
                  key={inp.label}
                  style={{
                    padding: "10px 14px",
                    borderRadius: 12,
                    background: lit ? "#EFF6FF" : "#F8FAFC",
                    border: `1.5px solid ${lit ? "#2563EB" : "#E2E8F0"}`,
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <Icon
                      name={lit ? "check" : "shield"}
                      size={15}
                      color={lit ? "#2563EB" : "#94A3B8"}
                      strokeWidth={2.5}
                    />
                    <span style={{ fontSize: 13.5, fontWeight: 700, color: "#0F172A" }}>{inp.label}</span>
                  </div>
                  <span
                    style={{
                      fontSize: 11.5,
                      fontWeight: 600,
                      color: lit ? "#1D4ED8" : "#64748B",
                      fontFamily: "'JetBrains Mono', monospace",
                    }}
                  >
                    {inp.val}
                  </span>
                </div>
              );
            })}
          </div>

          <div
            style={{
              padding: "12px 14px",
              borderRadius: 12,
              background: "#EFF6FF",
              border: "1.5px solid #BFDBFE",
              color: "#0F172A",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <span style={{ fontSize: 13, fontWeight: 800, fontFamily: FONTS.heading, color: "#1E3A8A" }}>
              4 Mutually Exclusive Branches
            </span>
            <span
              style={{
                fontSize: 11.5,
                fontWeight: 700,
                color: "#1D4ED8",
                background: "#FFFFFF",
                border: "1px solid #93C5FD",
                padding: "3px 8px",
                borderRadius: 7,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              Rules R-01 → R-10
            </span>
          </div>
        </div>

        {/* CENTER: SVG Branch Connectors into 4 Decision Paths */}
        <svg width="84" height="530" viewBox="0 0 84 530" style={{ overflow: "visible" }}>
          {DECISION_PATHS.map((path, i) => {
            const targetY = 62 + i * 134;
            return (
              <FlowConnector
                key={path.id}
                x1={2}
                y1={265}
                x2={80}
                y2={targetY}
                color={path.color}
                active={frame >= path.at}
                startFrame={path.at - 10}
                packetLoopFrames={44}
                strokeWidth={2.8}
              />
            );
          })}
        </svg>

        {/* RIGHT: The 4 Deterministic Decision Path Cards */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: 14,
            height: 530,
            justifyContent: "center",
          }}
        >
          {DECISION_PATHS.map((path, idx) => {
            const lit = frame >= path.at;
            const isActiveFocus =
              (idx === 0 && frame >= 260 && frame < 347) ||
              (idx === 1 && frame >= 347 && frame < 468) ||
              (idx === 2 && frame >= 468 && frame < 528) ||
              (idx === 3 && frame >= 528);

            return (
              <div
                key={path.id}
                style={{
                  height: 120,
                  padding: "14px 18px",
                  borderRadius: 16,
                  backgroundColor: lit ? path.bg : "#FFFFFF",
                  border: isActiveFocus
                    ? `2.5px solid ${path.color}`
                    : lit
                      ? `1.5px solid ${path.border}`
                      : "1.5px solid #E2E8F0",
                  boxShadow: isActiveFocus
                    ? `0 12px 26px -8px ${path.color}30, 0 0 0 3px ${path.color}16`
                    : "0 4px 14px rgba(15, 23, 42, 0.04)",
                  opacity: lit ? 1 : 0.42,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span
                    style={{
                      fontSize: 16.5,
                      fontWeight: 800,
                      color: path.color,
                      fontFamily: "'JetBrains Mono', monospace",
                    }}
                  >
                    {path.title}
                  </span>
                  <span
                    style={{
                      padding: "3px 10px",
                      borderRadius: 999,
                      background: "#FFFFFF",
                      border: `1px solid ${path.border}`,
                      color: path.color,
                      fontSize: 11.5,
                      fontWeight: 700,
                    }}
                  >
                    {idx <= 1 ? "Routine Eligible" : "Human Escalation"}
                  </span>
                </div>

                <div style={{ fontSize: 13.5, fontWeight: 600, color: "#0F172A" }}>{path.criteria}</div>
                <div style={{ fontSize: 12.5, color: "#475569" }}>→ {path.action}</div>
              </div>
            );
          })}
        </div>
      </div>

      {/* BOTTOM MANDATORY HARD-LOCK BANNER (594f+) */}
      <div
        style={{
          padding: "13px 22px",
          borderRadius: 16,
          backgroundColor: hardLockActive ? "#DC2626" : "#FEF2F2",
          border: "2px solid #DC2626",
          color: hardLockActive ? "#FFFFFF" : "#B91C1C",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          boxShadow: hardLockActive ? "0 14px 30px -6px rgba(220, 38, 38, 0.35)" : "none",
          transform: hardLockActive ? `scale(${0.98 + hardLockEnter * 0.02})` : "none",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div
            style={{
              width: 36,
              height: 36,
              borderRadius: 10,
              background: hardLockActive ? "rgba(255,255,255,0.18)" : "#FEE2E2",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Icon name="shield" size={20} color={hardLockActive ? "#FFFFFF" : "#DC2626"} />
          </div>
          <span style={{ fontSize: 18, fontWeight: 800, fontFamily: FONTS.heading, letterSpacing: "0.01em" }}>
            HARD-LOCK SAFEGUARD: Sensitive Cases Can NEVER Be Closed by AI
          </span>
        </div>

        <span
          style={{
            padding: "5px 12px",
            borderRadius: 8,
            background: hardLockActive ? "rgba(255,255,255,0.16)" : "#FFFFFF",
            color: hardLockActive ? "#FFFFFF" : "#B91C1C",
            fontSize: 12.5,
            fontWeight: 700,
            fontFamily: "'JetBrains Mono', monospace",
          }}
        >
          Enforced at Code · Gateway · DB Trigger
        </span>
      </div>
    </div>
  );
};
