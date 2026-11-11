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
 * Panel 04E — Agent 6: Tool-Use & Action Execution (local 0 .. 566f = scene 2586 .. 3152f)
 */

const CONNECTED_ACTIONS = [
  { title: "Ticket Update", detail: "Status → ASSIGNED", at: 150, icon: "file-text" as const },
  { title: "Dept / Officer Assign", detail: "PWD · je.roads@college.edu", at: 185, icon: "users" as const },
  { title: "Work Order Created", detail: "WO-20261109-017", at: 225, icon: "wrench" as const },
  { title: "Signed HMAC Webhook", detail: "X-Signature: sha256=...", at: 262, icon: "shield" as const },
  { title: "External Dept Inbox", detail: "Webhook event delivered", at: 292, icon: "building" as const },
  { title: "Citizen Notification", detail: "In-App · Push · WhatsApp · Email", at: 320, icon: "mail" as const },
];

export const Panel04E_Action: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [554, 566], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const meta = AGENTS_META.agent6;
  const approvalFocused = frame >= 346 && frame < 410;
  const reliabilityFocused = frame >= 404;

  // Simulated webhook failure packet moving across Retry -> DLQ -> Audit Trace
  const retryStage =
    frame < 430 ? 0 : frame < 470 ? 1 : frame < 508 ? 2 : 3;

  const dlqEnter = spring({
    frame,
    fps,
    delay: 404,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "0.78fr 1.25fr 0.97fr",
        gap: 22,
        opacity: Math.min(fadeIn, fadeOut),
      }}
    >
      {/* COLUMN 1: Approved Decision -> Secure Tool Gateway */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #BBF7D0",
          borderRadius: 20,
          padding: 20,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          boxShadow: "0 10px 28px rgba(22, 163, 74, 0.08)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <Img src={staticFile(meta.badgeSvg)} style={{ width: 42, height: 42 }} />
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: meta.color, fontFamily: FONTS.heading }}>
              AGENT 6 · ACTION LAYER
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              Secure Tool Gateway
            </div>
          </div>
        </div>

        {/* Approved Decision Input Box */}
        <div
          style={{
            padding: 14,
            borderRadius: 14,
            background: "#EFF6FF",
            border: "1.5px solid #BFDBFE",
          }}
        >
          <div style={{ fontSize: 11.5, fontWeight: 800, color: "#1D4ED8" }}>INPUT: APPROVED DECISION</div>
          <div style={{ fontSize: 14.5, fontWeight: 700, color: "#0F172A", marginTop: 4 }}>
            Policy: AUTO_ROUTE / Officer Approved
          </div>
          <div style={{ fontSize: 12.5, color: "#475569", marginTop: 2 }}>
            Ticket GRV-20261109-0017 → Action Plan
          </div>
        </div>

        {/* Gateway Guardrails */}
        <div
          style={{
            padding: 16,
            borderRadius: 16,
            background: "#F0FDF4",
            border: "2px solid #16A34A",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Icon name="shield" size={18} color="#16A34A" />
            <span style={{ fontSize: 14.5, fontWeight: 800, color: "#14532D", fontFamily: FONTS.heading }}>
              SINGLE EXECUTION CHOKE POINT
            </span>
          </div>
          {[
            "Allowlisted Tool Registry (11 Tools)",
            "Strict Pydantic Schema Validation",
            "RBAC Actor & Permission Check",
            "3 Risk Tiers: LOW · MED · HIGH",
          ].map((rule) => (
            <div key={rule} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, fontWeight: 600, color: "#166534" }}>
              <Icon name="check" size={14} color="#16A34A" strokeWidth={2.5} />
              <span>{rule}</span>
            </div>
          ))}
        </div>

        <div
          style={{
            padding: "10px 14px",
            borderRadius: 12,
            background: "#F8FAFC",
            border: "1px solid #E2E8F0",
            fontSize: 12.5,
            fontWeight: 600,
            color: "#475569",
            textAlign: "center",
          }}
        >
          Transactional Outbox · Atomic DB Commit
        </div>
      </div>

      {/* COLUMN 2: 6 Connected Actions Fanning Out from Tool Gateway */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: frame >= 115 && frame < 346 ? "2px solid #16A34A" : "1.5px solid #E2E8F0",
          borderRadius: 20,
          padding: 20,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          boxShadow: "0 10px 28px rgba(15, 23, 42, 0.05)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#16A34A", fontFamily: FONTS.heading }}>
              CONTROLLED BACKEND ACTIONS
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              6 Connected Execution Outputs
            </div>
          </div>
          <span
            style={{
              padding: "4px 10px",
              borderRadius: 999,
              background: "#F0FDF4",
              border: "1px solid #BBF7D0",
              color: "#15803D",
              fontSize: 12,
              fontWeight: 700,
            }}
          >
            Idempotent
          </span>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, flex: 1, marginTop: 12, marginBottom: 12 }}>
          {CONNECTED_ACTIONS.map((act) => {
            const lit = frame >= act.at;
            return (
              <div
                key={act.title}
                style={{
                  padding: "14px 16px",
                  borderRadius: 14,
                  background: lit ? "#F0FDF4" : "#F8FAFC",
                  border: lit ? "1.5px solid #16A34A" : "1.5px solid #E2E8F0",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  boxShadow: lit ? "0 8px 18px -6px rgba(22, 163, 74, 0.22)" : "none",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <div
                    style={{
                      width: 34,
                      height: 34,
                      borderRadius: 10,
                      background: lit ? "#16A34A" : "#FFFFFF",
                      border: `1px solid ${lit ? "#16A34A" : "#CBD5E1"}`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    <Icon name={act.icon} size={17} color={lit ? "#FFFFFF" : "#64748B"} />
                  </div>
                  {lit && (
                    <span style={{ fontSize: 11, fontWeight: 800, color: "#15803D" }}>✓ EXECUTED</span>
                  )}
                </div>

                <div>
                  <div style={{ fontSize: 15.5, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                    {act.title}
                  </div>
                  <div
                    style={{
                      fontSize: 12,
                      fontWeight: 600,
                      color: lit ? "#166534" : "#64748B",
                      fontFamily: "'JetBrains Mono', monospace",
                      marginTop: 2,
                    }}
                  >
                    {act.detail}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div
          style={{
            padding: "10px 14px",
            borderRadius: 12,
            background: "#FFFBEB",
            border: "1px solid #FDE68A",
            color: "#92400E",
            fontSize: 12.5,
            fontWeight: 700,
            textAlign: "center",
          }}
        >
          External Dept Inbox receives signed webhook callbacks (not a separate user app)
        </div>
      </div>

      {/* COLUMN 3: High-Risk Approval Checkpoint + Failed Webhook -> Retry -> DLQ & Audit */}
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        {/* TOP: HIGH-Risk Approval Checkpoint (346f+) */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: approvalFocused ? "2.5px solid #D97706" : "1.5px solid #E2E8F0",
            borderRadius: 20,
            padding: 18,
            boxShadow: approvalFocused
              ? "0 14px 30px -8px rgba(217, 119, 6, 0.25)"
              : "0 6px 18px rgba(15, 23, 42, 0.04)",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, fontWeight: 800, color: "#B45309", fontFamily: FONTS.heading }}>
              HIGH-RISK APPROVAL CHECKPOINT
            </span>
            <span
              style={{
                padding: "3px 9px",
                borderRadius: 999,
                background: "#FEF2F2",
                border: "1px solid #FECACA",
                color: "#DC2626",
                fontSize: 11,
                fontWeight: 800,
              }}
            >
              HIGH TIER
            </span>
          </div>

          <div style={{ fontSize: 16, fontWeight: 700, color: "#0F172A" }}>
            High-Risk Actions Require Human Approval
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {["ticket.close", "identity.reveal", "incident.split"].map((tool) => (
              <span
                key={tool}
                style={{
                  padding: "5px 10px",
                  borderRadius: 8,
                  background: "#FFFBEB",
                  border: "1px solid #FCD34D",
                  color: "#92400E",
                  fontSize: 12,
                  fontWeight: 700,
                  fontFamily: "'JetBrains Mono', monospace",
                }}
              >
                ⏸ {tool}
              </span>
            ))}
          </div>

          <div style={{ fontSize: 12.5, color: "#475569" }}>
            Queued in Officer Command Center until explicitly approved with typed justification.
          </div>
        </div>

        {/* BOTTOM: Animated Failed Webhook -> Retry -> DLQ & Audit Trace (404f+) */}
        <div
          style={{
            flex: 1,
            backgroundColor: "#FFFFFF",
            border: reliabilityFocused ? "2px solid #2563EB" : "1.5px solid #E2E8F0",
            borderRadius: 20,
            padding: 18,
            boxShadow: reliabilityFocused
              ? "0 14px 30px -8px rgba(37, 99, 235, 0.18)"
              : "0 6px 18px rgba(15, 23, 42, 0.04)",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            opacity: reliabilityFocused ? 0.35 + dlqEnter * 0.65 : 0.45,
          }}
        >
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#2563EB", fontFamily: FONTS.heading }}>
              FAILURE HANDLING & AUDITABILITY
            </div>
            <div style={{ fontSize: 17, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading, marginTop: 2 }}>
              Retries, Deduplication & DLQ
            </div>
          </div>

          {/* Animated Inline Flow: [WEBHOOK FAIL] -> [RETRY + DEDUP] -> [DLQ PARKED] */}
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 34px 1fr 34px 1fr",
                alignItems: "center",
                gap: 0,
              }}
            >
              <div
                style={{
                  padding: "12px 8px",
                  borderRadius: 12,
                  background: retryStage >= 0 ? "#FEF2F2" : "#F8FAFC",
                  border: "1.5px solid #FCA5A5",
                  textAlign: "center",
                }}
              >
                <div style={{ fontSize: 11, fontWeight: 800, color: "#DC2626" }}>WEBHOOK FAIL</div>
                <div style={{ fontSize: 11.5, fontFamily: "'JetBrains Mono', monospace", color: "#7F1D1D", marginTop: 2 }}>
                  503 Timeout
                </div>
              </div>

              <svg width="34" height="36" viewBox="0 0 34 36">
                <FlowConnector
                  x1={2}
                  y1={18}
                  x2={31}
                  y2={18}
                  color="#D97706"
                  active={reliabilityFocused}
                  startFrame={410}
                  packetLoopFrames={34}
                  strokeWidth={2.5}
                />
              </svg>

              <div
                style={{
                  padding: "12px 8px",
                  borderRadius: 12,
                  background: retryStage >= 1 ? "#FFFBEB" : "#F8FAFC",
                  border: `1.5px solid ${retryStage >= 1 ? "#F59E0B" : "#CBD5E1"}`,
                  textAlign: "center",
                }}
              >
                <div style={{ fontSize: 11, fontWeight: 800, color: "#B45309" }}>RETRY + DEDUP</div>
                <div style={{ fontSize: 11.5, fontFamily: "'JetBrains Mono', monospace", color: "#78350F", marginTop: 2 }}>
                  Backoff 1/3..3/3
                </div>
              </div>

              <svg width="34" height="36" viewBox="0 0 34 36">
                <FlowConnector
                  x1={2}
                  y1={18}
                  x2={31}
                  y2={18}
                  color="#DC2626"
                  active={frame >= 460}
                  startFrame={460}
                  packetLoopFrames={34}
                  strokeWidth={2.5}
                />
              </svg>

              <div
                style={{
                  padding: "12px 8px",
                  borderRadius: 12,
                  background: retryStage >= 2 ? "#FEF2F2" : "#F8FAFC",
                  border: `1.5px solid ${retryStage >= 2 ? "#DC2626" : "#CBD5E1"}`,
                  textAlign: "center",
                }}
              >
                <div style={{ fontSize: 11, fontWeight: 800, color: "#B91C1C" }}>DLQ PARKED</div>
                <div style={{ fontSize: 11.5, fontFamily: "'JetBrains Mono', monospace", color: "#7F1D1D", marginTop: 2 }}>
                  Dead-Letter Queue
                </div>
              </div>
            </div>

            <div
              style={{
                padding: "8px 12px",
                borderRadius: 10,
                background: "#F8FAFC",
                border: "1px dashed #CBD5E1",
                fontSize: 11.5,
                color: "#475569",
                fontFamily: "'JetBrains Mono', monospace",
                display: "flex",
                justifyContent: "space-between",
              }}
            >
              <span>backoff: 2s → 4s → 8s</span>
              <span style={{ color: "#B91C1C", fontWeight: 700 }}>Admin Replay Alerted</span>
            </div>
          </div>

          {/* Append-Only Audit Trace Footer */}
          <div
            style={{
              padding: "11px 14px",
              borderRadius: 12,
              background: retryStage >= 3 ? "#EFF6FF" : "#F8FAFC",
              border: `1.5px solid ${retryStage >= 3 ? "#2563EB" : "#CBD5E1"}`,
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <div>
              <div style={{ fontSize: 12, fontWeight: 800, color: "#1E40AF" }}>
                APPEND-ONLY AUDIT TRACE
              </div>
              <div style={{ fontSize: 11.5, color: "#475569", fontFamily: "'JetBrains Mono', monospace" }}>
                actor=AI_SYSTEM · idemp_key · langfuse_trace
              </div>
            </div>
            <Icon name="check" size={18} color="#16A34A" strokeWidth={2.8} />
          </div>
        </div>
      </div>
    </div>
  );
};
