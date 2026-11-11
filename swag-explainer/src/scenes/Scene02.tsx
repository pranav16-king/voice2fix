import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { AmbientBackground, Icon } from "../components/appshot";
import { FlowConnector, SceneShell } from "../components/swag";
import { appConfig } from "../app-config";
import { FONTS } from "../fonts";

/**
 * Scene 02 — Paradigm Shift (0 .. 533 frames = 17.77s @ 30fps)
 *
 * Synced to `docs/cue-sheet.md`:
 * - 12..318f: Fragmented processes (info hard to structure, knowledge not reused, repeated complaints uncoordinated, delays not anticipated)
 * - 322..513f: Connected system uniting citizens, evidence, policies, officers, departments, and accountability
 */

const LEFT_STEPS = [
  { num: 1, title: "Citizen fills rigid form", tag: "Hard to structure", syncStart: 78, syncEnd: 132 },
  { num: 2, title: "Manually chooses category", tag: "Guesswork", syncStart: 78, syncEnd: 132 },
  { num: 3, title: "Enters generic queue", tag: "No institutional memory", syncStart: 132, syncEnd: 198 },
  { num: 4, title: "Officer manually identifies dept", tag: "Knowledge not reused", syncStart: 132, syncEnd: 198 },
  { num: 5, title: "Similar complaints disconnected", tag: "Uncoordinated repeats", syncStart: 198, syncEnd: 256 },
  { num: 6, title: "Delay noticed late", tag: "Unanticipated breaches", syncStart: 256, syncEnd: 318 },
  { num: 7, title: "Limited citizen feedback", tag: "Low visibility", syncStart: 256, syncEnd: 318 },
];

const RIGHT_STEPS = [
  { num: 1, title: "Conversational reporting", sub: "Voice & text · MR / HI / EN", color: "#7C3AED", bg: "#F5F3FF" },
  { num: 2, title: "Validated category suggestions", sub: "Category Master source of truth", color: "#2563EB", bg: "#EFF6FF" },
  { num: 3, title: "Evidence-based decisions", sub: "RAG precedents + policy rules", color: "#0D9488", bg: "#F0FDFA" },
  { num: 4, title: "Incident-level grouping without losing tickets", sub: "Individual IDs & timelines kept", color: "#4F46E5", bg: "#EEF2FF" },
  { num: 5, title: "Proactive SLA monitoring", sub: "Pre-breach risk radar & alerts", color: "#D97706", bg: "#FFFBEB" },
  { num: 6, title: "Traceable execution", sub: "Tool Gateway, Outbox & Audit", color: "#16A34A", bg: "#F0FDF4" },
  { num: 7, title: "Citizen confirmation or dispute", sub: "Verifiable closed-loop redressal", color: "#0D9488", bg: "#F0FDFA" },
];

export const Scene02: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const isRightActive = frame >= 322;
  const rightGlow = interpolate(frame, [320, 342], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const shiftBadgeProgress = spring({
    frame,
    fps,
    delay: 322,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <AbsoluteFill style={{ backgroundColor: "#F8FAFC" }}>
      <AmbientBackground brand={appConfig.brand} variant="light" />

      {/* Sound cues */}
      <Sequence from={320} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.26} />
      </Sequence>
      <Sequence from={340} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={480} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.25} />
      </Sequence>

      <SceneShell
        immediate
        eyebrow="PARADIGM SHIFT"
        eyebrowColor={isRightActive ? "#16A34A" : "#D97706"}
        title="From Fragmented Queues to One Continuous Workflow"
        subtitle="Why isolated grievance steps stall — and how a connected agentic architecture resolves them."
        rightBadge={
          <div
            style={{
              padding: "8px 14px",
              borderRadius: 12,
              backgroundColor: isRightActive ? "#F0FDF4" : "#FFFBEB",
              border: `1px solid ${isRightActive ? "#BBF7D0" : "#FDE68A"}`,
              color: isRightActive ? "#15803D" : "#B45309",
              fontSize: 13,
              fontWeight: 700,
              fontFamily: FONTS.ui,
            }}
          >
            {isRightActive ? "Connected Agentic Architecture" : "Diagnosing Fragmentation"}
          </div>
        }
      >
        <div
          style={{
            height: "100%",
            display: "grid",
            gridTemplateColumns: "1fr 64px 1fr",
            gap: 0,
            alignItems: "stretch",
          }}
        >
          {/* LEFT PANEL: Traditional Workflow (Fragmented) */}
          <div
            style={{
              backgroundColor: "#FFFFFF",
              border: "1.5px solid #E2E8F0",
              borderRadius: 22,
              padding: "16px 22px",
              display: "flex",
              flexDirection: "column",
              boxShadow: "0 10px 30px rgba(15, 23, 42, 0.05)",
              opacity: isRightActive ? 0.72 : 1,
            }}
          >
            {/* Header */}
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                paddingBottom: 10,
                borderBottom: "1px solid #F1F5F9",
                marginBottom: 10,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <div
                  style={{
                    width: 36,
                    height: 36,
                    borderRadius: 10,
                    background: "#FEF2F2",
                    border: "1px solid #FECACA",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <Icon name="x" size={18} color="#DC2626" />
                </div>
                <div>
                  <div
                    style={{
                      fontSize: 21,
                      fontWeight: 700,
                      color: "#0F172A",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    Traditional Workflow
                  </div>
                  <div style={{ fontSize: 13, color: "#64748B" }}>
                    Disconnected manual steps & information silos
                  </div>
                </div>
              </div>
              <span
                style={{
                  padding: "4px 10px",
                  borderRadius: 999,
                  background: "#FEF2F2",
                  border: "1px solid #FECACA",
                  color: "#DC2626",
                  fontSize: 12,
                  fontWeight: 700,
                }}
              >
                Fragmented
              </span>
            </div>

            {/* 7 Disconnected Nodes + Dashed SVG Breaks */}
            <div style={{ position: "relative", flex: 1 }}>
              <svg
                width="48"
                height="506"
                style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none" }}
              >
                {LEFT_STEPS.slice(0, -1).map((step, i) => {
                  const y1 = 32 + i * 73 + 17;
                  const y2 = 32 + (i + 1) * 73 - 17;
                  const midY = (y1 + y2) / 2;
                  return (
                    <g key={step.num}>
                      <line
                        x1={22}
                        y1={y1}
                        x2={22}
                        y2={midY - 6}
                        stroke="#DC2626"
                        strokeOpacity={0.45}
                        strokeWidth={2}
                        strokeDasharray="4 4"
                      />
                      <line
                        x1={22}
                        y1={midY + 6}
                        x2={22}
                        y2={y2}
                        stroke="#94A3B8"
                        strokeOpacity={0.55}
                        strokeWidth={2}
                        strokeDasharray="4 4"
                      />
                      <circle cx={22} cy={midY} r={6} fill="#FEF2F2" stroke="#FCA5A5" strokeWidth={1.2} />
                      <line x1={19.5} y1={midY - 2.5} x2={24.5} y2={midY + 2.5} stroke="#DC2626" strokeWidth={1.5} />
                      <line x1={24.5} y1={midY - 2.5} x2={19.5} y2={midY + 2.5} stroke="#DC2626" strokeWidth={1.5} />
                    </g>
                  );
                })}
              </svg>

              {LEFT_STEPS.map((step, i) => {
                const enter = spring({
                  frame,
                  fps,
                  delay: i * 5,
                  config: { mass: 0.65, damping: 14, stiffness: 130 },
                });
                const isLit = !isRightActive && frame >= step.syncStart && frame <= step.syncEnd;
                return (
                  <div
                    key={step.num}
                    style={{
                      height: 64,
                      marginBottom: i < 6 ? 9 : 0,
                      padding: "0 16px 0 4px",
                      borderRadius: 14,
                      background: isLit ? "#FEF2F2" : "#F8FAFC",
                      border: isLit ? "1.5px solid #DC2626" : "1.5px dashed #CBD5E1",
                      display: "flex",
                      alignItems: "center",
                      gap: 14,
                      opacity: enter,
                      transform: `translateY(${(1 - enter) * 10}px)`,
                    }}
                  >
                    <div
                      style={{
                        width: 36,
                        height: 36,
                        marginLeft: 4,
                        borderRadius: 999,
                        background: isLit ? "#DC2626" : "#FFFFFF",
                        border: `1.5px solid ${isLit ? "#DC2626" : "#CBD5E1"}`,
                        color: isLit ? "#FFFFFF" : "#475569",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontWeight: 700,
                        fontSize: 14,
                        fontFamily: "'JetBrains Mono', monospace",
                        flexShrink: 0,
                      }}
                    >
                      {step.num}
                    </div>
                    <div
                      style={{
                        flex: 1,
                        fontSize: 17,
                        fontWeight: 600,
                        color: "#0F172A",
                        fontFamily: FONTS.ui,
                      }}
                    >
                      {step.title}
                    </div>
                    <span
                      style={{
                        padding: "4px 10px",
                        borderRadius: 8,
                        background: isLit ? "#FEE2E2" : "#E2E8F0",
                        color: isLit ? "#B91C1C" : "#475569",
                        fontSize: 12,
                        fontWeight: 700,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {step.tag}
                    </span>
                  </div>
                );
              })}
            </div>

            <div
              style={{
                marginTop: 10,
                padding: "9px 14px",
                borderRadius: 12,
                background: "#FEF2F2",
                border: "1px solid #FECACA",
                color: "#B91C1C",
                fontSize: 14,
                fontWeight: 700,
                textAlign: "center",
              }}
            >
              Broken Handoffs · Reactive & Difficult to Trace
            </div>
          </div>

          {/* CENTER DIVIDER & TRANSITION ARROW */}
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              position: "relative",
            }}
          >
            <div
              style={{
                width: 2,
                height: "85%",
                background: "linear-gradient(180deg, transparent, #CBD5E1, transparent)",
              }}
            />
            <div
              style={{
                position: "absolute",
                width: 48,
                height: 48,
                borderRadius: 999,
                background: isRightActive ? "#2563EB" : "#FFFFFF",
                border: `2px solid ${isRightActive ? "#1D4ED8" : "#CBD5E1"}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                boxShadow: isRightActive
                  ? "0 10px 26px rgba(37, 99, 235, 0.35)"
                  : "0 4px 12px rgba(15, 23, 42, 0.08)",
                transform: `scale(${0.92 + shiftBadgeProgress * 0.16})`,
              }}
            >
              <Icon name="arrow-right" size={22} color={isRightActive ? "#FFFFFF" : "#64748B"} />
            </div>
          </div>

          {/* RIGHT PANEL: Connected Agentic Workflow */}
          <div
            style={{
              backgroundColor: "#FFFFFF",
              border: isRightActive ? "2px solid #2563EB" : "1.5px solid #E2E8F0",
              borderRadius: 22,
              padding: "16px 22px",
              display: "flex",
              flexDirection: "column",
              boxShadow: isRightActive
                ? "0 20px 44px -12px rgba(37, 99, 235, 0.18)"
                : "0 10px 30px rgba(15, 23, 42, 0.04)",
              opacity: 0.48 + rightGlow * 0.52,
            }}
          >
            {/* Header */}
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                paddingBottom: 10,
                borderBottom: "1px solid #F1F5F9",
                marginBottom: 10,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <div
                  style={{
                    width: 36,
                    height: 36,
                    borderRadius: 10,
                    background: isRightActive ? "#DBEAFE" : "#F1F5F9",
                    border: `1px solid ${isRightActive ? "#93C5FD" : "#CBD5E1"}`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <Icon name="zap" size={18} color={isRightActive ? "#2563EB" : "#64748B"} />
                </div>
                <div>
                  <div
                    style={{
                      fontSize: 21,
                      fontWeight: 700,
                      color: "#0F172A",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    Connected Agentic Workflow
                  </div>
                  <div style={{ fontSize: 13, color: "#475569" }}>
                    Citizens, evidence, policy, officers & accountability linked
                  </div>
                </div>
              </div>
              <span
                style={{
                  padding: "4px 10px",
                  borderRadius: 999,
                  background: isRightActive ? "#DCFCE7" : "#F1F5F9",
                  border: `1px solid ${isRightActive ? "#86EFAC" : "#E2E8F0"}`,
                  color: isRightActive ? "#15803D" : "#64748B",
                  fontSize: 12,
                  fontWeight: 700,
                }}
              >
                {isRightActive ? "Continuous Flow" : "Next Paradigm"}
              </span>
            </div>

            {/* 7 Connected Nodes with Animated FlowConnector Packets (322f..513f) */}
            <div style={{ position: "relative", flex: 1 }}>
              <svg
                width="48"
                height="506"
                style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none", zIndex: 2 }}
              >
                {RIGHT_STEPS.slice(0, -1).map((step, i) => (
                  <FlowConnector
                    key={step.num}
                    x1={22}
                    y1={32 + i * 73 + 18}
                    x2={22}
                    y2={32 + (i + 1) * 73 - 18}
                    color={step.color}
                    active={isRightActive}
                    startFrame={324 + i * 24}
                    packetLoopFrames={44}
                    strokeWidth={3}
                  />
                ))}
              </svg>

              {RIGHT_STEPS.map((step, i) => {
                const nodeTrigger = 324 + i * 24;
                const lit = frame >= nodeTrigger;
                const pop = lit
                  ? spring({
                      frame: frame - nodeTrigger,
                      fps,
                      delay: 0,
                      config: { mass: 0.65, damping: 14, stiffness: 130 },
                    })
                  : 0;
                return (
                  <div
                    key={step.num}
                    style={{
                      height: 64,
                      marginBottom: i < 6 ? 9 : 0,
                      padding: "0 16px 0 4px",
                      borderRadius: 14,
                      background: lit ? step.bg : "#F8FAFC",
                      border: `1.5px solid ${lit ? step.color : "#E2E8F0"}`,
                      boxShadow: lit ? `0 6px 18px -6px ${step.color}28` : "none",
                      display: "flex",
                      alignItems: "center",
                      gap: 14,
                      transform: `scale(${0.99 + pop * 0.01})`,
                    }}
                  >
                    <div
                      style={{
                        width: 36,
                        height: 36,
                        marginLeft: 4,
                        borderRadius: 999,
                        background: lit ? step.color : "#FFFFFF",
                        border: `2px solid ${lit ? step.color : "#CBD5E1"}`,
                        color: lit ? "#FFFFFF" : "#64748B",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontWeight: 700,
                        fontSize: 14,
                        fontFamily: "'JetBrains Mono', monospace",
                        flexShrink: 0,
                        zIndex: 3,
                      }}
                    >
                      {step.num}
                    </div>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div
                        style={{
                          fontSize: 16.5,
                          fontWeight: 700,
                          color: "#0F172A",
                          fontFamily: FONTS.ui,
                          whiteSpace: "nowrap",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                        }}
                      >
                        {step.title}
                      </div>
                      <div style={{ fontSize: 12.5, color: "#475569" }}>{step.sub}</div>
                    </div>
                    {lit && (
                      <div
                        style={{
                          width: 24,
                          height: 24,
                          borderRadius: 999,
                          background: "#FFFFFF",
                          border: `1.5px solid ${step.color}`,
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          flexShrink: 0,
                        }}
                      >
                        <Icon name="check" size={14} color={step.color} strokeWidth={2.6} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div
              style={{
                marginTop: 10,
                padding: "9px 14px",
                borderRadius: 12,
                background: isRightActive ? "#DCFCE7" : "#F1F5F9",
                border: `1px solid ${isRightActive ? "#86EFAC" : "#E2E8F0"}`,
                color: isRightActive ? "#15803D" : "#475569",
                fontSize: 14,
                fontWeight: 700,
                textAlign: "center",
              }}
            >
              One Continuous Workflow · Evidence, Policy & Accountability
            </div>
          </div>
        </div>
      </SceneShell>
    </AbsoluteFill>
  );
};
