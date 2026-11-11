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
  AnimatedCursor,
  BrowserFrame,
  FadeIn,
  FloatingCard,
  Icon,
} from "../components/appshot";
import { SceneShell } from "../components/swag";
import { appConfig } from "../app-config";
import { FONTS } from "../fonts";

/**
 * Scene 01 — Problem Statement (0 .. 1097 frames = 36.57s @ 30fps)
 *
 * Synced to `docs/cue-sheet.md`:
 * - Phase 1 (  0..272f): Everyday civic issues (roads, water, sanitation, streetlights, public services)
 * - Phase 2 (273..562f): Citizen facing traditional rigid portal -> #REQ-4091 stagnant state
 * - Phase 3 (563..849f): Officer's fragmented workflow (disconnected channels, ungrouped reports, manual routing, late deadline)
 * - Phase 4 (850..1097f): Editorial closing thesis ("Reporting is only the beginning." / "Every complaint deserves an accountable resolution.")
 */

const PHASE_1_END = 274;
const PHASE_2_START = 274;
const PHASE_2_END = 563;
const PHASE_3_START = 563;
const PHASE_3_END = 850;
const PHASE_4_START = 850;

const phaseOpacity = (frame: number, start: number, end: number, isFirst = false, isLast = false) => {
  const fadeIn = isFirst
    ? 1
    : interpolate(frame, [start - 4, start + 10], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
  const fadeOut = isLast
    ? 1
    : interpolate(frame, [end - 12, end], [1, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
  return Math.min(fadeIn, fadeOut);
};

const SanitationIssueSvg: React.FC = () => (
  <svg viewBox="0 0 160 160" width="124" height="124" fill="none">
    <rect x="14" y="122" width="132" height="22" rx="11" fill="#F1F5F9" stroke="#CBD5E1" strokeWidth="1.5" />
    {/* Overflow bags */}
    <ellipse cx="44" cy="116" rx="18" ry="13" fill="#CBD5E1" stroke="#64748B" strokeWidth="2" />
    <ellipse cx="114" cy="117" rx="17" ry="12" fill="#94A3B8" stroke="#475569" strokeWidth="2" />
    {/* Civic Waste Bin */}
    <path d="M52 54 H108 L102 120 H58 L52 54 Z" fill="#0D9488" stroke="#0F766E" strokeWidth="2.2" />
    <line x1="68" y1="68" x2="70" y2="110" stroke="#99F6E4" strokeWidth="2.5" strokeLinecap="round" />
    <line x1="80" y1="68" x2="80" y2="110" stroke="#99F6E4" strokeWidth="2.5" strokeLinecap="round" />
    <line x1="92" y1="68" x2="90" y2="110" stroke="#99F6E4" strokeWidth="2.5" strokeLinecap="round" />
    {/* Tilted Lid & Overflow */}
    <rect x="46" y="42" width="68" height="10" rx="4" transform="rotate(-8 46 42)" fill="#14B8A6" stroke="#0F766E" strokeWidth="2" />
    <circle cx="72" cy="40" r="8" fill="#E2E8F0" stroke="#64748B" strokeWidth="1.8" />
    <circle cx="90" cy="43" r="9" fill="#CBD5E1" stroke="#64748B" strokeWidth="1.8" />
    {/* Vector Pill */}
    <g transform="translate(10, 10)">
      <rect width="98" height="24" rx="12" fill="#F0FDFA" stroke="#0D9488" strokeWidth="1.5" />
      <circle cx="17" cy="12" r="4.5" fill="#0D9488" />
      <text
        x="59"
        y="15.5"
        fontFamily="system-ui, sans-serif"
        fontWeight="800"
        fontSize="9.5"
        fill="#0F766E"
        textAnchor="middle"
        letterSpacing="0.4"
      >
        SANITATION
      </text>
    </g>
  </svg>
);

export const Scene01: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { brand } = appConfig;

  const isPhase1 = frame < PHASE_1_END + 6;
  const isPhase2 = frame >= PHASE_2_START - 6 && frame < PHASE_2_END + 6;
  const isPhase3 = frame >= PHASE_3_START - 6 && frame < PHASE_3_END + 6;
  const isPhase4 = frame >= PHASE_4_START - 6;

  // Dynamic header metadata per phase (Phases 1-3 use SceneShell; Phase 4 switches to monumental editorial frame)
  const headerMeta = isPhase3
    ? {
        eyebrow: "OFFICER WORKFLOW BOTTLENECKS",
        eyebrowColor: "#D97706",
        title: "Fragmented Operations Slow Down Redressal",
        subtitle: "Common workflow challenges when complaints arrive across disconnected tools.",
        badge: "Illustrative Workflow View",
      }
    : isPhase2
      ? {
          eyebrow: "CITIZEN EXPERIENCE · LEGACY PORTAL",
          eyebrowColor: "#DC2626",
          title: "Reporting a Problem Should Be Simple",
          subtitle: "Traditional web forms often create friction before and after submission.",
          badge: "Traditional Portal Example",
        }
      : {
          eyebrow: "THE CIVIC CHALLENGE",
          eyebrowColor: "#2563EB",
          title: "Everyday Problems Across Public Services",
          subtitle: "Citizens rely on timely coordination for essential urban and campus infrastructure.",
          badge: "Urban & Campus Context",
        };

  return (
    <AbsoluteFill style={{ backgroundColor: "#F8FAFC" }}>
      <AmbientBackground brand={brand} variant="light" />

      {/* Subtle Sound Effects synced to key scene shifts */}
      <Sequence from={272} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={422} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={500} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={516} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={563} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={774} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.26} />
      </Sequence>
      <Sequence from={850} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={918} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      {/* PHASES 1–3 inside consistent SceneShell */}
      {frame < PHASE_4_START + 8 && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            opacity: interpolate(frame, [PHASE_4_START - 10, PHASE_4_START + 2], [1, 0], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            }),
          }}
        >
          <SceneShell
            immediate
            eyebrow={headerMeta.eyebrow}
            eyebrowColor={headerMeta.eyebrowColor}
            title={headerMeta.title}
            subtitle={headerMeta.subtitle}
            rightBadge={
              <div
                style={{
                  padding: "8px 14px",
                  borderRadius: 12,
                  backgroundColor: "#FFFFFF",
                  border: "1px solid #E2E8F0",
                  fontSize: 13,
                  fontWeight: 600,
                  color: "#475569",
                  fontFamily: FONTS.ui,
                }}
              >
                {headerMeta.badge}
              </div>
            }
          >
            {/* PHASE 1: 0..274f — Bright Indian Urban Civic Vector Showcase */}
            {isPhase1 && (
              <div
                style={{
                  position: "relative",
                  width: "100%",
                  height: "100%",
                  opacity: phaseOpacity(frame, 0, PHASE_1_END, true, false),
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                }}
              >
                {/* Subtle city map watermark */}
                <Img
                  src={staticFile("assets/svg/city-map-backdrop.svg")}
                  style={{
                    position: "absolute",
                    inset: 0,
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    opacity: 0.16,
                    borderRadius: 24,
                    pointerEvents: "none",
                  }}
                />

                {/* 4 Hero Civic Challenge Cards (immediate on Frame 0 so Frame 0 is bright & populated) */}
                <div
                  style={{
                    position: "relative",
                    zIndex: 2,
                    display: "grid",
                    gridTemplateColumns: "repeat(4, 1fr)",
                    gap: 24,
                    marginTop: 8,
                  }}
                >
                  {[
                    {
                      title: "Damaged Roads",
                      tag: "Public Works · Road Safety",
                      zone: "Station Road · Ward 4",
                      desc: "Potholes, waterlogged craters & traffic bottlenecks.",
                      color: "#DC2626",
                      bg: "#FEF2F2",
                      border: "#FECACA",
                      svg: "assets/svg/issue-pothole-road.svg",
                      activeStart: 92,
                      activeEnd: 132,
                    },
                    {
                      title: "Water Supply Failures",
                      tag: "PHE / Water · Leakage",
                      zone: "Sector B · Main Line",
                      desc: "Pipeline bursts, pressure drops & supply disruption.",
                      color: "#2563EB",
                      bg: "#EFF6FF",
                      border: "#BFDBFE",
                      svg: "assets/svg/issue-leaking-pipeline.svg",
                      activeStart: 125,
                      activeEnd: 165,
                    },
                    {
                      title: "Sanitation Issues",
                      tag: "Sanitation · Hygiene",
                      zone: "Main Market · Ward 7",
                      desc: "Overflowing collection points & clogged drains.",
                      color: "#0D9488",
                      bg: "#F0FDFA",
                      border: "#99F6E4",
                      svg: null,
                      activeStart: 158,
                      activeEnd: 196,
                    },
                    {
                      title: "Broken Streetlights",
                      tag: "Electrical · Night Safety",
                      zone: "Gate 2 Approach Rd",
                      desc: "Unlit pedestrian corridors & faulty lamp posts.",
                      color: "#D97706",
                      bg: "#FFFBEB",
                      border: "#FDE68A",
                      svg: "assets/svg/issue-unlit-streetlight.svg",
                      activeStart: 192,
                      activeEnd: 232,
                    },
                  ].map((item, idx) => {
                    const isLit = frame >= item.activeStart && frame <= item.activeEnd;
                    const pulse = isLit ? 1 + Math.sin((frame - item.activeStart) * 0.25) * 0.015 : 1;
                    return (
                      <FloatingCard
                        key={item.title}
                        immediate
                        variant="solid"
                        style={{
                          padding: 24,
                          borderRadius: 20,
                          border: isLit ? `2px solid ${item.color}` : "1.5px solid #E2E8F0",
                          boxShadow: isLit
                            ? `0 18px 40px -10px ${item.color}30, 0 0 0 4px ${item.color}14`
                            : "0 10px 28px rgba(15, 23, 42, 0.06)",
                          transform: `scale(${pulse})`,
                          display: "flex",
                          flexDirection: "column",
                          alignItems: "center",
                          textAlign: "center",
                          gap: 14,
                          background: "#FFFFFF",
                        }}
                      >
                        <div
                          style={{
                            width: "100%",
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                          }}
                        >
                          <span
                            style={{
                              padding: "4px 10px",
                              borderRadius: 999,
                              backgroundColor: item.bg,
                              border: `1px solid ${item.border}`,
                              color: item.color,
                              fontSize: 12,
                              fontWeight: 700,
                              fontFamily: FONTS.ui,
                            }}
                          >
                            {item.tag}
                          </span>
                          <span
                            style={{
                              fontSize: 12,
                              fontWeight: 600,
                              color: "#64748B",
                              fontFamily: "'JetBrains Mono', monospace",
                            }}
                          >
                            0{idx + 1}
                          </span>
                        </div>

                        <div
                          style={{
                            width: 158,
                            height: 158,
                            borderRadius: 22,
                            backgroundColor: "#F8FAFC",
                            border: "1px solid #E2E8F0",
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                          }}
                        >
                          {item.svg ? (
                            <Img src={staticFile(item.svg)} style={{ width: 132, height: 132 }} />
                          ) : (
                            <SanitationIssueSvg />
                          )}
                        </div>

                        <div>
                          <h3
                            style={{
                              margin: 0,
                              fontSize: 24,
                              fontWeight: 700,
                              color: "#0F172A",
                              fontFamily: FONTS.heading,
                            }}
                          >
                            {item.title}
                          </h3>
                          <p
                            style={{
                              margin: "6px 0 0 0",
                              fontSize: 15,
                              lineHeight: 1.45,
                              color: "#475569",
                              fontFamily: FONTS.body,
                            }}
                          >
                            {item.desc}
                          </p>
                        </div>

                        <div
                          style={{
                            marginTop: "auto",
                            width: "100%",
                            padding: "8px 12px",
                            borderRadius: 10,
                            backgroundColor: "#F8FAFC",
                            border: "1px solid #E2E8F0",
                            fontSize: 13,
                            fontWeight: 600,
                            color: "#334155",
                            fontFamily: FONTS.ui,
                          }}
                        >
                          📍 {item.zone}
                        </div>
                      </FloatingCard>
                    );
                  })}
                </div>

                {/* Public Service Scope Bar ("and many other public service challenges") */}
                <FadeIn immediate delay={0} direction="up" distance={16}>
                  <div
                    style={{
                      position: "relative",
                      zIndex: 2,
                      backgroundColor: "#FFFFFF",
                      border: "1.5px solid #E2E8F0",
                      borderRadius: 18,
                      padding: "18px 26px",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      boxShadow: "0 8px 24px rgba(15, 23, 42, 0.05)",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                      <div
                        style={{
                          width: 40,
                          height: 40,
                          borderRadius: 12,
                          backgroundColor: "#EFF6FF",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "center",
                        }}
                      >
                        <Icon name="building" size={20} color="#2563EB" />
                      </div>
                      <div>
                        <div
                          style={{
                            fontSize: 16,
                            fontWeight: 700,
                            color: "#0F172A",
                            fontFamily: FONTS.heading,
                          }}
                        >
                          Beyond Infrastructure: Full Public Service Spectrum
                        </div>
                        <div style={{ fontSize: 14, color: "#64748B" }}>
                          From daily municipal utilities to sensitive campus & citizen welfare complaints
                        </div>
                      </div>
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      {[
                        { label: "Power Outages", color: "#D97706", bg: "#FFFBEB" },
                        { label: "Contaminated Water", color: "#0D9488", bg: "#F0FDFA" },
                        { label: "Facility & Mess Care", color: "#2563EB", bg: "#EFF6FF" },
                        { label: "Safety & Harassment", color: "#DC2626", bg: "#FEF2F2" },
                      ].map((chip, i) => {
                        const highlight = frame >= 210 + i * 12;
                        return (
                          <span
                            key={chip.label}
                            style={{
                              padding: "8px 14px",
                              borderRadius: 999,
                              backgroundColor: highlight ? chip.bg : "#F8FAFC",
                              border: `1.5px solid ${highlight ? chip.color + "55" : "#E2E8F0"}`,
                              color: highlight ? chip.color : "#475569",
                              fontSize: 13,
                              fontWeight: 700,
                              fontFamily: FONTS.ui,
                            }}
                          >
                            {chip.label}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                </FadeIn>
              </div>
            )}

            {/* PHASE 2: 274..563f — Traditional Rigid Portal Inside BrowserFrame */}
            {isPhase2 && (
              <Sequence from={PHASE_2_START} durationInFrames={PHASE_2_END - PHASE_2_START + 10} layout="none">
                <Phase2PortalView />
              </Sequence>
            )}

            {/* PHASE 3: 563..850f — Officer's Fragmented Workflow View */}
            {isPhase3 && (
              <Sequence from={PHASE_3_START} durationInFrames={PHASE_3_END - PHASE_3_START + 10} layout="none">
                <Phase3OfficerView />
              </Sequence>
            )}
          </SceneShell>
        </div>
      )}

      {/* PHASE 4: 850..1097f — Clean Editorial Closing Thesis Cards */}
      {isPhase4 && (
        <Sequence from={PHASE_4_START} durationInFrames={1097 - PHASE_4_START} layout="none">
          <Phase4ClosingThesis />
        </Sequence>
      )}
    </AbsoluteFill>
  );
};

/* -------------------------------------------------------------------------- */
/* Phase 2 Subview (Local frame 0 = global 274f)                              */
/* -------------------------------------------------------------------------- */
const Phase2PortalView: React.FC = () => {
  const frame = useCurrentFrame(); // 0 .. 289 (corresponds to 274 .. 563)
  const { fps } = useVideoConfig();

  // Narration milestones inside Phase 2:
  // 2..46f (276..320): "Reporting a problem should be simple."
  // 50..286f (324..560): "...rigid forms, confusing categories, language barriers, and limited visibility after submitting a complaint."
  const isRigidHighlighted = frame >= 105;
  const isDropdownOpen = frame >= 138 && frame < 215;
  const isLanguageFriction = frame >= 175;
  const isSubmitted = frame >= 228;

  const opacity = phaseOpacity(frame, 0, 289, false, false);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "1.35fr 0.95fr",
        gap: 28,
        alignItems: "center",
        opacity,
      }}
    >
      {/* Left: BrowserFrame showing rigid traditional form -> stagnant #REQ-4091 */}
      <div style={{ position: "relative" }}>
        <BrowserFrame url="legacy-grievance-portal.example.in/form-v1" delay={0} width={960} height={585}>
          <div style={{ padding: 28, height: "100%", background: "#FFFFFF", position: "relative" }}>
            {!isSubmitted ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                {/* Portal Top Header */}
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingBottom: 14,
                    borderBottom: "1px solid #E2E8F0",
                  }}
                >
                  <div>
                    <div style={{ fontSize: 19, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                      Standard Grievance Submission Form
                    </div>
                    <div style={{ fontSize: 13, color: "#64748B" }}>
                      All 18 mandatory fields must match exact department schema · English ASCII only
                    </div>
                  </div>
                  <span
                    style={{
                      padding: "5px 12px",
                      borderRadius: 8,
                      background: "#F1F5F9",
                      color: "#475569",
                      fontSize: 12,
                      fontWeight: 700,
                      fontFamily: "'JetBrains Mono', monospace",
                    }}
                  >
                    FORM-REQ-V1
                  </span>
                </div>

                {/* Rigid Fields Row */}
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(3, 1fr)",
                    gap: 12,
                    padding: 12,
                    borderRadius: 12,
                    background: isRigidHighlighted ? "#FEF2F2" : "#F8FAFC",
                    border: `1.5px solid ${isRigidHighlighted ? "#FCA5A5" : "#E2E8F0"}`,
                  }}
                >
                  {[
                    { label: "Ward Code *", val: "W-04-MH?" },
                    { label: "Asset Registry ID *", val: "Required (10 digits)" },
                    { label: "Jurisdiction Code *", val: "Select Sub-Zone" },
                  ].map((f) => (
                    <div key={f.label}>
                      <div style={{ fontSize: 12, fontWeight: 700, color: "#334155", marginBottom: 4 }}>
                        {f.label}
                      </div>
                      <div
                        style={{
                          padding: "8px 10px",
                          borderRadius: 8,
                          background: "#FFFFFF",
                          border: `1px solid ${isRigidHighlighted ? "#DC2626" : "#CBD5E1"}`,
                          fontSize: 13,
                          color: isRigidHighlighted ? "#DC2626" : "#94A3B8",
                          fontFamily: "'JetBrains Mono', monospace",
                        }}
                      >
                        {f.val}
                      </div>
                    </div>
                  ))}
                </div>

                {/* Confusing Category Dropdown */}
                <div style={{ position: "relative" }}>
                  <div style={{ fontSize: 13, fontWeight: 700, color: "#0F172A", marginBottom: 6 }}>
                    Department & Sub-Category Code * (Select Exact Code)
                  </div>
                  <div
                    style={{
                      padding: "11px 14px",
                      borderRadius: 10,
                      border: `1.5px solid ${isDropdownOpen ? "#2563EB" : "#CBD5E1"}`,
                      background: "#FFFFFF",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      fontSize: 14,
                      color: "#334155",
                      fontFamily: "'JetBrains Mono', monospace",
                    }}
                  >
                    <span>-- Select from 64 Departmental Codes --</span>
                    <span style={{ color: "#64748B" }}>▾</span>
                  </div>

                  {isDropdownOpen && (
                    <div
                      style={{
                        position: "absolute",
                        top: 72,
                        left: 0,
                        right: 0,
                        zIndex: 20,
                        background: "#FFFFFF",
                        border: "1.5px solid #CBD5E1",
                        borderRadius: 12,
                        boxShadow: "0 18px 35px rgba(15,23,42,0.14)",
                        padding: 8,
                        display: "flex",
                        flexDirection: "column",
                        gap: 4,
                      }}
                    >
                      {[
                        "CIV-104-B · Minor Carriageway Maintenance (Urban)",
                        "PW-MISC-09 · General Civic Infrastructure Unclassified",
                        "ENG-RD-22 · Bitumen Surface Patching Schedule II",
                        "MUN-GEN-00 · Other / Route to Central Clerk Desk",
                      ].map((opt, idx) => (
                        <div
                          key={opt}
                          style={{
                            padding: "8px 12px",
                            borderRadius: 8,
                            background: idx === 1 ? "#EFF6FF" : "transparent",
                            color: idx === 1 ? "#1D4ED8" : "#334155",
                            fontSize: 13,
                            fontFamily: "'JetBrains Mono', monospace",
                            fontWeight: idx === 1 ? 700 : 500,
                          }}
                        >
                          {opt}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Language Barrier Input Box */}
                <div
                  style={{
                    padding: 14,
                    borderRadius: 12,
                    border: `1.5px solid ${isLanguageFriction ? "#D97706" : "#E2E8F0"}`,
                    background: isLanguageFriction ? "#FFFBEB" : "#F8FAFC",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                    <span style={{ fontSize: 13, fontWeight: 700, color: "#0F172A" }}>
                      Formal Description (English Text Only · No Voice Upload) *
                    </span>
                    {isLanguageFriction && (
                      <span
                        style={{
                          fontSize: 12,
                          fontWeight: 700,
                          color: "#B45309",
                          background: "#FEF3C7",
                          padding: "2px 8px",
                          borderRadius: 6,
                        }}
                      >
                        No Marathi / Hindi Support
                      </span>
                    )}
                  </div>
                  <div
                    style={{
                      padding: "10px 12px",
                      borderRadius: 8,
                      background: "#FFFFFF",
                      border: "1px solid #CBD5E1",
                      fontSize: 14,
                      color: "#475569",
                      minHeight: 54,
                    }}
                  >
                    "आमच्या मुख्य रस्त्यावर मोठे खड्डे..." →{" "}
                    <span style={{ color: "#DC2626", fontWeight: 600 }}>
                      ⚠ Please rewrite in formal English
                    </span>
                  </div>
                </div>

                {/* Submit Row */}
                <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 4 }}>
                  <div
                    style={{
                      padding: "11px 24px",
                      borderRadius: 10,
                      background: "#2563EB",
                      color: "#FFFFFF",
                      fontSize: 14,
                      fontWeight: 700,
                      fontFamily: FONTS.ui,
                    }}
                  >
                    Submit Complaint →
                  </div>
                </div>
              </div>
            ) : (
              /* Stagnant #REQ-4091 View (228f onwards -> synced to "limited visibility after submitting") */
              <div
                style={{
                  height: "100%",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "center",
                  alignItems: "center",
                  gap: 20,
                  textAlign: "center",
                }}
              >
                <div
                  style={{
                    width: 68,
                    height: 68,
                    borderRadius: 999,
                    background: "#FEF3C7",
                    border: "2px solid #F59E0B",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <Icon name="clock" size={32} color="#D97706" />
                </div>

                <div>
                  <div
                    style={{
                      fontSize: 14,
                      fontWeight: 700,
                      color: "#64748B",
                      fontFamily: "'JetBrains Mono', monospace",
                      letterSpacing: "0.06em",
                    }}
                  >
                    ILLUSTRATIVE PORTAL RECEIPT
                  </div>
                  <div
                    style={{
                      fontSize: 38,
                      fontWeight: 700,
                      color: "#0F172A",
                      fontFamily: "'JetBrains Mono', monospace",
                      marginTop: 4,
                    }}
                  >
                    #REQ-4091
                  </div>
                </div>

                <div
                  style={{
                    padding: "12px 24px",
                    borderRadius: 12,
                    background: "#F1F5F9",
                    border: "1.5px solid #CBD5E1",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 10,
                    fontSize: 18,
                    fontWeight: 700,
                    color: "#334155",
                  }}
                >
                  <span style={{ width: 10, height: 10, borderRadius: 999, background: "#94A3B8" }} />
                  Pending Review — No Updates
                </div>

                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(3, 1fr)",
                    gap: 14,
                    width: "100%",
                    maxWidth: 700,
                    marginTop: 8,
                  }}
                >
                  {[
                    { k: "Assigned Officer", v: "Not Visible" },
                    { k: "Target SLA", v: "Unspecified" },
                    { k: "Next Action", v: "Wait in Queue" },
                  ].map((m) => (
                    <div
                      key={m.k}
                      style={{
                        padding: "12px 14px",
                        borderRadius: 12,
                        background: "#F8FAFC",
                        border: "1px solid #E2E8F0",
                      }}
                    >
                      <div style={{ fontSize: 12, color: "#64748B", fontWeight: 600 }}>{m.k}</div>
                      <div style={{ fontSize: 15, color: "#0F172A", fontWeight: 700, marginTop: 3 }}>
                        {m.v}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Animated Cursor */}
            <AnimatedCursor
              visible={!isSubmitted}
              keyframes={[
                { frame: 95, x: 250, y: 150 },
                { frame: 138, x: 380, y: 278, click: true },
                { frame: 185, x: 350, y: 470 },
                { frame: 224, x: 825, y: 528, click: true },
              ]}
            />
          </div>
        </BrowserFrame>
      </div>

      {/* Right: 4 Citizen Friction Callouts syncing sequentially */}
      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div
          style={{
            fontSize: 14,
            fontWeight: 700,
            letterSpacing: "0.06em",
            textTransform: "uppercase",
            color: "#64748B",
            fontFamily: FONTS.heading,
          }}
        >
          Where Traditional Forms Create Friction
        </div>

        {[
          {
            title: "Rigid Multi-Field Forms",
            desc: "Citizens must enter technical codes and identifiers they may not know.",
            icon: "file-text" as const,
            activeAt: 100,
            color: "#DC2626",
            bg: "#FEF2F2",
          },
          {
            title: "Confusing Categories",
            desc: "Long departmental dropdown lists lead to misrouted or generic tickets.",
            icon: "layers" as const,
            activeAt: 138,
            color: "#2563EB",
            bg: "#EFF6FF",
          },
          {
            title: "Language Barriers",
            desc: "Lack of colloquial Marathi, Hindi, or voice support excludes everyday speech.",
            icon: "globe" as const,
            activeAt: 175,
            color: "#D97706",
            bg: "#FFFBEB",
          },
          {
            title: "Limited Post-Submit Visibility",
            desc: "Once submitted, #REQ-4091 sits in an opaque queue without clear updates.",
            icon: "eye" as const,
            activeAt: 228,
            color: "#0F172A",
            bg: "#F1F5F9",
          },
        ].map((card) => {
          const active = frame >= card.activeAt;
          const enter = spring({
            frame,
            fps,
            delay: Math.max(0, card.activeAt - 60),
            config: { mass: 0.7, damping: 14, stiffness: 120 },
          });
          return (
            <div
              key={card.title}
              style={{
                padding: "18px 20px",
                borderRadius: 16,
                backgroundColor: "#FFFFFF",
                border: active ? `2px solid ${card.color}` : "1.5px solid #E2E8F0",
                boxShadow: active
                  ? `0 12px 26px -8px ${card.color}25`
                  : "0 4px 12px rgba(15,23,42,0.04)",
                display: "flex",
                alignItems: "flex-start",
                gap: 14,
                opacity: Math.max(0.45, enter),
                transform: `translateX(${active ? 0 : 8}px)`,
              }}
            >
              <div
                style={{
                  width: 42,
                  height: 42,
                  borderRadius: 12,
                  backgroundColor: active ? card.bg : "#F8FAFC",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  flexShrink: 0,
                }}
              >
                <Icon name={card.icon} size={20} color={active ? card.color : "#64748B"} />
              </div>
              <div>
                <div
                  style={{
                    fontSize: 18,
                    fontWeight: 700,
                    color: "#0F172A",
                    fontFamily: FONTS.heading,
                  }}
                >
                  {card.title}
                </div>
                <div style={{ fontSize: 14, color: "#475569", marginTop: 3, lineHeight: 1.4 }}>
                  {card.desc}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Phase 3 Subview (Local frame 0 = global 563f)                              */
/* -------------------------------------------------------------------------- */
const Phase3OfficerView: React.FC = () => {
  const frame = useCurrentFrame(); // 0 .. 287 (563 .. 850)
  const { fps } = useVideoConfig();

  // Narration timings relative to 563f:
  // 2..82f (565..645): "For officers, complaints arrive through disconnected channels."
  // 87..132f (650..695): "Similar reports are handled separately."
  // 137..191f (700..754): "Assignments require manual coordination."
  // 195..284f (758..847): "And delays may become visible only after deadlines have already passed."
  const showStep2 = frame >= 84;
  const showStep3 = frame >= 134;
  const showStep4 = frame >= 195;

  const opacity = phaseOpacity(frame, 0, 287, false, false);

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "1fr 1.05fr 1fr",
        gap: 24,
        opacity,
      }}
    >
      {/* Column 1: Disconnected Channels (active 0f+) */}
      <FloatingCard
        immediate
        variant="solid"
        style={{
          padding: 24,
          borderRadius: 20,
          border: "1.5px solid #CBD5E1",
          display: "flex",
          flexDirection: "column",
          gap: 14,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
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
            1 · DISCONNECTED INTAKE
          </span>
          <span style={{ fontSize: 12, color: "#64748B", fontWeight: 600 }}>4 Siloed Channels</span>
        </div>

        <h3 style={{ margin: 0, fontSize: 22, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
          Complaints Arrive in Separate Silos
        </h3>

        <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 6, flex: 1 }}>
          {[
            { ch: "Spreadsheet Exports", sub: "grievances_nov_final_v3.csv", icon: "chart-bar" as const, tag: "CSV" },
            { ch: "Forwarded Emails", sub: "Fwd: Water leakage near Ward 4", icon: "mail" as const, tag: "Inbox" },
            { ch: "Paper Desk Register", sub: "Handwritten intake log #204", icon: "book-open" as const, tag: "Manual" },
            { ch: "Phone & Messaging Notes", sub: "Ad-hoc text messages to staff", icon: "smartphone" as const, tag: "Unstructured" },
          ].map((item, idx) => {
            const enter = spring({
              frame,
              fps,
              delay: idx * 8,
              config: { mass: 0.7, damping: 14, stiffness: 120 },
            });
            return (
              <div
                key={item.ch}
                style={{
                  padding: "14px 16px",
                  borderRadius: 14,
                  background: "#F8FAFC",
                  border: "1.5px dashed #CBD5E1",
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                  opacity: enter,
                  transform: `translateY(${(1 - enter) * 12}px)`,
                }}
              >
                <div
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: 10,
                    background: "#FFFFFF",
                    border: "1px solid #E2E8F0",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}
                >
                  <Icon name={item.icon} size={18} color="#475569" />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 15, fontWeight: 700, color: "#0F172A" }}>{item.ch}</div>
                  <div
                    style={{
                      fontSize: 13,
                      color: "#64748B",
                      fontFamily: "'JetBrains Mono', monospace",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {item.sub}
                  </div>
                </div>
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 700,
                    padding: "4px 8px",
                    borderRadius: 6,
                    background: "#E2E8F0",
                    color: "#334155",
                  }}
                >
                  {item.tag}
                </span>
              </div>
            );
          })}
        </div>

        <div
          style={{
            padding: "10px 14px",
            borderRadius: 10,
            background: "#F1F5F9",
            color: "#475569",
            fontSize: 13,
            fontWeight: 600,
            textAlign: "center",
          }}
        >
          No shared queue · Fragmented visibility
        </div>
      </FloatingCard>

      {/* Column 2: Similar Water Complaints Isolated Separately (active 84f+) */}
      <FloatingCard
        immediate
        variant="solid"
        style={{
          padding: 24,
          borderRadius: 20,
          border: showStep2 ? "2px solid #2563EB" : "1.5px solid #E2E8F0",
          opacity: showStep2 ? 1 : 0.38,
          display: "flex",
          flexDirection: "column",
          gap: 14,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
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
            2 · UNLINKED DUPLICATES
          </span>
          <span style={{ fontSize: 12, color: "#DC2626", fontWeight: 700 }}>Handled Separately</span>
        </div>

        <h3 style={{ margin: 0, fontSize: 22, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
          Same Water Leak · Three Isolated Queues
        </h3>

        <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 6, flex: 1 }}>
          {[
            { id: "#REQ-4091", src: "Web Form", note: "Main pipe leak near Gate 4" },
            { id: "#EML-0118", src: "Email Desk", note: "Water supply burst at Ward 4" },
            { id: "#LOG-0052", src: "Paper Log", note: "Broken water main — Station Rd" },
          ].map((dup, i) => {
            const pop = showStep2
              ? spring({
                  frame: frame - 84,
                  fps,
                  delay: i * 8,
                  config: { mass: 0.7, damping: 14, stiffness: 130 },
                })
              : 0.5;
            return (
              <div
                key={dup.id}
                style={{
                  padding: "14px 16px",
                  borderRadius: 14,
                  background: "#FFFFFF",
                  border: "1.5px solid #BFDBFE",
                  boxShadow: "0 4px 14px rgba(37, 99, 235, 0.06)",
                  transform: `scale(${0.96 + pop * 0.04})`,
                  display: "flex",
                  alignItems: "center",
                  gap: 12,
                }}
              >
                <Img
                  src={staticFile("assets/svg/issue-leaking-pipeline.svg")}
                  style={{ width: 46, height: 46, flexShrink: 0 }}
                />
                <div style={{ flex: 1 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span
                      style={{
                        fontFamily: "'JetBrains Mono', monospace",
                        fontWeight: 700,
                        fontSize: 14,
                        color: "#0F172A",
                      }}
                    >
                      {dup.id}
                    </span>
                    <span
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        padding: "2px 7px",
                        borderRadius: 6,
                        background: "#F1F5F9",
                        color: "#475569",
                      }}
                    >
                      {dup.src}
                    </span>
                  </div>
                  <div style={{ fontSize: 14, color: "#475569", marginTop: 3 }}>{dup.note}</div>
                </div>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 700,
                    color: "#DC2626",
                    background: "#FEF2F2",
                    padding: "4px 8px",
                    borderRadius: 8,
                    border: "1px solid #FECACA",
                  }}
                >
                  Unlinked
                </span>
              </div>
            );
          })}
        </div>

        <div
          style={{
            padding: "10px 14px",
            borderRadius: 10,
            background: "#FEF2F2",
            border: "1px solid #FECACA",
            color: "#B91C1C",
            fontSize: 13,
            fontWeight: 700,
            textAlign: "center",
          }}
        >
          3 Separate Work Orders Dispatched Manually
        </div>
      </FloatingCard>

      {/* Column 3: Manual Dept Routing + Late Escalation Badge (134f & 195f) */}
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {/* Top: Manual Department Routing */}
        <FloatingCard
          immediate
          variant="solid"
          style={{
            padding: 22,
            borderRadius: 20,
            border: showStep3 ? "2px solid #D97706" : "1.5px solid #E2E8F0",
            opacity: showStep3 ? 1 : 0.35,
            flex: 1,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div>
            <span
              style={{
                padding: "4px 10px",
                borderRadius: 8,
                background: "#FFFBEB",
                color: "#B45309",
                fontSize: 12,
                fontWeight: 700,
                fontFamily: FONTS.heading,
              }}
            >
              3 · MANUAL COORDINATION
            </span>
            <h3 style={{ margin: "10px 0 6px 0", fontSize: 21, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              Manual Department Routing
            </h3>
            <p style={{ margin: 0, fontSize: 14, color: "#475569", lineHeight: 1.4 }}>
              Officers manually read notes, match departments, and forward emails across desks.
            </p>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 8,
              padding: "12px 14px",
              borderRadius: 12,
              background: "#FFFBEB",
              border: "1px solid #FDE68A",
              marginTop: 10,
            }}
          >
            <span style={{ fontSize: 13, fontWeight: 700, color: "#0F172A" }}>Desk Triage</span>
            <span style={{ color: "#D97706", fontWeight: 700 }}>→</span>
            <span style={{ fontSize: 13, fontWeight: 700, color: "#B45309" }}>Email Forward</span>
            <span style={{ color: "#D97706", fontWeight: 700 }}>→</span>
            <span style={{ fontSize: 13, fontWeight: 700, color: "#0F172A" }}>Dept Queue</span>
          </div>
        </FloatingCard>

        {/* Bottom: Missed Deadline Badge (195f+) */}
        <FloatingCard
          immediate
          variant="solid"
          style={{
            padding: 22,
            borderRadius: 20,
            border: showStep4 ? "2px solid #DC2626" : "1.5px solid #E2E8F0",
            backgroundColor: showStep4 ? "#FEF2F2" : "#FFFFFF",
            opacity: showStep4 ? 1 : 0.35,
            flex: 1,
            display: "flex",
            flexDirection: "column",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span
              style={{
                padding: "4px 10px",
                borderRadius: 8,
                background: "#FEE2E2",
                color: "#B91C1C",
                fontSize: 12,
                fontWeight: 700,
                fontFamily: FONTS.heading,
              }}
            >
              4 · REACTIVE ESCALATION
            </span>
            <Icon name="clock" size={20} color="#DC2626" />
          </div>

          <div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13, fontWeight: 700, color: "#475569", marginBottom: 6 }}>
              <span>SLA Target: 2 Days</span>
              <span style={{ color: "#DC2626" }}>Elapsed: 4 Days (Overdue)</span>
            </div>
            <div style={{ height: 10, borderRadius: 999, background: "#FECACA", overflow: "hidden" }}>
              <div style={{ width: showStep4 ? "100%" : "60%", height: "100%", background: "#DC2626" }} />
            </div>
          </div>

          <div
            style={{
              padding: "12px 16px",
              borderRadius: 12,
              background: "#DC2626",
              color: "#FFFFFF",
              fontSize: 16,
              fontWeight: 800,
              textAlign: "center",
              letterSpacing: "0.02em",
              fontFamily: FONTS.heading,
              boxShadow: showStep4 ? "0 10px 24px rgba(220, 38, 38, 0.28)" : "none",
            }}
          >
            ⚠ Deadline Passed · Escalated Late
          </div>
        </FloatingCard>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Phase 4 Subview (Local frame 0 = global 850f)                              */
/* -------------------------------------------------------------------------- */
const Phase4ClosingThesis: React.FC = () => {
  const frame = useCurrentFrame(); // 0 .. 247 (850 .. 1097)
  const { fps } = useVideoConfig();

  // 851..911f = local 1..61f ("The problem is not simply receiving complaints.")
  // 916..1078f = local 66..228f ("It is ensuring that every complaint reaches the right person, receives the right attention, and reaches a verifiable resolution.")
  const card1Enter = spring({
    frame,
    fps,
    delay: 0,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  const card2Enter = spring({
    frame,
    fps,
    delay: 64,
    config: { mass: 0.75, damping: 14, stiffness: 115 },
  });

  return (
    <AbsoluteFill
      style={{
        padding: "56px 100px 124px 100px",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: 28,
      }}
    >
      {/* Thesis Card 1 */}
      <div
        style={{
          width: "100%",
          maxWidth: 1320,
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #E2E8F0",
          borderRadius: 24,
          padding: "36px 48px",
          textAlign: "center",
          boxShadow: "0 16px 40px rgba(15, 23, 42, 0.06)",
          opacity: card1Enter,
          transform: `translateY(${(1 - card1Enter) * 20}px)`,
        }}
      >
        <div
          style={{
            display: "inline-block",
            padding: "5px 14px",
            borderRadius: 999,
            background: "#F1F5F9",
            color: "#475569",
            fontSize: 13,
            fontWeight: 700,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            fontFamily: FONTS.heading,
            marginBottom: 14,
          }}
        >
          Core Workflow Insight
        </div>
        <h2
          style={{
            margin: 0,
            fontSize: 54,
            fontWeight: 700,
            color: "#0F172A",
            fontFamily: FONTS.heading,
            letterSpacing: "-0.025em",
            lineHeight: 1.15,
          }}
        >
          “Reporting is only the beginning.”
        </h2>
      </div>

      {/* Thesis Card 2 + 3 Accountable Pillars */}
      <div
        style={{
          width: "100%",
          maxWidth: 1320,
          backgroundColor: "#FFFFFF",
          border: "2px solid #BFDBFE",
          borderRadius: 26,
          padding: "40px 48px",
          textAlign: "center",
          boxShadow: "0 22px 52px -12px rgba(37, 99, 235, 0.16)",
          opacity: card2Enter,
          transform: `translateY(${(1 - card2Enter) * 24}px)`,
        }}
      >
        <h2
          style={{
            margin: 0,
            fontSize: 44,
            fontWeight: 700,
            color: "#2563EB",
            fontFamily: FONTS.heading,
            letterSpacing: "-0.02em",
            lineHeight: 1.2,
          }}
        >
          “Every complaint deserves an accountable resolution.”
        </h2>

        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(3, 1fr)",
            gap: 20,
            marginTop: 28,
          }}
        >
          {[
            {
              num: "01",
              label: "Reaches the Right Person",
              sub: "Policy-verified departmental routing",
              color: "#2563EB",
              bg: "#EFF6FF",
              border: "#BFDBFE",
              delay: 82,
            },
            {
              num: "02",
              label: "Receives the Right Attention",
              sub: "Historical evidence & proactive SLA tracking",
              color: "#0D9488",
              bg: "#F0FDFA",
              border: "#99F6E4",
              delay: 118,
            },
            {
              num: "03",
              label: "Reaches a Verifiable Resolution",
              sub: "Citizen confirmation or dispute safeguard",
              color: "#16A34A",
              bg: "#F0FDF4",
              border: "#BBF7D0",
              delay: 158,
            },
          ].map((p) => {
            const pEnter = spring({
              frame,
              fps,
              delay: p.delay,
              config: { mass: 0.7, damping: 14, stiffness: 120 },
            });
            return (
              <div
                key={p.num}
                style={{
                  padding: "18px 20px",
                  borderRadius: 16,
                  background: p.bg,
                  border: `1.5px solid ${p.border}`,
                  textAlign: "left",
                  opacity: pEnter,
                  transform: `translateY(${(1 - pEnter) * 14}px)`,
                }}
              >
                <div
                  style={{
                    fontSize: 12,
                    fontWeight: 800,
                    color: p.color,
                    fontFamily: "'JetBrains Mono', monospace",
                  }}
                >
                  STEP {p.num}
                </div>
                <div
                  style={{
                    fontSize: 19,
                    fontWeight: 700,
                    color: "#0F172A",
                    fontFamily: FONTS.heading,
                    marginTop: 4,
                  }}
                >
                  {p.label}
                </div>
                <div style={{ fontSize: 14, color: "#475569", marginTop: 4 }}>{p.sub}</div>
              </div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};
