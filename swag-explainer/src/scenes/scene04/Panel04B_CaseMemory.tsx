import React from "react";
import {
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { Icon, ProgressBar } from "../../components/appshot";
import { AGENTS_META, FlowConnector } from "../../components/swag";
import { FONTS } from "../../fonts";

/**
 * Panel 04B — Agent 3: Case Memory (RAG) (local 0 .. 626f = scene 609 .. 1235f)
 */

const TOP_5_CASES = [
  { id: "H-0412", sim: 0.93, title: "Station Road pothole cluster patched", days: "4 days", outcome: "Resolved" },
  { id: "H-0389", sim: 0.88, title: "Ward 4 waterlogging & bitumen repair", days: "6 days", outcome: "Resolved" },
  { id: "H-0298", sim: 0.84, title: "Main carriageway crater resurfacing", days: "8 days", outcome: "Resolved" },
  { id: "H-0215", sim: 0.79, title: "Gate 4 approach road edge sealing", days: "5 days", outcome: "Resolved" },
  { id: "H-0180", sim: 0.76, title: "Monsoon road damage emergency fill", days: "7 days", outcome: "Resolved" },
];

export const Panel04B_CaseMemory: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [614, 626], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const meta = AGENTS_META.agent3;
  const isPiiSpotlight = frame >= 522;
  const isSupportBannerLit = frame >= 420;
  const showTop5 = frame >= 270;

  const supportEnter = spring({
    frame,
    fps,
    delay: 420,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "1.05fr 1.25fr",
        gap: 24,
        opacity: Math.min(fadeIn, fadeOut),
      }}
    >
      {/* LEFT COLUMN: Ticket -> PII Scrubbing Gate -> Embeddings -> Vector Search -> Rerank */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #99F6E4",
          borderRadius: 20,
          padding: 22,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          position: "relative",
          boxShadow: "0 10px 28px rgba(13, 148, 136, 0.08)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <Img src={staticFile(meta.badgeSvg)} style={{ width: 42, height: 42 }} />
            <div>
              <div style={{ fontSize: 12, fontWeight: 800, color: meta.color, fontFamily: FONTS.heading }}>
                AGENT 3 · CASE MEMORY (RAG)
              </div>
              <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                Privacy-Preserving Evidence Retrieval
              </div>
            </div>
          </div>
          <span
            style={{
              padding: "5px 10px",
              borderRadius: 8,
              background: "#F0FDFA",
              border: "1px solid #99F6E4",
              color: "#0F766E",
              fontSize: 12,
              fontWeight: 700,
              fontFamily: "'JetBrains Mono', monospace",
            }}
          >
            GRV-20261109-0017
          </span>
        </div>

        {/* Pipeline Step 1: PII Scrubbing Gate (Always shown before embedding, spotlights at 522f) */}
        <div
          style={{
            padding: "16px 18px",
            borderRadius: 16,
            background: isPiiSpotlight ? "#ECFDF5" : "#F8FAFC",
            border: isPiiSpotlight ? "2.5px solid #0D9488" : "1.5px solid #CBD5E1",
            boxShadow: isPiiSpotlight
              ? "0 14px 30px -8px rgba(13, 148, 136, 0.28), 0 0 0 4px rgba(13, 148, 136, 0.14)"
              : "none",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Icon name="shield" size={18} color="#0D9488" />
              <span style={{ fontSize: 14, fontWeight: 800, color: "#0F766E", fontFamily: FONTS.heading }}>
                1. PII SCRUBBING GATE
              </span>
            </div>
            <span
              style={{
                padding: "3px 9px",
                borderRadius: 999,
                background: "#0D9488",
                color: "#FFFFFF",
                fontSize: 11.5,
                fontWeight: 700,
              }}
            >
              Names & Phones Removed Before Embedding
            </span>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 24px 1fr", gap: 8, alignItems: "center" }}>
            <div
              style={{
                padding: "9px 11px",
                borderRadius: 10,
                background: "#FEF2F2",
                border: "1px solid #FECACA",
                fontSize: 12,
                color: "#7F1D1D",
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              “Pranav K., 98765-43210, Station Rd potholes”
            </div>
            <div style={{ textAlign: "center", fontWeight: 800, color: "#0D9488" }}>→</div>
            <div
              style={{
                padding: "9px 11px",
                borderRadius: 10,
                background: "#FFFFFF",
                border: "1px solid #99F6E4",
                fontSize: 12,
                color: "#0F766E",
                fontFamily: "'JetBrains Mono', monospace",
                fontWeight: 700,
              }}
            >
              “[REDACTED], [PHONE], Station Rd potholes”
            </div>
          </div>
        </div>

        {/* 3 Retrieval Stages: Embeddings -> Vector Search -> Reranking */}
        <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: 14 }}>
          <svg
            width="60"
            height="270"
            style={{ position: "absolute", left: 10, top: 20, pointerEvents: "none", zIndex: 1 }}
          >
            <FlowConnector x1={18} y1={24} x2={18} y2={88} color="#0D9488" active={frame >= 140} startFrame={140} packetLoopFrames={40} strokeWidth={2.5} />
            <FlowConnector x1={18} y1={118} x2={18} y2={182} color="#0D9488" active={frame >= 185} startFrame={185} packetLoopFrames={40} strokeWidth={2.5} />
          </svg>

          {[
            {
              step: "2. Multilingual Embeddings",
              detail: "BAAI/bge-m3 / Gemini Embeddings · MR / HI / EN semantic vectors",
              tag: "grievances_v1",
              at: 136,
              icon: "globe" as const,
            },
            {
              step: "3. Vector Search (Qdrant / pgvector)",
              detail: "Cosine similarity scan across historical resolved tickets & photos",
              tag: "Top-20 Candidates",
              at: 180,
              icon: "search" as const,
            },
            {
              step: "4. Cross-Encoder Reranking",
              detail: "Re-scores by category match, location proximity & resolution clarity",
              tag: "Top-5 Evidence Pack",
              at: 225,
              icon: "layers" as const,
            },
          ].map((stage) => {
            const lit = frame >= stage.at;
            return (
              <div
                key={stage.step}
                style={{
                  position: "relative",
                  zIndex: 2,
                  padding: "14px 16px",
                  borderRadius: 14,
                  background: lit ? "#F0FDFA" : "#F8FAFC",
                  border: `1.5px solid ${lit ? "#0D9488" : "#E2E8F0"}`,
                  display: "flex",
                  alignItems: "center",
                  gap: 14,
                }}
              >
                <div
                  style={{
                    width: 38,
                    height: 38,
                    borderRadius: 10,
                    background: lit ? "#0D9488" : "#FFFFFF",
                    border: `1.5px solid ${lit ? "#0D9488" : "#CBD5E1"}`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                  }}
                >
                  <Icon name={stage.icon} size={18} color={lit ? "#FFFFFF" : "#64748B"} />
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 16, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                    {stage.step}
                  </div>
                  <div style={{ fontSize: 13, color: "#475569", marginTop: 2 }}>{stage.detail}</div>
                </div>
                <span
                  style={{
                    padding: "4px 9px",
                    borderRadius: 8,
                    background: "#FFFFFF",
                    border: "1px solid #99F6E4",
                    color: "#0F766E",
                    fontSize: 11.5,
                    fontWeight: 700,
                    fontFamily: "'JetBrains Mono', monospace",
                  }}
                >
                  {stage.tag}
                </span>
              </div>
            );
          })}
        </div>

        {/* Index Health Tag */}
        <div
          style={{
            padding: "10px 14px",
            borderRadius: 12,
            background: "#F8FAFC",
            border: "1px solid #E2E8F0",
            display: "flex",
            justifyContent: "space-between",
            fontSize: 12.5,
            fontWeight: 600,
            color: "#475569",
          }}
        >
          <span>Collections: grievances_v1 & grievance_images_v1</span>
          <span style={{ color: "#0D9488", fontWeight: 700 }}>13 Index Health Checks Passed</span>
        </div>
      </div>

      {/* RIGHT COLUMN: Top-5 Evidence Panel + Guardrail Banner */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: showTop5 ? "2px solid #0D9488" : "1.5px solid #E2E8F0",
          borderRadius: 20,
          padding: 22,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          boxShadow: "0 12px 32px rgba(15, 23, 42, 0.06)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#0D9488", fontFamily: FONTS.heading }}>
              RETRIEVED PRECEDENT EVIDENCE PACK
            </div>
            <div style={{ fontSize: 21, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              Top-5 Similar Resolved Cases
            </div>
          </div>
          <span
            style={{
              padding: "5px 12px",
              borderRadius: 999,
              background: "#ECFDF5",
              border: "1px solid #A7F3D0",
              color: "#065F46",
              fontSize: 12.5,
              fontWeight: 700,
            }}
          >
            Illustrative Precedent Pack
          </span>
        </div>

        {/* Top-5 Evidence Rows */}
        <div style={{ display: "flex", flexDirection: "column", gap: 11, margin: "8px 0" }}>
          {TOP_5_CASES.map((item, idx) => {
            const rowDelay = 272 + idx * 18;
            const rowEnter = spring({
              frame,
              fps,
              delay: rowDelay,
              config: { mass: 0.65, damping: 14, stiffness: 130 },
            });
            return (
              <div
                key={item.id}
                style={{
                  padding: "12px 16px",
                  borderRadius: 14,
                  background: idx === 0 ? "#F0FDFA" : "#F8FAFC",
                  border: idx === 0 ? "1.5px solid #5EEAD4" : "1px solid #E2E8F0",
                  display: "grid",
                  gridTemplateColumns: "92px 1fr 130px 92px",
                  alignItems: "center",
                  gap: 14,
                  opacity: Math.max(0.2, rowEnter),
                  transform: `translateY(${(1 - rowEnter) * 10}px)`,
                }}
              >
                <span
                  style={{
                    fontFamily: "'JetBrains Mono', monospace",
                    fontSize: 14,
                    fontWeight: 800,
                    color: "#0F766E",
                  }}
                >
                  {item.id}
                </span>

                <div>
                  <div style={{ fontSize: 14.5, fontWeight: 700, color: "#0F172A" }}>{item.title}</div>
                  <div style={{ fontSize: 12, color: "#64748B", marginTop: 2 }}>
                    Outcome: <strong style={{ color: "#15803D" }}>{item.outcome}</strong>
                  </div>
                </div>

                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, fontWeight: 700, marginBottom: 4 }}>
                    <span style={{ color: "#64748B" }}>Similarity</span>
                    <span style={{ color: "#0F766E", fontFamily: "'JetBrains Mono', monospace" }}>
                      {item.sim.toFixed(2)}
                    </span>
                  </div>
                  <ProgressBar
                    progress={item.sim * 100}
                    delay={rowDelay}
                    duration={22}
                    color="#0D9488"
                    height={7}
                  />
                </div>

                <div
                  style={{
                    padding: "6px 10px",
                    borderRadius: 10,
                    background: "#FFFFFF",
                    border: "1px solid #CBD5E1",
                    textAlign: "center",
                    fontSize: 12.5,
                    fontWeight: 700,
                    color: "#334155",
                    fontFamily: "'JetBrains Mono', monospace",
                  }}
                >
                  {item.days}
                </div>
              </div>
            );
          })}
        </div>

        {/* Non-Decisive Guardrail Banner (421..520f) */}
        <div
          style={{
            padding: "16px 20px",
            borderRadius: 16,
            background: isSupportBannerLit ? "#EFF6FF" : "#F8FAFC",
            border: isSupportBannerLit ? "2px solid #2563EB" : "1.5px solid #CBD5E1",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 14,
            boxShadow: isSupportBannerLit ? "0 10px 24px -8px rgba(37, 99, 235, 0.25)" : "none",
            transform: `scale(${0.97 + supportEnter * 0.03})`,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div
              style={{
                width: 40,
                height: 40,
                borderRadius: 12,
                background: "#2563EB",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexShrink: 0,
              }}
            >
              <Icon name="book-open" size={20} color="#FFFFFF" />
            </div>
            <div>
              <div style={{ fontSize: 17, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                Supports Decisions · Does Not Decide Alone
              </div>
              <div style={{ fontSize: 13.5, color: "#475569" }}>
                Evidence pack informs Agent 2 Policy Gate & Officer review — deterministic rules retain authority.
              </div>
            </div>
          </div>
          <span
            style={{
              padding: "6px 12px",
              borderRadius: 10,
              background: "#FFFFFF",
              border: "1px solid #93C5FD",
              color: "#1D4ED8",
              fontSize: 12,
              fontWeight: 700,
              whiteSpace: "nowrap",
            }}
          >
            Advisory Evidence Only
          </span>
        </div>
      </div>
    </div>
  );
};
