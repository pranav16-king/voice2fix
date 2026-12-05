import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  AmbientBackground,
  BrowserFrame,
  Icon,
  PhoneFrame,
} from "../components/appshot";
import { AgentBadge, FlowConnector, SceneShell } from "../components/swag";
import { appConfig } from "../app-config";
import { FONTS } from "../fonts";

/**
 * Scene 03 — Introducing Voice2Fix (0 .. 793 frames = 26.43s @ 30fps)
 *
 * Synced to `docs/cue-sheet.md` & `audio-data/timeline.json`:
 * -   0..328f: Minimal Voice2Fix logo reveal + Team Name + "In your language, on your phone." + transformation lockup
 * - 329..469f: Side-by-side TWO authorized applications (Citizen Mobile App + Officer Command Center) + External Dept Webhook Notice
 * - 470..793f: Secure FastAPI backend + 6 cooperating AgentBadge modules highlighted sequentially
 */

const PHASE_1_END = 329;
const PHASE_2_START = 329;
const PHASE_2_END = 470;
const PHASE_3_START = 470;
const SCENE_TOTAL_FRAMES = 793;

export const Scene03: React.FC = () => {
  const frame = useCurrentFrame();
  const { brand } = appConfig;

  const isPhase1 = frame < PHASE_1_END + 8;
  const isPhase2 = frame >= PHASE_2_START - 6 && frame < PHASE_2_END + 8;
  const isPhase3 = frame >= PHASE_3_START - 6;

  return (
    <AbsoluteFill style={{ backgroundColor: "#F8FAFC" }}>
      <AmbientBackground brand={brand} variant="light" />

      {/* Subtle SFX cues */}
      <Sequence from={14} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={329} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={371} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={411} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={470} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={745} durationInFrames={46} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      {/* PHASE 1: 0..329f — Refined Minimal Voice2Fix Logo & Ecosystem Reveal */}
      {isPhase1 && <Phase1LogoReveal />}

      {/* PHASE 2: 329..470f — Side-by-Side TWO Interfaces */}
      {isPhase2 && (
        <Sequence from={PHASE_2_START} durationInFrames={PHASE_2_END - PHASE_2_START + 10} layout="none">
          <Phase2TwoInterfaces />
        </Sequence>
      )}

      {/* PHASE 3: 470..793f — FastAPI Backend + 6 Cooperating Agents */}
      {isPhase3 && (
        <Sequence from={PHASE_3_START} durationInFrames={SCENE_TOTAL_FRAMES - PHASE_3_START} layout="none">
          <Phase3BackendAndAgents />
        </Sequence>
      )}
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Phase 1: Logo Reveal (0 .. 272f)                                           */
/* -------------------------------------------------------------------------- */
const Phase1LogoReveal: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const exitOpacity = interpolate(frame, [PHASE_1_END - 10, PHASE_1_END + 2], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const emblemEnter = spring({
    frame,
    fps,
    delay: 0,
    config: { mass: 0.75, damping: 14, stiffness: 120 },
  });

  const textEnter = spring({
    frame,
    fps,
    delay: 10,
    config: { mass: 0.8, damping: 15, stiffness: 115 },
  });

  const transformEnter = spring({
    frame,
    fps,
    delay: 180,
    config: { mass: 0.8, damping: 14, stiffness: 110 },
  });

  return (
    <AbsoluteFill
      style={{
        padding: "48px 80px 124px 80px",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        opacity: exitOpacity,
      }}
    >
      {/* Clean white showcase backdrop card */}
      <div
        style={{
          width: "100%",
          maxWidth: 1260,
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #E2E8F0",
          borderRadius: 32,
          padding: "54px 64px",
          boxShadow: "0 24px 64px -16px rgba(15, 23, 42, 0.08)",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
          gap: 24,
        }}
      >
        {/* Top pill */}
        <div
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 10,
            padding: "6px 16px",
            borderRadius: 999,
            backgroundColor: "#F5F3FF",
            border: "1px solid #DDD6FE",
            opacity: emblemEnter,
          }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: 999,
              backgroundColor: "#7C3AED",
            }}
          />
          <span
            style={{
              fontSize: 13,
              fontWeight: 700,
              letterSpacing: "0.08em",
              color: "#6D28D9",
              textTransform: "uppercase",
              fontFamily: FONTS.heading,
            }}
          >
            Civic-Tech Multi-Agent System · Voice-First Grievance Redressal
          </span>
        </div>

        {/* Voice2Fix Emblem + Display Wordmark Lockup */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 28,
            opacity: emblemEnter,
            transform: `scale(${0.92 + emblemEnter * 0.08})`,
          }}
        >
          <Img
            src={staticFile("assets/svg/voice2fix-logo-emblem.svg")}
            style={{ width: 96, height: 96 }}
          />
          <div style={{ textAlign: "left" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <span
                style={{
                  fontSize: 78,
                  fontWeight: 700,
                  lineHeight: 1,
                  color: "#0F172A",
                  fontFamily: FONTS.heading,
                  letterSpacing: "-0.03em",
                  whiteSpace: "nowrap",
                }}
              >
                Voice2Fix
              </span>
              <span
                style={{
                  padding: "6px 14px",
                  borderRadius: 10,
                  backgroundColor: "#F5F3FF",
                  border: "1px solid #DDD6FE",
                  fontSize: 14,
                  fontWeight: 600,
                  color: "#6D28D9",
                  fontFamily: FONTS.ui,
                  whiteSpace: "nowrap",
                }}
              >
                Team Name: <strong style={{ color: "#2E1065" }}>Voice2Fix</strong>
              </span>
            </div>
            <div
              style={{
                marginTop: 8,
                fontSize: 27,
                fontWeight: 700,
                color: "#7C3AED",
                fontFamily: FONTS.heading,
              }}
            >
              In your language, on your phone.
            </div>
            <div
              style={{
                marginTop: 4,
                fontSize: 19,
                fontWeight: 500,
                color: "#475569",
                fontFamily: FONTS.body,
              }}
            >
              Agentic AI for Intelligent Grievance Redressal
            </div>
          </div>
        </div>

        {/* Official Voice2Fix subtle divider */}
        <div
          style={{
            width: "100%",
            height: 1,
            background: "linear-gradient(90deg, transparent, #E2E8F0, transparent)",
            opacity: textEnter,
          }}
        />

        {/* Transformation Pill Bar synced to 180..320f */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 18,
            opacity: transformEnter,
            transform: `translateY(${(1 - transformEnter) * 16}px)`,
          }}
        >
          <div
            style={{
              padding: "14px 22px",
              borderRadius: 14,
              background: "#F8FAFC",
              border: "1.5px dashed #CBD5E1",
              color: "#64748B",
              fontSize: 17,
              fontWeight: 600,
              textDecoration: "line-through",
            }}
          >
            Traditional Submit-and-Wait Portal
          </div>

          <div
            style={{
              width: 40,
              height: 40,
              borderRadius: 999,
              background: "#EFF6FF",
              border: "1.5px solid #BFDBFE",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
          >
            <Icon name="arrow-right" size={20} color="#2563EB" />
          </div>

          <div style={{ display: "flex", gap: 12 }}>
            {[
              { label: "Intelligent", color: "#7C3AED", bg: "#F5F3FF", border: "#DDD6FE", at: 240 },
              { label: "Proactive", color: "#2563EB", bg: "#EFF6FF", border: "#BFDBFE", at: 262 },
              { label: "Accountable", color: "#16A34A", bg: "#F0FDF4", border: "#BBF7D0", at: 284 },
            ].map((pill) => {
              const lit = frame >= pill.at;
              return (
                <div
                  key={pill.label}
                  style={{
                    padding: "14px 24px",
                    borderRadius: 14,
                    background: lit ? pill.bg : "#FFFFFF",
                    border: `2px solid ${lit ? pill.color : "#E2E8F0"}`,
                    color: lit ? pill.color : "#334155",
                    fontSize: 18,
                    fontWeight: 700,
                    fontFamily: FONTS.heading,
                    boxShadow: lit ? `0 10px 22px -8px ${pill.color}33` : "none",
                  }}
                >
                  {pill.label}
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Phase 2: Two Authorized Interfaces Side by Side (local 0 = global 329f)    */
/* -------------------------------------------------------------------------- */
const Phase2TwoInterfaces: React.FC = () => {
  const frame = useCurrentFrame(); // 0 .. 141 (329 .. 470)
  const { fps } = useVideoConfig();

  const enterOpacity = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const exitOpacity = interpolate(frame, [131, 141], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const phoneActive = frame >= 42;
  const browserActive = frame >= 82;
  const noticeEnter = spring({
    frame,
    fps,
    delay: 24,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <div style={{ position: "absolute", inset: 0, opacity: Math.min(enterOpacity, exitOpacity) }}>
      <SceneShell
        immediate
        eyebrow="SYSTEM SCOPE · TWO INTERFACES"
        eyebrowColor="#7C3AED"
        title="Two Dedicated Applications, One Unified Ecosystem"
        subtitle="Designed cleanly for citizens on mobile and officers in a desktop workspace."
        rightBadge={
          <div
            style={{
              padding: "8px 14px",
              borderRadius: 12,
              backgroundColor: "#F5F3FF",
              border: "1px solid #DDD6FE",
              color: "#6D28D9",
              fontSize: 13,
              fontWeight: 700,
              fontFamily: FONTS.ui,
            }}
          >
            Strictly 2 User Apps
          </div>
        }
      >
        <div
          style={{
            height: "100%",
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            gap: 16,
          }}
        >
          {/* Main Side-by-Side Workspace */}
          <div
            style={{
              flex: 1,
              minHeight: 0,
              display: "grid",
              gridTemplateColumns: "0.95fr 1.25fr",
              gap: 28,
              alignItems: "center",
            }}
          >
            {/* LEFT: 1. Citizen Mobile Application */}
            <div
              style={{
                height: "100%",
                backgroundColor: "#FFFFFF",
                border: phoneActive ? "2px solid #7C3AED" : "1.5px solid #E2E8F0",
                borderRadius: 22,
                padding: "20px 24px",
                boxShadow: phoneActive
                  ? "0 18px 40px -12px rgba(124, 58, 237, 0.18)"
                  : "0 8px 24px rgba(15, 23, 42, 0.05)",
                display: "flex",
                alignItems: "center",
                gap: 22,
              }}
            >
              {/* Compact scaled PhoneFrame */}
              <div
                style={{
                  width: 266,
                  height: 552,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  flexShrink: 0,
                }}
              >
                <PhoneFrame device="iphone-15" delay={0} scale={0.66} screenBackground="#F8FAFC">
                  <div style={{ padding: "50px 18px 18px 18px", height: "100%", display: "flex", flexDirection: "column", gap: 12 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <div style={{ fontSize: 12, color: "#64748B", fontWeight: 600 }}>Namaskar, Pranav</div>
                        <div style={{ fontSize: 18, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                          Citizen Portal
                        </div>
                      </div>
                      <span
                        style={{
                          padding: "4px 8px",
                          borderRadius: 999,
                          background: "#ECFDF5",
                          color: "#065F46",
                          fontSize: 10,
                          fontWeight: 700,
                        }}
                      >
                        ● 6 Agents Ready
                      </span>
                    </div>

                    {/* Violet Intake Card */}
                    <div
                      style={{
                        borderRadius: 16,
                        padding: 16,
                        background: "linear-gradient(135deg, #7C3AED 0%, #2563EB 100%)",
                        color: "#FFFFFF",
                      }}
                    >
                      <div style={{ fontSize: 10, fontWeight: 700, letterSpacing: "0.06em", opacity: 0.9 }}>
                        VOICE & TEXT INTAKE
                      </div>
                      <div style={{ fontSize: 18, fontWeight: 700, marginTop: 4 }}>Report a Grievance</div>
                      <div style={{ fontSize: 12, opacity: 0.92, marginTop: 4 }}>
                        मराठी · हिंदी · English
                      </div>
                      <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
                        <span style={{ padding: "6px 12px", borderRadius: 999, background: "#FFFFFF", color: "#6D28D9", fontSize: 11, fontWeight: 700 }}>
                          🎙 Voice Note
                        </span>
                        <span style={{ padding: "6px 12px", borderRadius: 999, background: "rgba(255,255,255,0.2)", color: "#FFFFFF", fontSize: 11, fontWeight: 700 }}>
                          📷 Photo
                        </span>
                      </div>
                    </div>

                    {/* Draft Confirmation Card Preview */}
                    <div
                      style={{
                        padding: 12,
                        borderRadius: 14,
                        background: "#FFFFFF",
                        border: "1.5px solid #DDD6FE",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, fontWeight: 700, color: "#6D28D9" }}>
                        <span>DRAFT GATE</span>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace" }}>DRF-...-0042</span>
                      </div>
                      <div style={{ fontSize: 13, fontWeight: 700, color: "#0F172A", marginTop: 4 }}>
                        Roads · Station Road
                      </div>
                      <div style={{ display: "flex", gap: 6, marginTop: 8 }}>
                        <span style={{ flex: 1, textAlign: "center", padding: "6px 0", borderRadius: 8, background: "#7C3AED", color: "#FFFFFF", fontSize: 11, fontWeight: 700 }}>
                          Confirm
                        </span>
                        <span style={{ padding: "6px 10px", borderRadius: 8, background: "#F1F5F9", color: "#475569", fontSize: 11, fontWeight: 700 }}>
                          Edit
                        </span>
                      </div>
                    </div>

                    {/* Live Ticket Card */}
                    <div
                      style={{
                        padding: 12,
                        borderRadius: 14,
                        background: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        marginTop: "auto",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 11, fontWeight: 700, color: "#0F172A" }}>
                          #GRV-20261109-0017
                        </span>
                        <span style={{ padding: "2px 8px", borderRadius: 999, background: "#DCFCE7", color: "#15803D", fontSize: 10, fontWeight: 700 }}>
                          Tracked
                        </span>
                      </div>
                      <div style={{ fontSize: 12, color: "#475569", marginTop: 4 }}>
                        Confirm or Dispute Resolution
                      </div>
                    </div>
                  </div>
                </PhoneFrame>
              </div>

              {/* Citizen App Feature Summary */}
              <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 12 }}>
                <span
                  style={{
                    alignSelf: "flex-start",
                    padding: "4px 10px",
                    borderRadius: 8,
                    background: "#F5F3FF",
                    color: "#7C3AED",
                    fontSize: 12,
                    fontWeight: 700,
                    fontFamily: FONTS.heading,
                  }}
                >
                  INTERFACE 01
                </span>
                <h3 style={{ margin: 0, fontSize: 25, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                  Citizen Mobile Application
                </h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 4 }}>
                  {[
                    "Voice & text in Marathi, Hindi & English",
                    "Review & explicitly confirm drafts",
                    "Attach photo evidence securely",
                    "Track individual ticket timelines",
                    "Confirm or dispute resolutions",
                  ].map((feat) => (
                    <div key={feat} style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <div
                        style={{
                          width: 22,
                          height: 22,
                          borderRadius: 999,
                          background: "#F5F3FF",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          flexShrink: 0,
                        }}
                      >
                        <Icon name="check" size={13} color="#7C3AED" strokeWidth={2.5} />
                      </div>
                      <span style={{ fontSize: 15, fontWeight: 500, color: "#334155" }}>{feat}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* RIGHT: 2. Officer Command Center Web Application */}
            <div
              style={{
                height: "100%",
                backgroundColor: "#FFFFFF",
                border: browserActive ? "2px solid #2563EB" : "1.5px solid #E2E8F0",
                borderRadius: 22,
                padding: "20px 24px",
                boxShadow: browserActive
                  ? "0 18px 40px -12px rgba(37, 99, 235, 0.18)"
                  : "0 8px 24px rgba(15, 23, 42, 0.05)",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                gap: 14,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <span
                    style={{
                      padding: "4px 10px",
                      borderRadius: 8,
                      background: "#EFF6FF",
                      color: "#2563EB",
                      fontSize: 12,
                      fontWeight: 700,
                      fontFamily: FONTS.heading,
                    }}
                  >
                    INTERFACE 02
                  </span>
                  <h3 style={{ margin: "6px 0 0 0", fontSize: 25, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                    Officer Command Center Web Application
                  </h3>
                </div>
                <span
                  style={{
                    padding: "5px 12px",
                    borderRadius: 999,
                    background: "#F1F5F9",
                    color: "#334155",
                    fontSize: 12,
                    fontWeight: 600,
                  }}
                >
                  Includes Role-Gated Admin Controls
                </span>
              </div>

              <BrowserFrame url="voice2fix.civic.gov.in/command-center" delay={0} width={890} height={310}>
                <div style={{ padding: 18, height: "100%", background: "#F8FAFC", display: "flex", flexDirection: "column", gap: 12 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 10 }}>
                    {[
                      { label: "Review Queue", val: "Evidence & Policy", color: "#2563EB" },
                      { label: "Duplicate Groups", val: "Incident Clusters", color: "#4F46E5" },
                      { label: "High-Risk Gates", val: "Human Approvals", color: "#DC2626" },
                      { label: "SLA Radar", val: "Pre-Breach Alerts", color: "#D97706" },
                    ].map((tile) => (
                      <div
                        key={tile.label}
                        style={{
                          padding: "12px 14px",
                          borderRadius: 12,
                          background: "#FFFFFF",
                          border: "1px solid #E2E8F0",
                        }}
                      >
                        <div style={{ fontSize: 11, fontWeight: 700, color: tile.color, textTransform: "uppercase" }}>
                          {tile.label}
                        </div>
                        <div style={{ fontSize: 14, fontWeight: 700, color: "#0F172A", marginTop: 4 }}>
                          {tile.val}
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Mock Table Strip */}
                  <div
                    style={{
                      flex: 1,
                      background: "#FFFFFF",
                      border: "1px solid #E2E8F0",
                      borderRadius: 12,
                      padding: 12,
                      display: "flex",
                      flexDirection: "column",
                      gap: 8,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, fontWeight: 700, color: "#64748B", borderBottom: "1px solid #F1F5F9", paddingBottom: 6 }}>
                      <span>TICKET & EVIDENCE</span>
                      <span>POLICY PATH</span>
                      <span>AUDIT ACTOR</span>
                      <span>EXECUTION</span>
                    </div>
                    {[
                      { id: "GRV-20261109-0017", path: "AUTO_ROUTE · PWD", actor: "AI_SYSTEM (0.94)", state: "Work Order Dispatched", pColor: "#2563EB" },
                      { id: "GRV-20261109-0023", path: "HUMAN_REVIEW_RESTRICTED", actor: "SENSITIVE CELL", state: "Identity Masked (ANON)", pColor: "#DC2626" },
                    ].map((row) => (
                      <div key={row.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 12, padding: "6px 0" }}>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, color: "#0F172A" }}>{row.id}</span>
                        <span style={{ padding: "3px 8px", borderRadius: 6, background: `${row.pColor}15`, color: row.pColor, fontWeight: 700, fontSize: 11 }}>{row.path}</span>
                        <span style={{ fontFamily: "'JetBrains Mono', monospace", color: "#475569", fontSize: 11 }}>{row.actor}</span>
                        <span style={{ color: "#16A34A", fontWeight: 700 }}>{row.state}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </BrowserFrame>

              {/* Command Center Feature Chips */}
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {[
                  "Review grievances",
                  "Examine AI evidence & decisions",
                  "Manage duplicate incidents",
                  "Approve restricted / high-risk actions",
                  "Monitor SLA risks",
                  "Track audit logs & execution",
                ].map((tag) => (
                  <span
                    key={tag}
                    style={{
                      padding: "6px 12px",
                      borderRadius: 999,
                      background: "#EFF6FF",
                      border: "1px solid #BFDBFE",
                      color: "#1E40AF",
                      fontSize: 13,
                      fontWeight: 600,
                    }}
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Mandatory External Department Clarification Pill */}
          <div
            style={{
              alignSelf: "center",
              padding: "11px 24px",
              borderRadius: 999,
              backgroundColor: "#FFFBEB",
              border: "1.5px solid #FCD34D",
              display: "flex",
              alignItems: "center",
              gap: 10,
              boxShadow: "0 6px 18px rgba(217, 119, 6, 0.12)",
              opacity: noticeEnter,
              transform: `translateY(${(1 - noticeEnter) * 10}px)`,
            }}
          >
            <Icon name="zap" size={18} color="#D97706" />
            <span style={{ fontSize: 15, fontWeight: 700, color: "#92400E", fontFamily: FONTS.ui }}>
              External Departments: Webhook & Integration Recipients Only (Not a 3rd App)
            </span>
          </div>
        </div>
      </SceneShell>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Phase 3: Secure FastAPI Backend + 6 Cooperating Agents (local 0 = 398f)    */
/* -------------------------------------------------------------------------- */
/* Orthogonal routed connector for bottom-row agents without crossing top-row cards */
const OrthogonalConnector: React.FC<{
  points: [number, number][];
  color: string;
  startFrame: number;
  loopFrames?: number;
}> = ({ points, color, startFrame, loopFrames = 56 }) => {
  const frame = useCurrentFrame();
  const drawProgress = interpolate(frame, [startFrame, startFrame + 18], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Compute segment lengths to smoothly animate glowing packet along full path
  const segLengths: number[] = [];
  let totalLen = 0;
  for (let i = 0; i < points.length - 1; i++) {
    const dx = points[i + 1][0] - points[i][0];
    const dy = points[i + 1][1] - points[i][1];
    const len = Math.sqrt(dx * dx + dy * dy);
    segLengths.push(len);
    totalLen += len;
  }

  const targetDist = (((frame - startFrame) % loopFrames) + loopFrames) % loopFrames / loopFrames * totalLen;
  let px = points[0][0];
  let py = points[0][1];
  let acc = 0;
  for (let i = 0; i < segLengths.length; i++) {
    const segLen = segLengths[i];
    if (acc + segLen >= targetDist || i === segLengths.length - 1) {
      const localT = segLen > 0 ? Math.min(1, Math.max(0, (targetDist - acc) / segLen)) : 0;
      px = points[i][0] + (points[i + 1][0] - points[i][0]) * localT;
      py = points[i][1] + (points[i + 1][1] - points[i][1]) * localT;
      break;
    }
    acc += segLen;
  }

  const d = points
    .map((pt, idx) => `${idx === 0 ? "M" : "L"} ${pt[0]} ${pt[1]}`)
    .join(" ");
  const last = points[points.length - 1];
  const prev = points[points.length - 2];
  const angle = (Math.atan2(last[1] - prev[1], last[0] - prev[0]) * 180) / Math.PI;

  return (
    <g opacity={drawProgress}>
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={2.5}
        strokeDasharray="7 5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {drawProgress > 0.85 && (
        <polygon
          points="-9,-5.5 0,0 -9,5.5"
          fill={color}
          transform={`translate(${last[0]}, ${last[1]}) rotate(${angle})`}
        />
      )}
      {drawProgress > 0.9 && frame >= startFrame && (
        <circle cx={px} cy={py} r={5} fill={color} stroke="#FFFFFF" strokeWidth={2} />
      )}
    </g>
  );
};

const Phase3BackendAndAgents: React.FC = () => {
  const frame = useCurrentFrame(); // 0 .. 323 (398 .. 721)
  const { fps } = useVideoConfig();

  const enterOpacity = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Narration timing relative to 398f:
  // ~105..145f ("understand complaints") -> Agent 1
  // ~145..182f ("retrieve evidence") -> Agent 3
  // ~182..215f ("identify related incidents") -> Agent 4
  // ~215..245f ("enforce policy") -> Agent 2
  // ~245..272f ("anticipate delays") -> Agent 5
  // ~272..323f ("execute approved actions") -> Agent 6
  const activeAgent1 = frame >= 98 && frame < 145;
  const activeAgent3 = frame >= 140 && frame < 182;
  const activeAgent4 = frame >= 178 && frame < 215;
  const activeAgent2 = frame >= 210 && frame < 245;
  const activeAgent5 = frame >= 240 && frame < 275;
  const activeAgent6 = frame >= 270;
  const allLit = frame >= 302;

  const backendEnter = spring({
    frame,
    fps,
    delay: 14,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <div style={{ position: "absolute", inset: 0, opacity: enterOpacity }}>
      <SceneShell
        immediate
        eyebrow="COOPERATING MULTI-AGENT CORE"
        eyebrowColor="#2563EB"
        title="Six Specialized AI Agents Behind a Secure Backend"
        subtitle="Both user interfaces communicate through controlled API contracts — never directly with agents or DB."
        rightBadge={
          <div
            style={{
              padding: "8px 14px",
              borderRadius: 12,
              backgroundColor: "#EFF6FF",
              border: "1px solid #BFDBFE",
              color: "#1D4ED8",
              fontSize: 13,
              fontWeight: 700,
              fontFamily: FONTS.ui,
            }}
          >
            FastAPI · JWT + RBAC
          </div>
        }
      >
        <div
          style={{
            position: "relative",
            width: "100%",
            height: "100%",
          }}
        >
          {/* SVG Animated Flow Connectors connecting Apps -> FastAPI -> 6 Agents */}
          <svg
            width="1784"
            height="760"
            viewBox="0 0 1784 760"
            style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 1 }}
          >
            {/* Citizen App (center x=450, bottom=98) -> FastAPI (top=198) */}
            <FlowConnector x1={450} y1={98} x2={690} y2={196} color="#7C3AED" active startFrame={16} packetLoopFrames={44} strokeWidth={3} />
            {/* Officer Command Center (center x=1334, bottom=98) -> FastAPI (top=198) */}
            <FlowConnector x1={1334} y1={98} x2={1094} y2={196} color="#2563EB" active startFrame={22} packetLoopFrames={44} strokeWidth={3} />

            {/* FastAPI (bottom=290) -> Top Row Agents (top=398, centers x=316, 892, 1468) */}
            <FlowConnector x1={460} y1={290} x2={316} y2={394} color="#7C3AED" active startFrame={38} packetLoopFrames={48} strokeWidth={2.8} />
            <FlowConnector x1={892} y1={290} x2={892} y2={394} color="#0D9488" active startFrame={44} packetLoopFrames={48} strokeWidth={2.8} />
            <FlowConnector x1={1324} y1={290} x2={1468} y2={394} color="#4F46E5" active startFrame={50} packetLoopFrames={48} strokeWidth={2.8} />

            {/* FastAPI (bottom=290) -> Bottom Row Agents (top=548) via orthogonal gutter channels */}
            <OrthogonalConnector
              points={[
                [604, 290],
                [604, 520],
                [316, 520],
                [316, 544],
              ]}
              color="#2563EB"
              startFrame={56}
              loopFrames={56}
            />
            <OrthogonalConnector
              points={[
                [1180, 290],
                [1180, 520],
                [892, 520],
                [892, 544],
              ]}
              color="#D97706"
              startFrame={62}
              loopFrames={56}
            />
            <OrthogonalConnector
              points={[
                [1580, 290],
                [1580, 336],
                [1762, 336],
                [1762, 520],
                [1468, 520],
                [1468, 544],
              ]}
              color="#16A34A"
              startFrame={68}
              loopFrames={60}
            />
          </svg>

          {/* TIER 1: The Two Authorized Applications */}
          <div
            style={{
              position: "absolute",
              top: 12,
              left: 140,
              right: 140,
              height: 86,
              zIndex: 2,
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: 264,
            }}
          >
            <div
              style={{
                padding: "16px 24px",
                borderRadius: 18,
                background: "#FFFFFF",
                border: "2px solid #DDD6FE",
                boxShadow: "0 8px 22px rgba(124, 58, 237, 0.08)",
                display: "flex",
                alignItems: "center",
                gap: 14,
              }}
            >
              <div style={{ width: 46, height: 46, borderRadius: 12, background: "#F5F3FF", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <Icon name="smartphone" size={22} color="#7C3AED" />
              </div>
              <div>
                <div style={{ fontSize: 19, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                  1. Citizen Mobile Application
                </div>
                <div style={{ fontSize: 13.5, color: "#475569" }}>Voice / Text Intake · Draft Gate · Track & Dispute</div>
              </div>
            </div>

            <div
              style={{
                padding: "16px 24px",
                borderRadius: 18,
                background: "#FFFFFF",
                border: "2px solid #BFDBFE",
                boxShadow: "0 8px 22px rgba(37, 99, 235, 0.08)",
                display: "flex",
                alignItems: "center",
                gap: 14,
              }}
            >
              <div style={{ width: 46, height: 46, borderRadius: 12, background: "#EFF6FF", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <Icon name="layers" size={22} color="#2563EB" />
              </div>
              <div>
                <div style={{ fontSize: 19, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                  2. Officer Command Center Web App
                </div>
                <div style={{ fontSize: 13.5, color: "#475569" }}>Evidence Review · Approvals · SLA Radar · Webhook Inbox</div>
              </div>
            </div>
          </div>

          {/* TIER 2: Secure FastAPI Backend Bridge */}
          <div
            style={{
              position: "absolute",
              top: 198,
              left: 140,
              right: 140,
              height: 92,
              zIndex: 3,
              padding: "16px 32px",
              borderRadius: 20,
              background: "#FFFFFF",
              border: "2px solid #2563EB",
              boxShadow: "0 16px 36px -10px rgba(37, 99, 235, 0.18)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              opacity: backendEnter,
              transform: `scale(${0.95 + backendEnter * 0.05})`,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <div
                style={{
                  width: 48,
                  height: 48,
                  borderRadius: 14,
                  background: "#2563EB",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <Icon name="shield" size={24} color="#FFFFFF" />
              </div>
              <div>
                <div style={{ fontSize: 22, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                  Secure FastAPI Backend & Orchestrator
                </div>
                <div style={{ fontSize: 14, color: "#475569" }}>
                  JWT Auth · Role-Based Access Control (RBAC) · Controlled Tool & API Contracts
                </div>
              </div>
            </div>
            <div style={{ display: "flex", gap: 10 }}>
              {["PostgreSQL 16", "Qdrant / pgvector", "Langfuse Traces"].map((tech) => (
                <span
                  key={tech}
                  style={{
                    padding: "6px 12px",
                    borderRadius: 10,
                    background: "#F8FAFC",
                    border: "1px solid #CBD5E1",
                    fontSize: 12.5,
                    fontWeight: 700,
                    color: "#334155",
                    fontFamily: "'JetBrains Mono', monospace",
                  }}
                >
                  {tech}
                </span>
              ))}
            </div>
          </div>

          {/* TIER 3: The 6 Cooperating Specialized Agents (Exact Two Rows for Clean Routing) */}
          <div
            style={{
              position: "absolute",
              top: 398,
              left: 44,
              right: 44,
              zIndex: 2,
              display: "grid",
              gridTemplateColumns: "repeat(3, 1fr)",
              gap: 32,
            }}
          >
            <AgentBadge agentId="agent1" active={activeAgent1 || allLit} delay={36} />
            <AgentBadge agentId="agent3" active={activeAgent3 || allLit} delay={44} />
            <AgentBadge agentId="agent4" active={activeAgent4 || allLit} delay={52} />
          </div>
          <div
            style={{
              position: "absolute",
              top: 548,
              left: 44,
              right: 44,
              zIndex: 2,
              display: "grid",
              gridTemplateColumns: "repeat(3, 1fr)",
              gap: 32,
            }}
          >
            <AgentBadge agentId="agent2" active={activeAgent2 || allLit} delay={60} />
            <AgentBadge agentId="agent5" active={activeAgent5 || allLit} delay={68} />
            <AgentBadge agentId="agent6" active={activeAgent6 || allLit} delay={76} />
          </div>
        </div>
      </SceneShell>
    </div>
  );
};
