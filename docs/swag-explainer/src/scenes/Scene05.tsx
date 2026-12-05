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
import { AmbientBackground, FadeIn, Icon } from "../components/appshot";
import { AGENTS_META, SceneShell } from "../components/swag";
import { appConfig, civicTypography } from "../app-config";
import { FONTS } from "../fonts";

const Sfx: React.FC<{ from: number; file: string; duration?: number }> = ({
  from,
  file,
  duration = 32,
}) => (
  <Sequence from={from} durationInFrames={duration}>
    <Audio src={staticFile(file)} volume={0.28} />
  </Sequence>
);

type FocusPhase =
  | "intro"
  | "apps"
  | "api"
  | "agents"
  | "postgres"
  | "vector"
  | "evidence"
  | "gateway"
  | "langfuse"
  | "separation";

function getPhase(frame: number): FocusPhase {
  if (frame < 88) return "intro";
  if (frame < 162) return "apps";
  if (frame < 241) return "api";
  if (frame < 408) return "agents";
  if (frame < 473) return "postgres";
  if (frame < 541) return "vector";
  if (frame < 603) return "evidence";
  if (frame < 710) return "gateway";
  if (frame < 857) return "langfuse";
  return "separation";
}

interface LayerShellProps {
  layerNum: number;
  title: string;
  accent: string;
  bgTint: string;
  highlighted: boolean;
  dimmed: boolean;
  delay: number;
  height: number;
  rightNote?: string;
  children: React.ReactNode;
}

const LayerRow: React.FC<LayerShellProps> = ({
  layerNum,
  title,
  accent,
  bgTint,
  highlighted,
  dimmed,
  delay,
  height,
  rightNote,
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const enter = spring({
    frame,
    fps,
    delay,
    config: { mass: 0.75, damping: 15, stiffness: 125 },
  });

  const pulse = highlighted ? 0.5 + 0.5 * Math.sin(frame * 0.16) : 0;

  return (
    <div
      style={{
        height,
        borderRadius: 16,
        backgroundColor: highlighted ? bgTint : "#FFFFFF",
        border: `2px solid ${highlighted ? accent : "#E2E8F0"}`,
        boxShadow: highlighted
          ? `0 12px 28px -8px ${accent}38, 0 0 0 ${3 + pulse * 2}px ${accent}1F`
          : "0 4px 14px rgba(15, 23, 42, 0.04)",
        padding: "10px 16px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        opacity: enter * (dimmed ? 0.62 : 1),
        transform: `translateY(${(1 - enter) * 14}px) scale(${highlighted ? 1.008 : 1})`,
        position: "relative",
        zIndex: highlighted ? 10 : 2,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: 6,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span
            style={{
              fontSize: 11,
              fontWeight: 800,
              letterSpacing: "0.08em",
              padding: "2px 8px",
              borderRadius: 6,
              backgroundColor: highlighted ? accent : `${accent}18`,
              color: highlighted ? "#FFFFFF" : accent,
              fontFamily: FONTS.heading,
            }}
          >
            LAYER {layerNum}
          </span>
          <span
            style={{
              fontSize: 14,
              fontWeight: 700,
              color: "#0F172A",
              letterSpacing: "0.02em",
              fontFamily: FONTS.heading,
              textTransform: "uppercase",
            }}
          >
            {title}
          </span>
        </div>
        {rightNote && (
          <span
            style={{
              fontSize: 11,
              fontWeight: 600,
              color: highlighted ? accent : "#64748B",
              backgroundColor: highlighted ? "#FFFFFF" : "#F8FAFC",
              border: `1px solid ${highlighted ? `${accent}44` : "#E2E8F0"}`,
              padding: "2px 9px",
              borderRadius: 999,
              fontFamily: civicTypography.monoFont,
            }}
          >
            {rightNote}
          </span>
        )}
      </div>
      <div style={{ flex: 1, display: "flex", alignItems: "center", gap: 10, minHeight: 0 }}>
        {children}
      </div>
    </div>
  );
};

const PillNode: React.FC<{
  label: string;
  sub?: string;
  accent?: string;
  active?: boolean;
  mono?: boolean;
  flex?: number;
  icon?: React.ReactNode;
}> = ({ label, sub, accent = "#2563EB", active = false, mono = false, flex = 1, icon }) => (
  <div
    style={{
      flex,
      height: "100%",
      minWidth: 0,
      borderRadius: 11,
      backgroundColor: active ? "#FFFFFF" : "#F8FAFC",
      border: `1.5px solid ${active ? accent : "#E2E8F0"}`,
      boxShadow: active ? `0 6px 14px -4px ${accent}2A` : "none",
      padding: "6px 11px",
      display: "flex",
      alignItems: "center",
      gap: 9,
    }}
  >
    {icon && (
      <div
        style={{
          width: 28,
          height: 28,
          borderRadius: 8,
          backgroundColor: `${accent}15`,
          color: accent,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          flexShrink: 0,
        }}
      >
        {icon}
      </div>
    )}
    <div style={{ minWidth: 0, flex: 1 }}>
      <div
        style={{
          fontSize: 13,
          fontWeight: 700,
          color: "#0F172A",
          whiteSpace: "nowrap",
          overflow: "hidden",
          textOverflow: "ellipsis",
          fontFamily: mono ? civicTypography.monoFont : FONTS.heading,
        }}
      >
        {label}
      </div>
      {sub && (
        <div
          style={{
            fontSize: 10.8,
            fontWeight: 500,
            color: "#475569",
            lineHeight: 1.25,
          }}
        >
          {sub}
        </div>
      )}
    </div>
  </div>
);

export const Scene05: React.FC = () => {
  const frame = useCurrentFrame();
  const phase = getPhase(frame);

  // Layer centers inside left column (1368px wide x 768px tall)
  // Row heights: L1=102, L2=102, L3=136, L4=112, L5=130, L6=116, gaps=5*14=70 -> Total=768px
  const rowTops = [0, 116, 232, 382, 508, 652];
  const rowHeights = [102, 102, 136, 112, 130, 116];

  const isL1 = phase === "apps" || phase === "separation";
  const isL2 = phase === "api" || phase === "agents" || phase === "separation";
  const isL3 = phase === "agents" || phase === "langfuse" || phase === "separation";
  const isL4 = phase === "gateway" || phase === "langfuse" || phase === "separation";
  const isL5 =
    phase === "postgres" ||
    phase === "vector" ||
    phase === "evidence" ||
    phase === "separation";
  const isL6 = phase === "gateway" || phase === "langfuse" || phase === "separation";
  const isLangfuse = phase === "langfuse" || phase === "separation";

  const dimOthers = phase !== "intro" && phase !== "separation";

  // Continuous downward flow packets (Layer 1 -> Layer 6)
  const cascadeSpeed = 135;
  const packetProgress = (frame % cascadeSpeed) / cascadeSpeed;
  const packetY = interpolate(packetProgress, [0, 1], [50, 725]);

  const orderedAgents = [
    AGENTS_META.agent1,
    AGENTS_META.agent3,
    AGENTS_META.agent4,
    AGENTS_META.agent2,
    AGENTS_META.agent5,
    AGENTS_META.agent6,
  ];

  // Telemetry pulse for Langfuse connectors
  const telemetryT1 = ((frame + 10) % 45) / 45;
  const telemetryT2 = ((frame + 28) % 45) / 45;

  const langfuseSpans = [
    { name: "agent1.intake", meta: "STT + Extract · 1.2s", color: "#7C3AED", active: frame >= 241 },
    { name: "agent3.rag_memory", meta: "Qdrant Top-K · 0.4s", color: "#0D9488", active: frame >= 473 },
    { name: "agent4.duplicate", meta: "5-Factor Score · 0.2s", color: "#4F46E5", active: frame >= 274 },
    { name: "agent2.policy_gate", meta: "Master Rules · 0.3s", color: "#2563EB", active: frame >= 314 },
    { name: "tool_gateway.exec", meta: "Outbox + Webhook · 0.4s", color: "#16A34A", active: frame >= 603 },
  ];

  return (
    <AbsoluteFill>
      <AmbientBackground brand={appConfig.brand} variant="light" />

      {/* Subtle SFX synced to architecture transitions */}
      <Sfx from={88} file="assets/audio/sfx-whoosh.wav" duration={34} />
      <Sfx from={241} file="assets/audio/sfx-click.wav" duration={20} />
      <Sfx from={408} file="assets/audio/sfx-click.wav" duration={20} />
      <Sfx from={603} file="assets/audio/sfx-click.wav" duration={20} />
      <Sfx from={710} file="assets/audio/sfx-chime.wav" duration={45} />
      <Sfx from={857} file="assets/audio/sfx-chime.wav" duration={45} />

      <SceneShell
        eyebrow="System Architecture & Observability"
        eyebrowColor="#0D9488"
        title="Six-Layer Architecture With Parallel Observability"
        subtitle="Separating intelligent agent reasoning from deterministic policy enforcement and controlled execution"
        immediate
        rightBadge={
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "7px 14px",
              borderRadius: 999,
              backgroundColor: isLangfuse ? "#ECFDF5" : "#FFFFFF",
              border: `1.5px solid ${isLangfuse ? "#16A34A" : "#E2E8F0"}`,
              fontSize: 13,
              fontWeight: 700,
              color: isLangfuse ? "#15803D" : "#475569",
              fontFamily: civicTypography.monoFont,
            }}
          >
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: "50%",
                backgroundColor: "#16A34A",
              }}
            />
            API Contract Enforced · Zero Direct DB Writes
          </div>
        }
      >
        <div
          style={{
            display: "flex",
            gap: 28,
            width: "100%",
            height: 768,
            position: "relative",
          }}
        >
          {/* Global SVG Layer for downward flow packets & telemetry bridges */}
          <svg
            width={1784}
            height={768}
            style={{
              position: "absolute",
              inset: 0,
              pointerEvents: "none",
              zIndex: 6,
            }}
          >
            {/* Clean Inter-Layer Gap Connectors (strictly inside 14px gaps, zero card overlap) */}
            {[0, 1, 2, 3, 4].map((idx) => {
              const yStart = rowTops[idx] + rowHeights[idx];
              const yEnd = rowTops[idx + 1];
              const gapActive = Math.sin((packetProgress * 5 - idx) * Math.PI * 0.7) > 0.25;
              const sideX = [342, 1026];
              return (
                <g key={`down-${idx}`}>
                  {/* Center primary spine arrow inside gap */}
                  <line
                    x1={684}
                    y1={yStart}
                    x2={684}
                    y2={yEnd - 2}
                    stroke="#2563EB"
                    strokeWidth={gapActive ? 3.2 : 2.5}
                    strokeOpacity={gapActive ? 0.9 : 0.45}
                  />
                  <polygon
                    points="-5,-6 0,2 5,-6"
                    fill="#2563EB"
                    opacity={gapActive ? 0.95 : 0.55}
                    transform={`translate(684, ${yEnd - 2})`}
                  />
                  {/* Secondary subtle side gap arrows */}
                  {sideX.map((cx) => (
                    <g key={`side-${idx}-${cx}`}>
                      <line
                        x1={cx}
                        y1={yStart}
                        x2={cx}
                        y2={yEnd - 2}
                        stroke="#0D9488"
                        strokeWidth={2}
                        strokeOpacity={gapActive ? 0.65 : 0.3}
                      />
                      <polygon
                        points="-4,-5 0,2 4,-5"
                        fill="#0D9488"
                        opacity={gapActive ? 0.75 : 0.35}
                        transform={`translate(${cx}, ${yEnd - 2})`}
                      />
                    </g>
                  ))}
                </g>
              );
            })}

            {/* Horizontal telemetry bridges from Layer 3 (Agents), Layer 4 (Tool Gateway), Layer 6 (LLMs) -> Langfuse Track */}
            {[
              { y: rowTops[2] + rowHeights[2] / 2, label: "Agent Traces", t: telemetryT1, active: isL3 || isLangfuse },
              { y: rowTops[3] + rowHeights[3] / 2, label: "Tool Calls", t: telemetryT2, active: isL4 || isLangfuse },
              { y: rowTops[5] + rowHeights[5] / 2, label: "LLM Spans", t: telemetryT1, active: isL6 || isLangfuse },
            ].map((bridge, bIdx) => {
              const x1 = 1368;
              const x2 = 1396;
              const px = x1 + (x2 - x1) * bridge.t;
              return (
                <g key={`tel-${bIdx}`}>
                  <line
                    x1={x1}
                    y1={bridge.y}
                    x2={x2}
                    y2={bridge.y}
                    stroke={bridge.active ? "#7C3AED" : "#CBD5E1"}
                    strokeWidth={bridge.active ? 3 : 2}
                    strokeDasharray="4 3"
                  />
                  <circle
                    cx={px}
                    cy={bridge.y}
                    r={4}
                    fill={bridge.active ? "#7C3AED" : "#94A3B8"}
                  />
                </g>
              );
            })}
          </svg>

          {/* Left Column: 6 Architectural Layers (1368px wide) */}
          <div
            style={{
              width: 1368,
              height: 768,
              display: "flex",
              flexDirection: "column",
              gap: 14,
              position: "relative",
            }}
          >
            {/* LAYER 1: APPLICATIONS */}
            <LayerRow
              layerNum={1}
              title="Applications"
              accent="#2563EB"
              bgTint="#EFF6FF"
              highlighted={isL1}
              dimmed={dimOthers && !isL1}
              delay={4}
              height={102}
              rightNote="Strictly 2 User Apps"
            >
              <PillNode
                label="Citizen Mobile App"
                sub="Voice + Text (MR / HI / EN) · Draft Gate · Timeline · Dispute"
                accent="#7C3AED"
                active={isL1}
                icon={<Icon name="smartphone" size={16} />}
              />
              <PillNode
                label="Officer Command Center Web App"
                sub="Review Queue · RAG · Duplicates · Policy Gate · SLA · Audit"
                accent="#2563EB"
                active={isL1}
                icon={<Icon name="layers" size={16} />}
              />
            </LayerRow>

            {/* LAYER 2: API & SECURITY */}
            <LayerRow
              layerNum={2}
              title="API & Security"
              accent="#4F46E5"
              bgTint="#EEF2FF"
              highlighted={isL2}
              dimmed={dimOthers && !isL2}
              delay={10}
              height={102}
              rightNote="Controlled Contract Boundary"
            >
              <PillNode
                label="FastAPI REST API"
                sub="Typed Pydantic v2 Contracts"
                accent="#4F46E5"
                active={isL2}
                icon={<Icon name="zap" size={15} />}
              />
              <PillNode
                label="OpenAPI Docs"
                sub="Versioned Schema Spec"
                accent="#2563EB"
                active={isL2}
                icon={<Icon name="file-text" size={15} />}
              />
              <PillNode
                label="Authentication"
                sub="Session & Identity Isolation"
                accent="#0D9488"
                active={isL2}
                icon={<Icon name="shield" size={15} />}
              />
              <PillNode
                label="JWT & RBAC"
                sub="Citizen · Officer · Sensitive · Admin"
                accent="#7C3AED"
                active={isL2}
                icon={<Icon name="users" size={15} />}
              />
              <PillNode
                label="Realtime (SSE / WS)"
                sub="Live Queue & Citizen Push"
                accent="#16A34A"
                active={isL2}
                icon={<Icon name="podcast" size={15} />}
              />
            </LayerRow>

            {/* LAYER 3: AGENT ORCHESTRATION */}
            <LayerRow
              layerNum={3}
              title="Agent Orchestration"
              accent="#7C3AED"
              bgTint="#F5F3FF"
              highlighted={isL3}
              dimmed={dimOthers && !isL3}
              delay={16}
              height={136}
              rightNote="Agents Call API Contracts (Never Direct DB)"
            >
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(6, minmax(0, 1fr))",
                  gap: 9,
                  width: "100%",
                  height: "100%",
                }}
              >
                {orderedAgents.map((agent) => (
                  <div
                    key={agent.id}
                    style={{
                      borderRadius: 12,
                      backgroundColor: isL3 ? "#FFFFFF" : "#F8FAFC",
                      border: `1.5px solid ${isL3 ? agent.color : "#E2E8F0"}`,
                      padding: "8px 9px",
                      display: "flex",
                      flexDirection: "column",
                      justifyContent: "space-between",
                      boxShadow: isL3 ? `0 6px 14px -5px ${agent.color}30` : "none",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <Img
                        src={staticFile(agent.badgeSvg)}
                        style={{ width: 28, height: 28, flexShrink: 0 }}
                      />
                      <span
                        style={{
                          fontSize: 10,
                          fontWeight: 800,
                          color: agent.color,
                          backgroundColor: agent.bgLight,
                          padding: "2px 6px",
                          borderRadius: 5,
                          fontFamily: civicTypography.monoFont,
                        }}
                      >
                        {agent.isParallel ? "A5 · PAR" : `AGENT ${agent.number}`}
                      </span>
                    </div>
                    <div
                      style={{
                        fontSize: 12.5,
                        fontWeight: 700,
                        color: "#0F172A",
                        fontFamily: FONTS.heading,
                        lineHeight: 1.15,
                      }}
                    >
                      {agent.shortName}
                    </div>
                    <div
                      style={{
                        fontSize: 10.5,
                        color: "#475569",
                        lineHeight: 1.2,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {agent.id === "agent1" && "Draft & MR/HI/EN"}
                      {agent.id === "agent3" && "RAG Precedents"}
                      {agent.id === "agent4" && "Incident Grouping"}
                      {agent.id === "agent2" && "Policy Gatekeeper"}
                      {agent.id === "agent5" && "Continuous SLA"}
                      {agent.id === "agent6" && "Tool Execution"}
                    </div>
                  </div>
                ))}
              </div>
            </LayerRow>

            {/* LAYER 4: ACTION EXECUTION */}
            <LayerRow
              layerNum={4}
              title="Action Execution"
              accent="#16A34A"
              bgTint="#F0FDF4"
              highlighted={isL4}
              dimmed={dimOthers && !isL4}
              delay={22}
              height={112}
              rightNote="Single Choke Point · Idempotent"
            >
              <PillNode
                label="Tool Gateway"
                sub="Schema + RBAC Choke Pt"
                accent="#16A34A"
                active={isL4}
                icon={<Icon name="wrench" size={15} />}
              />
              <PillNode
                label="Allowlisted Tools"
                sub="11 Typed Actions Only"
                accent="#0D9488"
                active={isL4}
                icon={<Icon name="check" size={15} />}
              />
              <PillNode
                label="Guardrails"
                sub="Sensitive Lockouts"
                accent="#2563EB"
                active={isL4}
                icon={<Icon name="shield" size={15} />}
              />
              <PillNode
                label="Approval Gates"
                sub="HIGH-Risk Human Req."
                accent="#D97706"
                active={isL4}
                icon={<Icon name="eye" size={15} />}
              />
              <PillNode
                label="Outbox Workers"
                sub="Transactional Queue"
                accent="#7C3AED"
                active={isL4}
                icon={<Icon name="zap" size={15} />}
              />
              <PillNode
                label="Retry & DLQ"
                sub="Backoff · Zero Drop"
                accent="#4F46E5"
                active={isL4}
                icon={<Icon name="clock" size={15} />}
              />
            </LayerRow>

            {/* LAYER 5: DATA SERVICES */}
            <LayerRow
              layerNum={5}
              title="Data Services"
              accent="#0D9488"
              bgTint="#F0FDFA"
              highlighted={isL5}
              dimmed={dimOthers && !isL5}
              delay={28}
              height={130}
              rightNote="Append-Only Audit Trigger"
            >
              <PillNode
                label="PostgreSQL"
                sub="citizens · tickets · incidents · assignments · work orders · audit"
                accent="#2563EB"
                active={phase === "postgres" || phase === "separation"}
                flex={1.4}
                icon={<Icon name="layers" size={15} />}
              />
              <PillNode
                label="pgvector / Qdrant"
                sub="grievances_v1 · PII-Scrubbed Embeddings"
                accent="#0D9488"
                active={phase === "vector" || phase === "separation"}
                flex={1.1}
                icon={<Icon name="search" size={15} />}
              />
              <PillNode
                label="Evidence Storage"
                sub="Uploaded Photos · EXIF Scrubbed"
                accent="#7C3AED"
                active={phase === "evidence" || phase === "separation"}
                flex={0.95}
                icon={<Icon name="file-text" size={15} />}
              />
              <PillNode
                label="Master & History"
                sub="Category Master · Grievance History · Dept Directory"
                accent="#4F46E5"
                active={phase === "vector" || phase === "postgres" || phase === "separation"}
                flex={1.25}
                icon={<Icon name="book" size={15} />}
              />
            </LayerRow>

            {/* LAYER 6: EXTERNAL SERVICES & OBSERVABILITY */}
            <LayerRow
              layerNum={6}
              title="External Services & Integrations"
              accent="#D97706"
              bgTint="#FFFBEB"
              highlighted={isL6}
              dimmed={dimOthers && !isL6}
              delay={34}
              height={116}
              rightNote="External Dept Webhooks Only (No 3rd App)"
            >
              <PillNode
                label="Groq / Gemini Models"
                sub="Llama-3.3-70b · Gemini 2.5 Flash"
                accent="#7C3AED"
                active={isL6}
                icon={<Icon name="sparkles" size={15} />}
              />
              <PillNode
                label="STT & Language Proc."
                sub="Whisper-large-v3 (MR / HI / EN)"
                accent="#2563EB"
                active={isL6}
                icon={<Icon name="mic" size={15} />}
              />
              <PillNode
                label="Notifications"
                sub="In-App · Email · WhatsApp · Push (Configured)"
                accent="#0D9488"
                active={isL6}
                icon={<Icon name="mail" size={15} />}
              />
              <PillNode
                label="External Dept Webhooks"
                sub="HMAC-SHA256 Signed · n8n / Zapier / Mock"
                accent="#16A34A"
                active={isL6}
                icon={<Icon name="globe" size={15} />}
              />
            </LayerRow>
          </div>

          {/* Right Column: Parallel Langfuse Observability Track + Separation Summary (388px wide) */}
          <div
            style={{
              width: 388,
              height: 768,
              display: "flex",
              flexDirection: "column",
              gap: 14,
            }}
          >
            <FadeIn delay={20} direction="left" distance={22} style={{ flex: 1, display: "flex" }}>
              <div
                style={{
                  flex: 1,
                  borderRadius: 18,
                  backgroundColor: isLangfuse ? "#FFFFFF" : "#F8FAFC",
                  border: `2px solid ${isLangfuse ? "#7C3AED" : "#CBD5E1"}`,
                  boxShadow: isLangfuse
                    ? "0 16px 36px -8px rgba(124, 58, 237, 0.25), 0 0 0 4px rgba(124, 58, 237, 0.12)"
                    : "0 8px 24px rgba(15, 23, 42, 0.06)",
                  padding: 18,
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                }}
              >
                <div>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      marginBottom: 10,
                    }}
                  >
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 800,
                        letterSpacing: "0.08em",
                        padding: "4px 9px",
                        borderRadius: 7,
                        backgroundColor: "#7C3AED",
                        color: "#FFFFFF",
                        fontFamily: FONTS.heading,
                      }}
                    >
                      PARALLEL LAYER 6 TRACK
                    </span>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: "#16A34A",
                        backgroundColor: "#DCFCE7",
                        padding: "3px 8px",
                        borderRadius: 999,
                        fontFamily: civicTypography.monoFont,
                      }}
                    >
                      ● LIVE TRACE
                    </span>
                  </div>

                  <h3
                    style={{
                      margin: 0,
                      fontSize: 21,
                      fontWeight: 700,
                      color: "#0F172A",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    Langfuse Observability
                  </h3>
                  <p
                    style={{
                      margin: "4px 0 12px 0",
                      fontSize: 13,
                      color: "#475569",
                      lineHeight: 1.4,
                    }}
                  >
                    Traceable agent execution, model calls, confidence scores, and Tool Gateway spans.
                  </p>

                  {/* Compact Dark Trace Terminal Pill inside Light Card */}
                  <div
                    style={{
                      borderRadius: 12,
                      backgroundColor: "#0F172A",
                      border: "1px solid #334155",
                      padding: "11px 13px",
                      marginBottom: 12,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        fontSize: 11.5,
                        color: "#34D399",
                        fontFamily: civicTypography.monoFont,
                        marginBottom: 6,
                      }}
                    >
                      <span>Trace #TRC-892109</span>
                      <span>2.4s · Verified</span>
                    </div>
                    <div
                      style={{
                        fontSize: 11,
                        color: "#CBD5E1",
                        fontFamily: civicTypography.monoFont,
                        lineHeight: 1.5,
                      }}
                    >
                      actor: AI_SYSTEM → HUMAN
                      <br />
                      rule: CAT-020 · conf: 0.94
                      <br />
                      pii_scrubbed: true
                    </div>
                  </div>

                  {/* Waterfall Spans */}
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {langfuseSpans.map((span, sIdx) => {
                      const spanGlow = isLangfuse && span.active;
                      return (
                        <div
                          key={span.name}
                          style={{
                            borderRadius: 10,
                            backgroundColor: spanGlow ? "#F5F3FF" : "#FFFFFF",
                            border: `1px solid ${spanGlow ? span.color : "#E2E8F0"}`,
                            padding: "8px 10px",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                          }}
                        >
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <span
                              style={{
                                width: 8,
                                height: 8,
                                borderRadius: "50%",
                                backgroundColor: span.color,
                              }}
                            />
                            <span
                              style={{
                                fontSize: 12,
                                fontWeight: 700,
                                color: "#0F172A",
                                fontFamily: civicTypography.monoFont,
                              }}
                            >
                              {span.name}
                            </span>
                          </div>
                          <span
                            style={{
                              fontSize: 11,
                              fontWeight: 600,
                              color: "#475569",
                              fontFamily: civicTypography.monoFont,
                            }}
                          >
                            {span.meta}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Separation of Concerns Summary Card (lights up strongly at frame 844+) */}
                <div
                  style={{
                    marginTop: 12,
                    borderRadius: 13,
                    backgroundColor: phase === "separation" ? "#EFF6FF" : "#FFFFFF",
                    border: `2px solid ${phase === "separation" ? "#2563EB" : "#E2E8F0"}`,
                    padding: "12px 13px",
                    boxShadow:
                      phase === "separation"
                        ? "0 8px 20px -4px rgba(37, 99, 235, 0.25)"
                        : "none",
                  }}
                >
                  <div
                    style={{
                      fontSize: 11.5,
                      fontWeight: 800,
                      letterSpacing: "0.06em",
                      textTransform: "uppercase",
                      color: "#2563EB",
                      fontFamily: FONTS.heading,
                      marginBottom: 6,
                    }}
                  >
                    Clean Architectural Separation
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                    {[
                      { tag: "1. Reasoning", text: "Multimodal LLMs & RAG Synthesis", color: "#7C3AED" },
                      { tag: "2. Policy", text: "Deterministic Category Master Rules", color: "#2563EB" },
                      { tag: "3. Execution", text: "Tool Gateway, Approvals & Outbox", color: "#16A34A" },
                    ].map((item) => (
                      <div
                        key={item.tag}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 8,
                          fontSize: 12,
                          color: "#0F172A",
                        }}
                      >
                        <span
                          style={{
                            fontWeight: 700,
                            color: item.color,
                            fontFamily: FONTS.heading,
                            minWidth: 84,
                          }}
                        >
                          {item.tag}
                        </span>
                        <span style={{ color: "#475569", fontWeight: 500 }}>{item.text}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </FadeIn>
          </div>
        </div>
      </SceneShell>
    </AbsoluteFill>
  );
};
