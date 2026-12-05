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
 * Panel 04C — Agent 4: Duplicate Detection & Grouping (local 0 .. 676f = scene 1235 .. 1911f)
 */

const SIGNALS = [
  { label: "Semantic", weight: "0.45", score: "0.91", at: 36, color: "#4F46E5" },
  { label: "Geographic", weight: "0.25", score: "0.94", at: 66, color: "#2563EB" },
  { label: "Temporal", weight: "0.15", score: "0.88", at: 96, color: "#0D9488" },
  { label: "Category", weight: "0.10", score: "1.00", at: 126, color: "#7C3AED" },
  { label: "Image", weight: "0.05", score: "0.82", at: 150, color: "#D97706" },
];

const TICKETS = [
  {
    id: "GRV-20261109-0017",
    citizen: "Citizen A · 10:24 AM",
    text: "Water main leaking near Gate 4",
    timeline: "Submitted → Linked → Work Order Active",
  },
  {
    id: "GRV-20261109-0019",
    citizen: "Citizen B · 10:41 AM",
    text: "Pipeline burst opposite Gate 4",
    timeline: "Submitted → Linked → Work Order Active",
  },
  {
    id: "GRV-20261109-0021",
    citizen: "Citizen C · 11:05 AM",
    text: "Water flooding Station Rd corner",
    timeline: "Submitted → Linked → Work Order Active",
  },
];

export const Panel04C_Duplicate: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [664, 676], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const meta = AGENTS_META.agent4;
  const isLinked = frame >= 188;
  const isIndividualFocus = frame >= 346;
  const isFallbackFocus = frame >= 546;

  const hubEnter = spring({
    frame,
    fps,
    delay: 188,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  const zeroDropsEnter = spring({
    frame,
    fps,
    delay: 346,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  const fallbackEnter = spring({
    frame,
    fps,
    delay: 546,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "0.95fr 1.35fr",
        gap: 24,
        opacity: Math.min(fadeIn, fadeOut),
      }}
    >
      {/* LEFT COLUMN: Spatial Map Cluster + 5 Multi-Factor Similarity Signals */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #C7D2FE",
          borderRadius: 20,
          padding: 20,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: 12,
          boxShadow: "0 10px 28px rgba(79, 70, 229, 0.08)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <Img src={staticFile(meta.badgeSvg)} style={{ width: 42, height: 42 }} />
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: meta.color, fontFamily: FONTS.heading }}>
              AGENT 4 · MULTI-FACTOR SIMILARITY
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              3 Nearby Water Leakage Reports
            </div>
          </div>
        </div>

        {/* Light City Map Cluster Visual */}
        <div
          style={{
            position: "relative",
            height: 228,
            borderRadius: 16,
            overflow: "hidden",
            border: "1.5px solid #CBD5E1",
            background: "#F8FAFC",
          }}
        >
          <Img
            src={staticFile("assets/svg/city-map-backdrop.svg")}
            style={{ width: "100%", height: "100%", objectFit: "cover", opacity: 0.9 }}
          />
          {/* Cluster Geo Radius Ring */}
          <div
            style={{
              position: "absolute",
              left: "50%",
              top: "52%",
              width: 158,
              height: 158,
              borderRadius: 999,
              transform: "translate(-50%, -50%)",
              background: "rgba(79, 70, 229, 0.12)",
              border: "2px dashed #4F46E5",
            }}
          />
          {/* 3 Complaint Pins */}
          {[
            { label: "0017", x: "42%", y: "44%" },
            { label: "0019", x: "55%", y: "48%" },
            { label: "0021", x: "48%", y: "62%" },
          ].map((pin) => (
            <div
              key={pin.label}
              style={{
                position: "absolute",
                left: pin.x,
                top: pin.y,
                transform: "translate(-50%, -50%)",
                padding: "4px 9px",
                borderRadius: 999,
                background: "#4F46E5",
                color: "#FFFFFF",
                border: "2px solid #FFFFFF",
                boxShadow: "0 4px 12px rgba(79, 70, 229, 0.35)",
                fontSize: 11,
                fontWeight: 800,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              💧 #{pin.label}
            </div>
          ))}
          <div
            style={{
              position: "absolute",
              bottom: 10,
              left: 12,
              padding: "4px 10px",
              borderRadius: 8,
              background: "rgba(255,255,255,0.95)",
              border: "1px solid #CBD5E1",
              fontSize: 11.5,
              fontWeight: 700,
              color: "#0F172A",
            }}
          >
            Ward 4 · Station Road · 50m Geo Cluster
          </div>
        </div>

        {/* 5 Multi-Factor Signals */}
        <div
          style={{
            padding: 14,
            borderRadius: 16,
            background: "#F8FAFC",
            border: "1px solid #E2E8F0",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12.5, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
              5-SIGNAL COMPOSITE SCORE
            </span>
            <span
              style={{
                padding: "3px 9px",
                borderRadius: 8,
                background: "#EEF2FF",
                color: "#4338CA",
                fontSize: 12,
                fontWeight: 800,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              Score = 0.88 (≥ 0.85)
            </span>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 8 }}>
            {SIGNALS.map((sig) => {
              const lit = frame >= sig.at;
              return (
                <div
                  key={sig.label}
                  style={{
                    padding: "9px 6px",
                    borderRadius: 12,
                    background: lit ? "#FFFFFF" : "#F1F5F9",
                    border: `1.5px solid ${lit ? sig.color : "#E2E8F0"}`,
                    textAlign: "center",
                    boxShadow: lit ? `0 6px 14px -6px ${sig.color}33` : "none",
                  }}
                >
                  <div style={{ fontSize: 11, fontWeight: 700, color: lit ? sig.color : "#64748B" }}>
                    {sig.label}
                  </div>
                  <div
                    style={{
                      fontSize: 15,
                      fontWeight: 800,
                      color: "#0F172A",
                      fontFamily: "'JetBrains Mono', monospace",
                      marginTop: 2,
                    }}
                  >
                    {sig.score}
                  </div>
                  <div style={{ fontSize: 10, color: "#64748B", fontWeight: 600 }}>w={sig.weight}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* RIGHT COLUMN: Individual Tickets Retained + Incident Hub + Confidence Fallback */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          gap: 0,
          position: "relative",
        }}
      >
        {/* TOP: Common Incident Hub (188f+) */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: isLinked ? "2px solid #4F46E5" : "1.5px solid #E2E8F0",
            borderRadius: 20,
            padding: "16px 22px",
            boxShadow: isLinked
              ? "0 14px 30px -10px rgba(79, 70, 229, 0.18)"
              : "0 6px 18px rgba(15,23,42,0.04)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            opacity: isLinked ? 0.35 + hubEnter * 0.65 : 0.45,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                width: 48,
                height: 48,
                borderRadius: 14,
                background: "#4F46E5",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Icon name="layers" size={24} color="#FFFFFF" />
            </div>
            <div>
              <div style={{ fontSize: 12, fontWeight: 800, color: "#4F46E5", fontFamily: FONTS.heading }}>
                LINKED COMMON INCIDENT
              </div>
              <div
                style={{
                  fontSize: 22,
                  fontWeight: 700,
                  color: "#0F172A",
                  fontFamily: "'JetBrains Mono', monospace",
                }}
              >
                INC-20261109-0042
              </div>
              <div style={{ fontSize: 13, color: "#475569" }}>
                Water Supply → Pipe Leakage · 3 Linked Tickets
              </div>
            </div>
          </div>

          <div
            style={{
              padding: "11px 18px",
              borderRadius: 14,
              background: "#F0FDF4",
              border: "1.5px solid #86EFAC",
              textAlign: "right",
            }}
          >
            <div style={{ fontSize: 11.5, fontWeight: 800, color: "#15803D" }}>COORDINATED DISPATCH</div>
            <div style={{ fontSize: 18, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
              1 PWD Work Order
            </div>
            <div style={{ fontSize: 12, color: "#475569" }}>Prevents 3 duplicate field trips</div>
          </div>
        </div>

        {/* Dedicated Clean Vertical Connector Bridge between Ticket Cards and Common Incident Hub */}
        <div style={{ height: 32, width: "100%", flexShrink: 0 }}>
          <svg width="100%" height="32" viewBox="0 0 960 32" preserveAspectRatio="none">
            {[160, 480, 800].map((cx, idx) => (
              <FlowConnector
                key={cx}
                x1={cx}
                y1={30}
                x2={cx}
                y2={3}
                color="#4F46E5"
                active={isLinked}
                startFrame={192 + idx * 10}
                packetLoopFrames={38}
                strokeWidth={2.6}
              />
            ))}
          </svg>
        </div>

        {/* MIDDLE: 3 Individual Ticket Cards Kept Intact */}
        <div
          style={{
            position: "relative",
            backgroundColor: "#FFFFFF",
            border: isIndividualFocus ? "2px solid #16A34A" : "1.5px solid #E2E8F0",
            borderRadius: 20,
            padding: "16px 20px",
            flex: 1,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
            marginBottom: 14,
            boxShadow: isIndividualFocus
              ? "0 14px 32px -10px rgba(22, 163, 74, 0.16)"
              : "0 6px 18px rgba(15, 23, 42, 0.04)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
            <span
              style={{
                padding: "5px 12px",
                borderRadius: 999,
                background: isIndividualFocus ? "#DCFCE7" : "#EEF2FF",
                border: `1.5px solid ${isIndividualFocus ? "#86EFAC" : "#C7D2FE"}`,
                color: isIndividualFocus ? "#15803D" : "#4338CA",
                fontSize: 13,
                fontWeight: 800,
                fontFamily: FONTS.heading,
                transform: `scale(${0.98 + zeroDropsEnter * 0.02})`,
              }}
            >
              ✓ ZERO SILENT DROPS · Never Deleted or Merged
            </span>
            <span style={{ fontSize: 12.5, fontWeight: 600, color: "#475569" }}>
              Every citizen keeps own ID, timeline & notifications
            </span>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 14, flex: 1 }}>
            {TICKETS.map((t, idx) => {
              const cardLit = frame >= 352 + idx * 18;
              return (
                <div
                  key={t.id}
                  style={{
                    padding: "14px 14px",
                    borderRadius: 14,
                    background: cardLit ? "#F0FDF4" : "#F8FAFC",
                    border: cardLit ? "2px solid #16A34A" : "1.5px solid #CBD5E1",
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                    gap: 10,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                    <div>
                      <div
                        style={{
                          fontFamily: "'JetBrains Mono', monospace",
                          fontSize: 13.5,
                          fontWeight: 800,
                          color: "#0F172A",
                        }}
                      >
                        {t.id}
                      </div>
                      <div style={{ fontSize: 11.5, fontWeight: 600, color: "#4F46E5", marginTop: 2 }}>
                        {t.citizen}
                      </div>
                    </div>
                    <span
                      style={{
                        padding: "2px 7px",
                        borderRadius: 6,
                        background: "#FFFFFF",
                        border: "1px solid #C7D2FE",
                        color: "#4338CA",
                        fontSize: 10,
                        fontWeight: 800,
                        fontFamily: "'JetBrains Mono', monospace",
                      }}
                    >
                      OWN ID
                    </span>
                  </div>

                  <div
                    style={{
                      padding: "10px 11px",
                      borderRadius: 10,
                      background: "#FFFFFF",
                      border: "1px solid #E2E8F0",
                      fontSize: 13,
                      fontWeight: 600,
                      color: "#334155",
                      lineHeight: 1.4,
                    }}
                  >
                    “{t.text}”
                  </div>

                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        fontSize: 11,
                        fontWeight: 600,
                        color: "#475569",
                      }}
                    >
                      <span>Linked to INC-0042</span>
                      <span style={{ color: "#15803D", fontWeight: 700 }}>Alerts On</span>
                    </div>
                    <div
                      style={{
                        padding: "6px 8px",
                        borderRadius: 8,
                        background: "#FFFFFF",
                        border: "1px solid #86EFAC",
                        fontSize: 11,
                        fontWeight: 700,
                        color: "#15803D",
                      }}
                    >
                      ● {t.timeline}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* BOTTOM: Fallback Branch when Confidence Is Insufficient (546f+) */}
        <div
          style={{
            backgroundColor: isFallbackFocus ? "#FFFBEB" : "#FFFFFF",
            border: isFallbackFocus ? "2px solid #D97706" : "1.5px solid #E2E8F0",
            borderRadius: 18,
            padding: "14px 20px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            boxShadow: isFallbackFocus ? "0 10px 24px -8px rgba(217, 119, 6, 0.25)" : "none",
            opacity: isFallbackFocus ? 0.35 + fallbackEnter * 0.65 : 0.55,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div
              style={{
                width: 38,
                height: 38,
                borderRadius: 10,
                background: "#FEF3C7",
                border: "1px solid #F59E0B",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Icon name="eye" size={18} color="#B45309" />
            </div>
            <div>
              <div style={{ fontSize: 15, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                Uncertain Confidence Branch (Score 0.65 – 0.84)
              </div>
              <div style={{ fontSize: 13, color: "#475569" }}>
                Insufficient Confidence → <strong>Suggestion for Human Review</strong> (never forced auto-link)
              </div>
            </div>
          </div>

          <span
            style={{
              padding: "7px 14px",
              borderRadius: 10,
              background: "#FFFFFF",
              border: "1.5px solid #D97706",
              color: "#B45309",
              fontSize: 13,
              fontWeight: 700,
              whiteSpace: "nowrap",
            }}
          >
            Officer Confirms or Splits
          </span>
        </div>
      </div>
    </div>
  );
};
