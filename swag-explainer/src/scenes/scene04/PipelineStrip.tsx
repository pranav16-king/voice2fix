import React from "react";
import { Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { AGENTS_META, FlowConnector } from "../../components/swag";
import { Icon } from "../../components/appshot";
import { FONTS } from "../../fonts";

export type StageKey = "04a" | "04b" | "04c" | "04d" | "04e" | "04f";

export interface PipelineStripProps {
  activeStage: StageKey;
}

interface PipelineNode {
  id: string;
  label: string;
  sub: string;
  color: string;
  bg: string;
  iconSvg?: string;
  iconName?: "users" | "check" | "file-text";
}

const MAIN_NODES: PipelineNode[] = [
  {
    id: "citizen",
    label: "CITIZEN",
    sub: "Voice / Text",
    color: "#475569",
    bg: "#F8FAFC",
    iconName: "users",
  },
  {
    id: "agent1",
    label: "AGENT 1",
    sub: "Intake",
    color: AGENTS_META.agent1.color,
    bg: AGENTS_META.agent1.bgLight,
    iconSvg: AGENTS_META.agent1.badgeSvg,
  },
  {
    id: "confirm",
    label: "CITIZEN CONFIRM",
    sub: "Draft Gate",
    color: "#7C3AED",
    bg: "#F5F3FF",
    iconName: "check",
  },
  {
    id: "ticket",
    label: "TICKET",
    sub: "GRV Created",
    color: "#0F172A",
    bg: "#F1F5F9",
    iconName: "file-text",
  },
  {
    id: "agent3",
    label: "AGENT 3",
    sub: "RAG Memory",
    color: AGENTS_META.agent3.color,
    bg: AGENTS_META.agent3.bgLight,
    iconSvg: AGENTS_META.agent3.badgeSvg,
  },
  {
    id: "agent4",
    label: "AGENT 4",
    sub: "Duplicates",
    color: AGENTS_META.agent4.color,
    bg: AGENTS_META.agent4.bgLight,
    iconSvg: AGENTS_META.agent4.badgeSvg,
  },
  {
    id: "agent2",
    label: "AGENT 2",
    sub: "Policy Gate",
    color: AGENTS_META.agent2.color,
    bg: AGENTS_META.agent2.bgLight,
    iconSvg: AGENTS_META.agent2.badgeSvg,
  },
  {
    id: "agent6",
    label: "AGENT 6",
    sub: "Action",
    color: AGENTS_META.agent6.color,
    bg: AGENTS_META.agent6.bgLight,
    iconSvg: AGENTS_META.agent6.badgeSvg,
  },
];

const NODE_WIDTH = 174;
const NODE_GAP = 54;
const STEP = NODE_WIDTH + NODE_GAP; // 228

export const PipelineStrip: React.FC<PipelineStripProps> = ({ activeStage }) => {
  const frame = useCurrentFrame();

  // Determine which nodes are highlighted or completed
  const activeMap: Record<StageKey, string[]> = {
    "04a":
      frame < 160
        ? ["citizen", "agent1"]
        : frame < 410
          ? ["agent1"]
          : frame < 528
            ? ["agent1", "confirm"]
            : ["confirm", "ticket"],
    "04b": ["agent3"],
    "04c": ["agent4"],
    "04d": ["agent2"],
    "04e": ["agent6"],
    "04f": ["ticket"],
  };

  const completedCountByStage: Record<StageKey, number> = {
    "04a": frame >= 528 ? 4 : frame >= 410 ? 2 : 1,
    "04b": 5,
    "04c": 6,
    "04d": 7,
    "04e": 8,
    "04f": 8,
  };

  const activeIds = activeMap[activeStage];
  const completedCount = completedCountByStage[activeStage];
  const isParallelFocused = activeStage === "04f";

  // Subtle ambient loop pulse for Agent 5 continuous track
  const asyncPulse = 0.72 + 0.28 * Math.sin(frame * 0.12);

  return (
    <div
      style={{
        width: "100%",
        backgroundColor: "#FFFFFF",
        border: "1.5px solid #E2E8F0",
        borderRadius: 18,
        padding: "12px 18px 10px 18px",
        boxShadow: "0 8px 24px rgba(15, 23, 42, 0.05)",
        position: "relative",
      }}
    >
      {/* ROW 1: Exact Main Sequential Pipeline */}
      <div style={{ position: "relative", height: 60, width: 1770 }}>
        {/* Connector SVG Layer */}
        <svg
          width="1770"
          height="64"
          viewBox="0 0 1770 64"
          style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none", zIndex: 1 }}
        >
          {MAIN_NODES.slice(0, -1).map((node, i) => {
            const nextNode = MAIN_NODES[i + 1];
            const isConnectorActive = i < completedCount - 1 || activeIds.includes(nextNode.id);
            return (
              <FlowConnector
                key={node.id}
                x1={i * STEP + NODE_WIDTH + 2}
                y1={30}
                x2={(i + 1) * STEP - 4}
                y2={30}
                color={isConnectorActive ? nextNode.color : "#CBD5E1"}
                active={isConnectorActive}
                startFrame={0}
                packetLoopFrames={40}
                strokeWidth={2.8}
              />
            );
          })}
        </svg>

        {/* 8 Sequential Nodes */}
        {MAIN_NODES.map((node, i) => {
          const isLit = activeIds.includes(node.id);
          const isDone = i < completedCount && !isLit;
          const pulseScale = isLit
            ? interpolate(Math.sin(frame * 0.2), [-1, 1], [1, 1.03])
            : 1;

          return (
            <div
              key={node.id}
              style={{
                position: "absolute",
                left: i * STEP,
                top: 2,
                width: NODE_WIDTH,
                height: 56,
                borderRadius: 13,
                padding: "0 10px",
                backgroundColor: isLit ? node.bg : isDone ? "#FFFFFF" : "#F8FAFC",
                border: isLit
                  ? `2.5px solid ${node.color}`
                  : isDone
                    ? `1.5px solid ${node.color}55`
                    : "1.5px solid #E2E8F0",
                boxShadow: isLit
                  ? `0 8px 20px -6px ${node.color}40, 0 0 0 3px ${node.color}18`
                  : "none",
                display: "flex",
                alignItems: "center",
                gap: 9,
                transform: `scale(${pulseScale})`,
                zIndex: 2,
              }}
            >
              {node.iconSvg ? (
                <Img
                  src={staticFile(node.iconSvg)}
                  style={{ width: 32, height: 32, flexShrink: 0 }}
                />
              ) : (
                <div
                  style={{
                    width: 30,
                    height: 30,
                    borderRadius: 9,
                    backgroundColor: isLit ? node.color : "#E2E8F0",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                  }}
                >
                  <Icon
                    name={node.iconName ?? "check"}
                    size={16}
                    color={isLit ? "#FFFFFF" : "#475569"}
                    strokeWidth={2.4}
                  />
                </div>
              )}

              <div style={{ minWidth: 0, flex: 1 }}>
                <div
                  style={{
                    fontSize: 11.5,
                    fontWeight: 800,
                    color: isLit ? node.color : "#0F172A",
                    fontFamily: FONTS.heading,
                    letterSpacing: "0.02em",
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                  }}
                >
                  {node.label}
                </div>
                <div
                  style={{
                    fontSize: 11,
                    fontWeight: 600,
                    color: "#64748B",
                    whiteSpace: "nowrap",
                  }}
                >
                  {node.sub}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Dashed Divider + Dedicated Parallel Track Connector from TICKET (node 3, center x=771) */}
      <div
        style={{
          marginTop: 8,
          paddingTop: 8,
          borderTop: "1px dashed #E2E8F0",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          position: "relative",
          height: 44,
        }}
      >
        {/* Left label explaining async architecture */}
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span
            style={{
              padding: "4px 10px",
              borderRadius: 999,
              backgroundColor: isParallelFocused ? "#FEF3C7" : "#FFFBEB",
              border: `1.5px solid ${isParallelFocused ? "#D97706" : "#FDE68A"}`,
              color: "#B45309",
              fontSize: 11.5,
              fontWeight: 800,
              letterSpacing: "0.05em",
              fontFamily: FONTS.heading,
            }}
          >
            PARALLEL CONTINUOUS TRACK
          </span>
          <span style={{ fontSize: 12.5, fontWeight: 600, color: "#475569" }}>
            Runs asynchronously from Ticket Creation — never blocks Policy → Action
          </span>
        </div>

        {/* Parallel Track Bus: Ticket Events -> Agent 5 -> Open Tickets / Command Center / Notifications */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "4px 12px",
            borderRadius: 12,
            backgroundColor: isParallelFocused ? "#FFFBEB" : "#F8FAFC",
            border: isParallelFocused ? "2px solid #D97706" : "1.5px solid #FDE68A",
            boxShadow: isParallelFocused
              ? "0 8px 20px -6px rgba(217, 119, 6, 0.32), 0 0 0 3px rgba(217, 119, 6, 0.14)"
              : "none",
          }}
        >
          <span
            style={{
              fontSize: 11.5,
              fontWeight: 700,
              color: "#475569",
              fontFamily: "'JetBrains Mono', monospace",
            }}
          >
            Ticket Events
          </span>
          <span style={{ color: "#D97706", fontWeight: 800, opacity: asyncPulse }}>⇢</span>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 7,
              padding: "3px 10px",
              borderRadius: 9,
              background: isParallelFocused ? "#D97706" : "#FFFFFF",
              border: "1.5px solid #D97706",
            }}
          >
            <Img
              src={staticFile(AGENTS_META.agent5.badgeSvg)}
              style={{ width: 22, height: 22 }}
            />
            <span
              style={{
                fontSize: 12,
                fontWeight: 800,
                color: isParallelFocused ? "#FFFFFF" : "#B45309",
                fontFamily: FONTS.heading,
              }}
            >
              AGENT 5 · PREDICTIVE SLA
            </span>
          </div>

          <span style={{ color: "#D97706", fontWeight: 800, opacity: asyncPulse }}>⇢</span>

          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            {["Open Tickets", "Command Center", "Notifications"].map((target) => (
              <span
                key={target}
                style={{
                  padding: "3px 9px",
                  borderRadius: 7,
                  backgroundColor: isParallelFocused ? "#FFFFFF" : "#FFFBEB",
                  border: "1px solid #FCD34D",
                  color: "#92400E",
                  fontSize: 11.5,
                  fontWeight: 700,
                }}
              >
                {target}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
