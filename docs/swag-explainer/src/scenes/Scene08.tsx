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
import { SceneShell } from "../components/swag";
import { appConfig, civicTypography } from "../app-config";
import { FONTS } from "../fonts";

const BEFORE_ITEMS = [
  "Repetitive manual intake",
  "Fragmented complaint records",
  "Separate handling of related complaints",
  "Reactive deadline management",
  "Limited decision visibility",
  "Difficult accountability",
];

const WITH_VOICE2FIX_ITEMS = [
  "Conversational multilingual reporting",
  "Structured & validated records",
  "Incident-level coordination with individual ticket preservation",
  "Proactive SLA-risk alerts",
  "Evidence-supported decisions",
  "Controlled execution & audit trails",
  "Citizen confirmation & dispute loop",
];

const STAKEHOLDERS = [
  { id: "citizens", label: "Citizens", sub: "Clearer Feedback Journey", start: 304, end: 379, color: "#7C3AED" },
  { id: "officers", label: "Officers", sub: "Evidence & Visibility", start: 380, end: 459, color: "#2563EB" },
  { id: "supervisors", label: "Supervisors", sub: "Early Warning Signals", start: 460, end: 524, color: "#D97706" },
  { id: "admins", label: "Administrators", sub: "Auditable Records", start: 525, end: 795, color: "#16A34A" },
];

export const Scene08: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Map incident clustering animation (304f..380f)
  const clusterProgress = interpolate(frame, [320, 370], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const radarPulse = frame >= 460 ? 0.5 + 0.5 * Math.sin(frame * 0.22) : 0;

  return (
    <AbsoluteFill>
      <AmbientBackground brand={appConfig.brand} variant="light" />

      {/* Sound cues aligned with map pins, alerts, and conclusion */}
      <Sequence from={12} durationInFrames={34}>
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={304} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={380} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={460} durationInFrames={44}>
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.22} />
      </Sequence>
      <Sequence from={525} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.26} />
      </Sequence>
      <Sequence from={672} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.26} />
      </Sequence>

      <SceneShell
        eyebrow="Practical Impact & Outcomes"
        eyebrowColor="#16A34A"
        title="From Fragmented Queues to Accountable Civic Workflows"
        subtitle="Connected coordination for citizens, officers, supervisors, and public administrators"
        immediate
        rightBadge={
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "7px 14px",
              borderRadius: 999,
              backgroundColor: "#F0FDF4",
              border: "1.5px solid #86EFAC",
              fontSize: 12.5,
              fontWeight: 700,
              color: "#15803D",
              fontFamily: civicTypography.monoFont,
            }}
          >
            Expected Operational Visibility · Deployment KPIs
          </div>
        }
      >
        <div style={{ display: "flex", gap: 28, width: "100%", height: 768 }}>
          {/* Left Side: Before vs With Voice2Fix Comparison Cards (764px) */}
          <div style={{ width: 764, height: 768, display: "flex", gap: 16 }}>
            {/* BEFORE CARD */}
            <FadeIn delay={6} direction="up" distance={18} style={{ width: 356, height: "100%" }}>
              <div
                style={{
                  height: "100%",
                  borderRadius: 18,
                  backgroundColor: "#FFFFFF",
                  border: "2px solid #FECACA",
                  boxShadow: "0 8px 24px rgba(15, 23, 42, 0.05)",
                  padding: "20px 18px",
                  display: "flex",
                  flexDirection: "column",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
                  <span
                    style={{
                      fontSize: 12,
                      fontWeight: 800,
                      letterSpacing: "0.08em",
                      color: "#DC2626",
                      backgroundColor: "#FEF2F2",
                      border: "1px solid #FECACA",
                      padding: "4px 10px",
                      borderRadius: 999,
                      fontFamily: FONTS.heading,
                      whiteSpace: "nowrap",
                    }}
                  >
                    BEFORE VOICE2FIX
                  </span>
                  <Icon name="x" size={20} color="#DC2626" />
                </div>
                <h3
                  style={{
                    margin: "0 0 14px 0",
                    fontSize: 21,
                    fontWeight: 800,
                    color: "#0F172A",
                    fontFamily: FONTS.heading,
                  }}
                >
                  Traditional Portals
                </h3>

                <div style={{ display: "flex", flexDirection: "column", gap: 13, flex: 1 }}>
                  {BEFORE_ITEMS.map((item, idx) => {
                    const enter = spring({
                      frame,
                      fps,
                      delay: 14 + idx * 14,
                      config: { mass: 0.7, damping: 14, stiffness: 120 },
                    });
                    return (
                      <div
                        key={item}
                        style={{
                          display: "flex",
                          alignItems: "flex-start",
                          gap: 10,
                          padding: "12px 12px",
                          borderRadius: 12,
                          backgroundColor: "#FEF2F2",
                          border: "1px solid #FECACA",
                          opacity: enter,
                          transform: `translateY(${(1 - enter) * 10}px)`,
                        }}
                      >
                        <div
                          style={{
                            width: 22,
                            height: 22,
                            borderRadius: "50%",
                            backgroundColor: "#DC2626",
                            color: "#FFFFFF",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            flexShrink: 0,
                            marginTop: 1,
                          }}
                        >
                          <Icon name="x" size={12} strokeWidth={3} />
                        </div>
                        <span
                          style={{
                            fontSize: 14.5,
                            fontWeight: 600,
                            color: "#7F1D1D",
                            lineHeight: 1.35,
                          }}
                        >
                          {item}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </FadeIn>

            {/* WITH VOICE2FIX CARD */}
            <FadeIn delay={14} direction="up" distance={18} style={{ width: 392, height: "100%" }}>
              <div
                style={{
                  height: "100%",
                  borderRadius: 18,
                  backgroundColor: "#FFFFFF",
                  border: "2px solid #86EFAC",
                  boxShadow: "0 14px 32px -8px rgba(22, 163, 74, 0.16)",
                  padding: "20px 18px",
                  display: "flex",
                  flexDirection: "column",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
                  <span
                    style={{
                      fontSize: 12,
                      fontWeight: 800,
                      letterSpacing: "0.08em",
                      color: "#15803D",
                      backgroundColor: "#DCFCE7",
                      border: "1px solid #86EFAC",
                      padding: "4px 10px",
                      borderRadius: 999,
                      fontFamily: FONTS.heading,
                      whiteSpace: "nowrap",
                    }}
                  >
                    WITH VOICE2FIX
                  </span>
                  <Icon name="check" size={20} color="#16A34A" strokeWidth={2.5} />
                </div>
                <h3
                  style={{
                    margin: "0 0 14px 0",
                    fontSize: 21,
                    fontWeight: 800,
                    color: "#0F172A",
                    fontFamily: FONTS.heading,
                  }}
                >
                  Agentic Redressal
                </h3>

                <div style={{ display: "flex", flexDirection: "column", gap: 10, flex: 1, justifyContent: "space-between" }}>
                  {WITH_VOICE2FIX_ITEMS.map((item, idx) => {
                    const enter = spring({
                      frame,
                      fps,
                      delay: 40 + idx * 18,
                      config: { mass: 0.7, damping: 14, stiffness: 120 },
                    });
                    return (
                      <div
                        key={item}
                        style={{
                          display: "flex",
                          alignItems: "flex-start",
                          gap: 10,
                          padding: "10px 12px",
                          borderRadius: 12,
                          backgroundColor: "#F0FDF4",
                          border: "1px solid #BBF7D0",
                          opacity: enter,
                          transform: `translateY(${(1 - enter) * 10}px)`,
                        }}
                      >
                        <div
                          style={{
                            width: 22,
                            height: 22,
                            borderRadius: "50%",
                            backgroundColor: "#16A34A",
                            color: "#FFFFFF",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            flexShrink: 0,
                            marginTop: 1,
                          }}
                        >
                          <Icon name="check" size={12} strokeWidth={3} />
                        </div>
                        <span
                          style={{
                            fontSize: 14,
                            fontWeight: 700,
                            color: "#065F46",
                            lineHeight: 1.32,
                          }}
                        >
                          {item}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </FadeIn>
          </div>

          {/* Right Side: Stakeholder Pills + City Impact Map + Officer Operational Overview (992px) */}
          <div
            style={{
              flex: 1,
              height: 768,
              display: "flex",
              flexDirection: "column",
              gap: 12,
            }}
          >
            {/* 4 Stakeholder Callout Pills */}
            <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 10, height: 54 }}>
              {STAKEHOLDERS.map((s) => {
                const active = frame >= s.start && frame <= s.end;
                const reached = frame >= s.start;
                return (
                  <div
                    key={s.id}
                    style={{
                      borderRadius: 12,
                      backgroundColor: active ? `${s.color}14` : "#FFFFFF",
                      border: `2px solid ${active ? s.color : reached ? "#CBD5E1" : "#E2E8F0"}`,
                      padding: "6px 12px",
                      display: "flex",
                      flexDirection: "column",
                      justifyContent: "center",
                      opacity: reached ? 1 : 0.55,
                    }}
                  >
                    <div
                      style={{
                        fontSize: 13,
                        fontWeight: 800,
                        color: active ? s.color : "#0F172A",
                        fontFamily: FONTS.heading,
                      }}
                    >
                      {s.label}
                    </div>
                    <div style={{ fontSize: 11, fontWeight: 600, color: "#475569" }}>{s.sub}</div>
                  </div>
                );
              })}
            </div>

            {/* Top Right: Animated City Impact Map */}
            <FadeIn delay={20} direction="up" distance={16}>
              <div
                style={{
                  height: 362,
                  borderRadius: 18,
                  backgroundColor: "#FFFFFF",
                  border: "1.5px solid #CBD5E1",
                  boxShadow: "0 10px 28px rgba(15, 23, 42, 0.06)",
                  overflow: "hidden",
                  position: "relative",
                }}
              >
                <Img
                  src={staticFile("assets/svg/city-map-backdrop.svg")}
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    opacity: 0.92,
                  }}
                />

                {/* Top Overlay Pill */}
                <div
                  style={{
                    position: "absolute",
                    top: 12,
                    left: 14,
                    right: 14,
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                  }}
                >
                  <span
                    style={{
                      backgroundColor: "rgba(255,255,255,0.95)",
                      border: "1px solid #CBD5E1",
                      padding: "5px 12px",
                      borderRadius: 999,
                      fontSize: 12,
                      fontWeight: 800,
                      color: "#0F172A",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    City Incident Clustering Map · Illustrative Topology
                  </span>
                  <span
                    style={{
                      backgroundColor: "#EEF2FF",
                      border: "1.5px solid #4F46E5",
                      padding: "5px 12px",
                      borderRadius: 999,
                      fontSize: 12,
                      fontWeight: 800,
                      color: "#4338CA",
                      fontFamily: civicTypography.monoFont,
                      opacity: clusterProgress,
                    }}
                  >
                    INC-0042 · Individual Tickets Preserved
                  </span>
                </div>

                {/* Cluster Halo around the 3 related Water Leak pins */}
                <div
                  style={{
                    position: "absolute",
                    left: 255,
                    top: 112,
                    width: 310,
                    height: 185,
                    borderRadius: "50%",
                    backgroundColor: "rgba(79, 70, 229, 0.11)",
                    border: "2.5px dashed #4F46E5",
                    transform: `scale(${0.7 + clusterProgress * 0.3})`,
                    opacity: clusterProgress,
                  }}
                />
                <div
                  style={{
                    position: "absolute",
                    left: 410,
                    top: 297,
                    transform: `translate(-50%, -50%) scale(${0.8 + clusterProgress * 0.2})`,
                    opacity: clusterProgress,
                    backgroundColor: "#4F46E5",
                    color: "#FFFFFF",
                    fontSize: 11.5,
                    fontWeight: 800,
                    padding: "4px 12px",
                    borderRadius: 999,
                    fontFamily: civicTypography.monoFont,
                    boxShadow: "0 6px 16px rgba(79, 70, 229, 0.32)",
                  }}
                >
                  INC-0042 · Grouped Incident
                </div>

                {/* 3 Separate Citizen Tickets grouped into INC-0042 (never merged/deleted) */}
                {[
                  { id: "#GRV-0042", x: 300, y: 150, delay: 304 },
                  { id: "#GRV-0043", x: 455, y: 135, delay: 323 },
                  { id: "#GRV-0044", x: 385, y: 228, delay: 341 },
                ].map((pin) => {
                  const pinEnter = spring({
                    frame,
                    fps,
                    delay: pin.delay,
                    config: { mass: 0.6, damping: 12, stiffness: 150 },
                  });
                  return (
                    <div
                      key={pin.id}
                      style={{
                        position: "absolute",
                        left: pin.x,
                        top: pin.y,
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                        transform: `translate(-50%, -50%) scale(${pinEnter})`,
                        opacity: pinEnter,
                      }}
                    >
                      <div
                        style={{
                          width: 42,
                          height: 42,
                          borderRadius: "50%",
                          backgroundColor: "#FFFFFF",
                          border: "2.5px solid #0284C7",
                          boxShadow: "0 6px 14px rgba(2, 132, 199, 0.25)",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                          padding: 4,
                        }}
                      >
                        <Img
                          src={staticFile("assets/svg/issue-leaking-pipeline.svg")}
                          style={{ width: 32, height: 32 }}
                        />
                      </div>
                      <span
                        style={{
                          backgroundColor: "#FFFFFF",
                          border: "1.5px solid #4F46E5",
                          color: "#312E81",
                          fontSize: 11.5,
                          fontWeight: 800,
                          padding: "3px 8px",
                          borderRadius: 8,
                          fontFamily: civicTypography.monoFont,
                          boxShadow: "0 4px 10px rgba(15,23,42,0.08)",
                        }}
                      >
                        {pin.id}
                      </span>
                    </div>
                  );
                })}

                {/* Additional Civic Pins: Pothole & Unlit Streetlight with Early SLA Warning */}
                {[
                  {
                    id: "Pothole · Early SLA Alert",
                    svg: "assets/svg/issue-pothole-road.svg",
                    x: 735,
                    y: 170,
                    border: "#D97706",
                    alert: true,
                  },
                  {
                    id: "Streetlight · Monitored",
                    svg: "assets/svg/issue-unlit-streetlight.svg",
                    x: 135,
                    y: 235,
                    border: "#64748B",
                    alert: false,
                  },
                ].map((other) => (
                  <div
                    key={other.id}
                    style={{
                      position: "absolute",
                      left: other.x,
                      top: other.y,
                      transform: "translate(-50%, -50%)",
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                    }}
                  >
                    {other.alert && frame >= 460 && (
                      <div
                        style={{
                          position: "absolute",
                          left: 20,
                          top: 20,
                          width: 44 + radarPulse * 24,
                          height: 44 + radarPulse * 24,
                          borderRadius: "50%",
                          border: "2px solid #D97706",
                          opacity: 1 - radarPulse * 0.7,
                          transform: "translate(-50%, -50%)",
                        }}
                      />
                    )}
                    <div
                      style={{
                        width: 40,
                        height: 40,
                        borderRadius: "50%",
                        backgroundColor: "#FFFFFF",
                        border: `2px solid ${other.border}`,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        padding: 4,
                      }}
                    >
                      <Img src={staticFile(other.svg)} style={{ width: 28, height: 28 }} />
                    </div>
                    <span
                      style={{
                        backgroundColor: other.alert && frame >= 460 ? "#FFFBEB" : "#FFFFFF",
                        border: `1px solid ${other.alert && frame >= 460 ? "#D97706" : "#CBD5E1"}`,
                        color: other.alert && frame >= 460 ? "#B45309" : "#334155",
                        fontSize: 11,
                        fontWeight: 700,
                        padding: "3px 8px",
                        borderRadius: 8,
                      }}
                    >
                      {other.id}
                    </span>
                  </div>
                ))}
              </div>
            </FadeIn>

            {/* Bottom Right: Qualitative Officer Operational Overview Panel (ZERO fabricated stats!) */}
            <div
              style={{
                flex: 1,
                borderRadius: 18,
                backgroundColor: "#FFFFFF",
                border: "1.5px solid #CBD5E1",
                boxShadow: "0 10px 28px rgba(15, 23, 42, 0.05)",
                padding: "14px 18px",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <div
                    style={{
                      fontSize: 11.5,
                      fontWeight: 800,
                      color: "#2563EB",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      fontFamily: FONTS.heading,
                    }}
                  >
                    Officer Operational Overview Panel
                  </div>
                  <div style={{ fontSize: 17, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                    Operational Visibility &amp; Service Trends (Qualitative View)
                  </div>
                </div>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 700,
                    color: "#475569",
                    backgroundColor: "#F8FAFC",
                    border: "1px solid #E2E8F0",
                    padding: "4px 10px",
                    borderRadius: 999,
                    fontFamily: civicTypography.monoFont,
                  }}
                >
                  Illustrative Operational View
                </span>
              </div>

              {/* 5 Qualitative Operational Cards */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
                {/* 1. Open Cases */}
                <div
                  style={{
                    backgroundColor: "#F8FAFC",
                    border: "1px solid #E2E8F0",
                    borderRadius: 12,
                    padding: 12,
                  }}
                >
                  <div style={{ fontSize: 12.5, fontWeight: 800, color: "#0F172A", marginBottom: 8 }}>
                    1. Open Cases Pipeline
                  </div>
                  <div style={{ display: "flex", gap: 4, height: 10, borderRadius: 6, overflow: "hidden", marginBottom: 8 }}>
                    <div style={{ flex: 2, backgroundColor: "#7C3AED" }} />
                    <div style={{ flex: 3, backgroundColor: "#2563EB" }} />
                    <div style={{ flex: 3, backgroundColor: "#0D9488" }} />
                    <div style={{ flex: 2, backgroundColor: "#16A34A" }} />
                  </div>
                  <div style={{ fontSize: 11.5, color: "#475569", lineHeight: 1.4 }}>
                    Draft → Queue → Assigned → Confirm Loop (Tracked per ticket)
                  </div>
                </div>

                {/* 2. Department Workload */}
                <div
                  style={{
                    backgroundColor: "#F8FAFC",
                    border: "1px solid #E2E8F0",
                    borderRadius: 12,
                    padding: 12,
                  }}
                >
                  <div style={{ fontSize: 12.5, fontWeight: 800, color: "#0F172A", marginBottom: 7 }}>
                    2. Department Workload
                  </div>
                  {[
                    { d: "Public Works", w: "82%", col: "#D97706", tag: "Elevated" },
                    { d: "Water / PHE", w: "58%", col: "#2563EB", tag: "Active" },
                    { d: "Electrical", w: "36%", col: "#16A34A", tag: "Normal" },
                  ].map((bar) => (
                    <div key={bar.d} style={{ marginBottom: 5 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, fontWeight: 600 }}>
                        <span style={{ color: "#334155" }}>{bar.d}</span>
                        <span style={{ color: bar.col }}>{bar.tag}</span>
                      </div>
                      <div style={{ height: 5, backgroundColor: "#E2E8F0", borderRadius: 4, marginTop: 2 }}>
                        <div style={{ width: bar.w, height: "100%", backgroundColor: bar.col, borderRadius: 4 }} />
                      </div>
                    </div>
                  ))}
                </div>

                {/* 3. Risk Levels */}
                <div
                  style={{
                    backgroundColor: frame >= 460 && frame <= 524 ? "#FFFBEB" : "#F8FAFC",
                    border: `1.5px solid ${frame >= 460 && frame <= 524 ? "#D97706" : "#E2E8F0"}`,
                    borderRadius: 12,
                    padding: 12,
                  }}
                >
                  <div style={{ fontSize: 12.5, fontWeight: 800, color: "#0F172A", marginBottom: 8 }}>
                    3. Risk Levels (Agent 5)
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    {[
                      { label: "At Risk · Early Escalation", dot: "#DC2626", bg: "#FEE2E2", col: "#991B1B" },
                      { label: "Watchlist · Stagnation Alert", dot: "#D97706", bg: "#FEF3C7", col: "#92400E" },
                      { label: "On Track · Within SLA", dot: "#16A34A", bg: "#DCFCE7", col: "#166534" },
                    ].map((r) => (
                      <div
                        key={r.label}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: 6,
                          fontSize: 11,
                          fontWeight: 700,
                          backgroundColor: r.bg,
                          color: r.col,
                          padding: "4px 8px",
                          borderRadius: 7,
                        }}
                      >
                        <span style={{ width: 7, height: 7, borderRadius: "50%", backgroundColor: r.dot }} />
                        <span>{r.label}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Bottom row inside panel: 4. Recurring Issue Hotspots & 5. Resolution & Dispute Trends */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
                <div
                  style={{
                    backgroundColor: "#F8FAFC",
                    border: "1px solid #E2E8F0",
                    borderRadius: 12,
                    padding: "10px 13px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <div>
                    <div style={{ fontSize: 12.5, fontWeight: 800, color: "#0F172A" }}>
                      4. Recurring Issue Hotspots
                    </div>
                    <div style={{ fontSize: 11.5, color: "#475569", marginTop: 2 }}>
                      Vishnupuri Gate 4 (Water Main) · Station Road (Asphalt)
                    </div>
                  </div>
                  <span
                    style={{
                      fontSize: 11,
                      fontWeight: 800,
                      backgroundColor: "#FEF3C7",
                      color: "#B45309",
                      padding: "4px 9px",
                      borderRadius: 999,
                      flexShrink: 0,
                    }}
                  >
                    Chronic Flag
                  </span>
                </div>

                <div
                  style={{
                    backgroundColor: "#F8FAFC",
                    border: "1px solid #E2E8F0",
                    borderRadius: 12,
                    padding: "10px 13px",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <div>
                    <div style={{ fontSize: 12.5, fontWeight: 800, color: "#0F172A" }}>
                      5. Resolution &amp; Dispute Trends
                    </div>
                    <div style={{ fontSize: 11.5, color: "#475569", marginTop: 2 }}>
                      Dept Work Done → Citizen Confirm or Reopen to Human Review
                    </div>
                  </div>
                  <span
                    style={{
                      fontSize: 11,
                      fontWeight: 800,
                      backgroundColor: "#DCFCE7",
                      color: "#15803D",
                      padding: "4px 9px",
                      borderRadius: 999,
                      flexShrink: 0,
                    }}
                  >
                    Closed Loop
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </SceneShell>
    </AbsoluteFill>
  );
};
