import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { AmbientBackground, FadeIn, Icon } from "../components/appshot";
import { SceneShell } from "../components/swag";
import { appConfig, civicTypography } from "../app-config";
import { FONTS } from "../fonts";

const PRINCIPLES = [
  {
    num: 1,
    title: "Citizen Confirmation Before Ticket Creation",
    detail: "Draft ≠ Ticket. Citizen explicitly confirms or edits before submission.",
    color: "#7C3AED",
    bg: "#F5F3FF",
    revealAt: 96,
    activeEnd: 136,
    icon: "check" as const,
  },
  {
    num: 2,
    title: "No AI Auto-Rejection",
    detail: "State machine has zero transition paths for AI to reject or dismiss a case.",
    color: "#2563EB",
    bg: "#EFF6FF",
    revealAt: 137,
    activeEnd: 183,
    icon: "shield" as const,
  },
  {
    num: 3,
    title: "Sensitive & Identity-Hiding → Restricted Human Review",
    detail: "CAT-001..007 locked from auto-close; routed to Sensitive Cell with ANON-xxxx.",
    color: "#DC2626",
    bg: "#FEF2F2",
    revealAt: 184,
    activeEnd: 238,
    secondStart: 322,
    secondEnd: 386,
    icon: "eye" as const,
  },
  {
    num: 4,
    title: "Duplicate Grouping Never Removes Individual Tickets",
    detail: "Links related reports to INC-xxxx while preserving every citizen ticket & timeline.",
    color: "#4F46E5",
    bg: "#EEF2FF",
    revealAt: 239,
    activeEnd: 321,
    icon: "users" as const,
  },
  {
    num: 5,
    title: "Every AI Action Logged With Full Traceability",
    detail: "Model version, confidence score, timestamp, rule ID & reasoning in append-only log.",
    color: "#0D9488",
    bg: "#F0FDFA",
    revealAt: 387,
    activeEnd: 542,
    icon: "file-text" as const,
  },
  {
    num: 6,
    title: "Citizens Can Dispute & Reopen Their Own Grievance",
    detail: "One-tap Dispute sets REOPENED and routes straight to human supervisor review.",
    color: "#16A34A",
    bg: "#F0FDF4",
    revealAt: 543,
    activeEnd: 685,
    icon: "arrow-right" as const,
  },
];

const AUDIT_ENTRIES = [
  {
    actor: "CITIZEN",
    actorBg: "#EDE9FE",
    actorColor: "#6D28D9",
    time: "10:24:12 UTC",
    summary: "Confirmed editable draft DRF-20261109-0042 → Created #GRV-20261109-0042",
    meta: "actor_id: ANON-7F3A (masked) · gate: explicit_confirm",
    appearAt: 96,
  },
  {
    actor: "AI_SYSTEM",
    actorBg: "#DBEAFE",
    actorColor: "#1D4ED8",
    time: "10:24:14 UTC",
    summary: "Policy Gate AUTO_ROUTE · Category Master CAT-020 (Water Supply)",
    meta: 'model: llama-3.3-70b · confidence: 0.94 · reasoning: "Non-sensitive; 2 RAG precedents"',
    appearAt: 387,
  },
  {
    actor: "HUMAN",
    actorBg: "#CCFBF1",
    actorColor: "#0F766E",
    time: "10:26:05 UTC",
    summary: "Officer OPS-104 verified HIGH-Risk Approval Checkpoint & dispatched WO-042",
    meta: "role: OFFICER · checkpoint: tool_gateway.workorder.create · verified: true",
    appearAt: 418,
  },
  {
    actor: "DEPARTMENT",
    actorBg: "#DCFCE7",
    actorColor: "#15803D",
    time: "14:10:40 UTC",
    summary: "External Dept Webhook callback accepted (WO-20261109-042 · Repaired)",
    meta: "X-Signature: HMAC-SHA256 valid · awaiting citizen Confirm or Dispute",
    appearAt: 448,
  },
];

export const Scene07: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const identityActive = frame >= 322 && frame <= 386;
  const approvalActive = (frame >= 184 && frame <= 238) || frame >= 543;
  const auditActive = frame >= 387 && frame <= 542;
  const disputeActive = frame >= 543;

  return (
    <AbsoluteFill>
      <AmbientBackground brand={appConfig.brand} variant="light" />

      {/* Sound cues aligned with each Trust Principle & Inspector update */}
      <Sequence from={96} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={184} durationInFrames={42}>
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.22} />
      </Sequence>
      <Sequence from={322} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={387} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={543} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      <SceneShell
        eyebrow="Responsible AI, Security & Trust"
        eyebrowColor="#2563EB"
        title="Trust Built Into Every Gate and Audit Trail"
        subtitle="Non-negotiable safeguards separating autonomous assistance from human accountability"
        immediate
        rightBadge={
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "7px 14px",
              borderRadius: 999,
              backgroundColor: "#ECFDF5",
              border: "1.5px solid #86EFAC",
              fontSize: 12.5,
              fontWeight: 700,
              color: "#15803D",
              fontFamily: civicTypography.monoFont,
            }}
          >
            audit_immutable() Trigger Active
          </div>
        }
      >
        <div style={{ display: "flex", gap: 36, width: "100%", height: 768 }}>
          {/* Left Column: 6 Trust & Security Principles (744px) */}
          <div
            style={{
              width: 744,
              height: 768,
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            {PRINCIPLES.map((p) => {
              const revealed = frame >= p.revealAt;
              const isHighlighted =
                (frame >= p.revealAt && frame <= p.activeEnd) ||
                (p.secondStart !== undefined &&
                  p.secondEnd !== undefined &&
                  frame >= p.secondStart &&
                  frame <= p.secondEnd);

              const enter = spring({
                frame,
                fps,
                delay: p.revealAt,
                config: { mass: 0.7, damping: 14, stiffness: 125 },
              });

              return (
                <div
                  key={p.num}
                  style={{
                    height: 116,
                    borderRadius: 16,
                    backgroundColor: isHighlighted ? p.bg : "#FFFFFF",
                    border: `2px solid ${
                      isHighlighted ? p.color : revealed ? "#CBD5E1" : "#E2E8F0"
                    }`,
                    boxShadow: isHighlighted
                      ? `0 12px 26px -8px ${p.color}38, 0 0 0 3px ${p.color}18`
                      : "0 4px 12px rgba(15, 23, 42, 0.04)",
                    padding: "14px 18px",
                    display: "flex",
                    alignItems: "center",
                    gap: 16,
                    opacity: revealed ? Math.max(0.25, enter) : 0.34,
                    transform: `translateX(${revealed ? (1 - enter) * -18 : 0}px) scale(${
                      isHighlighted ? 1.015 : 1
                    })`,
                  }}
                >
                  <div
                    style={{
                      width: 46,
                      height: 46,
                      borderRadius: 13,
                      backgroundColor: revealed ? p.color : "#E2E8F0",
                      color: revealed ? "#FFFFFF" : "#64748B",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: 18,
                      fontWeight: 800,
                      fontFamily: FONTS.heading,
                      flexShrink: 0,
                    }}
                  >
                    {p.num}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: 17,
                        fontWeight: 700,
                        color: "#0F172A",
                        fontFamily: FONTS.heading,
                        lineHeight: 1.2,
                      }}
                    >
                      {p.title}
                    </div>
                    <div
                      style={{
                        fontSize: 13.5,
                        color: "#475569",
                        marginTop: 4,
                        fontWeight: 500,
                        lineHeight: 1.35,
                      }}
                    >
                      {p.detail}
                    </div>
                  </div>
                  <div
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: 10,
                      backgroundColor: revealed ? `${p.color}18` : "#F1F5F9",
                      color: revealed ? p.color : "#94A3B8",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      flexShrink: 0,
                    }}
                  >
                    <Icon name={p.icon} size={18} />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Right Column: Trust & Audit Inspector (1004px) */}
          <div
            style={{
              flex: 1,
              height: 768,
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            {/* Top Row: Identity Redaction Shield + Approval Checkpoint */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, height: 196 }}>
              {/* Identity Redaction Shield */}
              <FadeIn delay={10} direction="up" distance={16} style={{ height: "100%" }}>
                <div
                  style={{
                    height: "100%",
                    borderRadius: 16,
                    backgroundColor: identityActive ? "#FEF2F2" : "#FFFFFF",
                    border: `2px solid ${identityActive ? "#DC2626" : "#E2E8F0"}`,
                    boxShadow: identityActive
                      ? "0 14px 30px -8px rgba(220, 38, 38, 0.25)"
                      : "0 6px 18px rgba(15, 23, 42, 0.05)",
                    padding: 18,
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                    <span
                      style={{
                        fontSize: 11.5,
                        fontWeight: 800,
                        color: "#DC2626",
                        backgroundColor: "#FEE2E2",
                        padding: "4px 10px",
                        borderRadius: 999,
                        letterSpacing: "0.05em",
                        fontFamily: FONTS.heading,
                      }}
                    >
                      IDENTITY REDACTION SHIELD
                    </span>
                    <Icon name="shield" size={20} color="#DC2626" />
                  </div>
                  <div
                    style={{
                      backgroundColor: "#0F172A",
                      color: "#FFFFFF",
                      borderRadius: 12,
                      padding: "11px 14px",
                      fontFamily: civicTypography.monoFont,
                      fontSize: 13.5,
                      fontWeight: 700,
                    }}
                  >
                    Reporter: ANON-7F3A
                    <div style={{ fontSize: 11.5, color: "#FCA5A5", fontWeight: 500, marginTop: 3 }}>
                      Real Identity Isolated in Vault
                    </div>
                  </div>
                  <div style={{ fontSize: 12.5, color: "#475569", fontWeight: 500 }}>
                    PII scrubbed before RAG embeddings; identity reveal requires Sensitive Cell justification.
                  </div>
                </div>
              </FadeIn>

              {/* Approval Checkpoint Card */}
              <FadeIn delay={18} direction="up" distance={16} style={{ height: "100%" }}>
                <div
                  style={{
                    height: "100%",
                    borderRadius: 16,
                    backgroundColor: approvalActive ? "#FFFBEB" : "#FFFFFF",
                    border: `2px solid ${
                      disputeActive ? "#16A34A" : approvalActive ? "#D97706" : "#E2E8F0"
                    }`,
                    boxShadow: approvalActive
                      ? "0 14px 30px -8px rgba(217, 119, 6, 0.25)"
                      : "0 6px 18px rgba(15, 23, 42, 0.05)",
                    padding: 18,
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                    <span
                      style={{
                        fontSize: 11.5,
                        fontWeight: 800,
                        color: "#B45309",
                        backgroundColor: "#FEF3C7",
                        padding: "4px 10px",
                        borderRadius: 999,
                        letterSpacing: "0.05em",
                        fontFamily: FONTS.heading,
                      }}
                    >
                      APPROVAL CHECKPOINT
                    </span>
                    <Icon name="eye" size={20} color="#D97706" />
                  </div>
                  <div>
                    <div style={{ fontSize: 16.5, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                      HIGH-Risk Gate · Human Required
                    </div>
                    <div style={{ fontSize: 12.5, color: "#475569", marginTop: 4 }}>
                      Locked from AI: <code style={{ fontFamily: civicTypography.monoFont }}>ticket.close(sensitive)</code>,{" "}
                      <code style={{ fontFamily: civicTypography.monoFont }}>identity.reveal</code>
                    </div>
                  </div>
                  <div
                    style={{
                      backgroundColor: disputeActive ? "#DCFCE7" : "#F8FAFC",
                      border: `1px solid ${disputeActive ? "#16A34A" : "#E2E8F0"}`,
                      borderRadius: 10,
                      padding: "7px 11px",
                      fontSize: 12,
                      fontWeight: 700,
                      color: disputeActive ? "#15803D" : "#475569",
                      fontFamily: civicTypography.monoFont,
                    }}
                  >
                    {disputeActive
                      ? "✓ Dispute Loop: REOPENED → Human Review (R-09)"
                      : "Rule R-01/R-04: Sensitive never auto-closed"}
                  </div>
                </div>
              </FadeIn>
            </div>

            {/* Middle Card: Append-Only Audit Log with Actor Badges */}
            <div
              style={{
                flex: 1,
                borderRadius: 18,
                backgroundColor: "#FFFFFF",
                border: `2px solid ${auditActive ? "#0D9488" : "#E2E8F0"}`,
                boxShadow: auditActive
                  ? "0 16px 36px -8px rgba(13, 148, 136, 0.22)"
                  : "0 8px 24px rgba(15, 23, 42, 0.05)",
                padding: 20,
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <div>
                  <div
                    style={{
                      fontSize: 12,
                      fontWeight: 800,
                      color: "#0D9488",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    Trust &amp; Audit Inspector
                  </div>
                  <h3
                    style={{
                      margin: "2px 0 0 0",
                      fontSize: 21,
                      fontWeight: 800,
                      color: "#0F172A",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    Append-Only Audit Log (Distinguishable Actors)
                  </h3>
                </div>
                <div style={{ display: "flex", gap: 6 }}>
                  {[
                    { label: "AI_SYSTEM", bg: "#DBEAFE", col: "#1D4ED8" },
                    { label: "HUMAN", bg: "#CCFBF1", col: "#0F766E" },
                    { label: "CITIZEN", bg: "#EDE9FE", col: "#6D28D9" },
                    { label: "DEPARTMENT", bg: "#DCFCE7", col: "#15803D" },
                  ].map((b) => (
                    <span
                      key={b.label}
                      style={{
                        fontSize: 10.5,
                        fontWeight: 800,
                        backgroundColor: b.bg,
                        color: b.col,
                        padding: "4px 8px",
                        borderRadius: 6,
                        fontFamily: civicTypography.monoFont,
                      }}
                    >
                      {b.label}
                    </span>
                  ))}
                </div>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 10 }}>
                {AUDIT_ENTRIES.map((ev) => {
                  const visible = frame >= ev.appearAt;
                  const evEnter = spring({
                    frame,
                    fps,
                    delay: ev.appearAt,
                    config: { mass: 0.7, damping: 14, stiffness: 130 },
                  });

                  return (
                    <div
                      key={ev.actor}
                      style={{
                        borderRadius: 12,
                        backgroundColor: "#F8FAFC",
                        border: `1.5px solid ${
                          ev.actor === "AI_SYSTEM" && auditActive ? "#2563EB" : "#E2E8F0"
                        }`,
                        padding: "11px 14px",
                        opacity: visible ? evEnter : 0.28,
                        transform: `translateY(${visible ? (1 - evEnter) * 10 : 0}px)`,
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <span
                            style={{
                              fontSize: 11,
                              fontWeight: 800,
                              backgroundColor: ev.actorBg,
                              color: ev.actorColor,
                              padding: "3px 9px",
                              borderRadius: 6,
                              fontFamily: civicTypography.monoFont,
                            }}
                          >
                            {ev.actor}
                          </span>
                          <span style={{ fontSize: 13.5, fontWeight: 700, color: "#0F172A" }}>
                            {ev.summary}
                          </span>
                        </div>
                        <span
                          style={{
                            fontSize: 11,
                            fontWeight: 600,
                            color: "#64748B",
                            fontFamily: civicTypography.monoFont,
                          }}
                        >
                          {ev.time}
                        </span>
                      </div>
                      <div
                        style={{
                          marginTop: 5,
                          fontSize: 11.5,
                          color: "#475569",
                          fontFamily: civicTypography.monoFont,
                        }}
                      >
                        {ev.meta}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Bottom Strip: Langfuse Trace Pill */}
            <div
              style={{
                height: 82,
                borderRadius: 16,
                backgroundColor: "#0F172A",
                border: `2px solid ${auditActive ? "#7C3AED" : "#334155"}`,
                padding: "0 22px",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                color: "#FFFFFF",
                boxShadow: "0 10px 26px rgba(15, 23, 42, 0.14)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    backgroundColor: "#34D399",
                  }}
                />
                <span
                  style={{
                    fontSize: 15,
                    fontWeight: 700,
                    fontFamily: civicTypography.monoFont,
                    color: "#FFFFFF",
                  }}
                >
                  Trace #TRC-892109 · Chain of Thought Verified
                </span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 700,
                    color: "#A78BFA",
                    backgroundColor: "#1E293B",
                    border: "1px solid #334155",
                    padding: "6px 12px",
                    borderRadius: 999,
                    fontFamily: civicTypography.monoFont,
                  }}
                >
                  Verified: false on AI Notes
                </span>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 700,
                    color: "#34D399",
                    backgroundColor: "#1E293B",
                    border: "1px solid #334155",
                    padding: "6px 12px",
                    borderRadius: 999,
                    fontFamily: civicTypography.monoFont,
                  }}
                >
                  Immutable Audit Linked
                </span>
              </div>
            </div>
          </div>
        </div>
      </SceneShell>
    </AbsoluteFill>
  );
};
