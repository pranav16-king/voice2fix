import React from "react";
import {
  Audio,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  AnimatedCursor,
  BrowserFrame,
  Icon,
  type CursorKeyframe,
} from "../../components/appshot";
import { civicTypography } from "../../app-config";
import { FONTS } from "../../fonts";

const OFFICER_STEPS = [
  { num: 1, title: "Opens Review Queue", detail: "Triage queue with priority & AI audit", start: 0 },
  { num: 2, title: "Opens #GRV-20261109-0042", detail: "Marathi transcript + structured summary", start: 48 },
  { num: 3, title: "Reviews AI & Category Master", detail: "CAT-020 · Water Supply > Pipe Leakage", start: 98 },
  { num: 4, title: "Examines Similar RAG Cases", detail: "H-0311 (0.92) & H-0204 (0.86) precedents", start: 150 },
  { num: 5, title: "Reviews Duplicate Suggestion", detail: "INC-20261109-0018 · Tickets kept separate", start: 206 },
  { num: 6, title: "Checks Policy Flags & Rules", detail: "AUTO_ROUTE · Non-Sensitive · Conf 0.94", start: 264 },
  { num: 7, title: "Approves / Dispatches Action", detail: "Tool Gateway validates allowlist & runs", start: 322 },
  { num: 8, title: "Work Order & Dept Webhook", detail: "WO-20261109-042 · 200 OK · Signed", start: 378 },
  { num: 9, title: "Checks SLA Risk Board", detail: "Agent 5 live watchlist & breach radar", start: 434 },
  { num: 10, title: "Opens Audit & Langfuse Trace", detail: "AI_SYSTEM / HUMAN / DEPT · #TRC-892109", start: 486 },
];

const SIDEBAR_TABS = [
  { id: "queue", label: "Review Queue", icon: "layers" as const },
  { id: "detail", label: "Case & Master", icon: "file-text" as const },
  { id: "rag", label: "RAG Evidence", icon: "search" as const },
  { id: "dup", label: "Duplicate Groups", icon: "users" as const },
  { id: "policy", label: "Policy Gate", icon: "shield" as const },
  { id: "action", label: "Action & Webhook", icon: "zap" as const },
  { id: "sla", label: "SLA Risk Board", icon: "clock" as const },
  { id: "audit", label: "Audit & Traces", icon: "eye" as const },
];

export const CommandCenterDemo: React.FC = () => {
  const frame = useCurrentFrame(); // local 0..539 (global 368..907)
  const { fps } = useVideoConfig();

  let currentStep = 0;
  for (let i = OFFICER_STEPS.length - 1; i >= 0; i--) {
    if (frame >= OFFICER_STEPS[i].start) {
      currentStep = i;
      break;
    }
  }

  const activeTab: (typeof SIDEBAR_TABS)[number]["id"] =
    currentStep === 0
      ? "queue"
      : currentStep === 1 || currentStep === 2
      ? "detail"
      : currentStep === 3
      ? "rag"
      : currentStep === 4
      ? "dup"
      : currentStep === 5 || currentStep === 6
      ? "policy"
      : currentStep === 7
      ? "action"
      : currentStep === 8
      ? "sla"
      : "audit";

  const enterOpacity = interpolate(frame, [0, 14], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Animated Cursor inside the 1330x656 BrowserFrame content
  const cursorKeyframes: CursorKeyframe[] = [
    { frame: 6, x: 640, y: 310 },
    { frame: 36, x: 1244, y: 206, click: true }, // Open #GRV-20261109-0042
    { frame: 75, x: 540, y: 270 }, // Inspect AI summary
    { frame: 122, x: 960, y: 260 }, // Inspect Category Master Truth
    { frame: 152, x: 100, y: 187, click: true }, // Click RAG Evidence tab
    { frame: 184, x: 680, y: 240 }, // Inspect H-0311 / H-0204
    { frame: 208, x: 100, y: 235, click: true }, // Click Duplicate Groups tab
    { frame: 240, x: 650, y: 265 }, // Inspect INC-20261109-0018
    { frame: 266, x: 100, y: 283, click: true }, // Click Policy Gate tab
    { frame: 300, x: 520, y: 260 }, // Check AUTO_ROUTE flags
    { frame: 336, x: 1038, y: 444, click: true }, // Click Approve & Dispatch Action
    { frame: 382, x: 100, y: 331, click: true }, // Click Action & Webhook tab
    { frame: 412, x: 930, y: 300 }, // Inspect 200 OK Signed webhook
    { frame: 436, x: 100, y: 379, click: true }, // Click SLA Risk Board tab
    { frame: 465, x: 650, y: 295 }, // Inspect SLA watch rows
    { frame: 488, x: 100, y: 427, click: true }, // Click Audit & Traces tab
    { frame: 515, x: 760, y: 455 }, // Inspect Trace #TRC-892109
  ];

  const actionDispatched = frame >= 340;

  return (
    <div
      style={{
        display: "flex",
        gap: 24,
        width: "100%",
        height: 768,
        alignItems: "center",
        opacity: enterOpacity,
      }}
    >
      {/* Sound cues synchronized with cursor clicks */}
      <Sequence from={36} durationInFrames={18}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={152} durationInFrames={18}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={208} durationInFrames={18}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={266} durationInFrames={18}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={336} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={382} durationInFrames={18}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={436} durationInFrames={18}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={448} durationInFrames={42}>
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.22} />
      </Sequence>
      <Sequence from={488} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      {/* Left Column: Officer Command Center BrowserFrame (1330px wide) */}
      <div style={{ width: 1330 }}>
        <BrowserFrame
          url="voice2fix.civic.gov.in/command-center"
          width={1330}
          height={656}
          delay={0}
          variant="light"
        >
          <div
            style={{
              width: 1330,
              height: 656,
              display: "flex",
              flexDirection: "column",
              backgroundColor: "#F8FAFC",
              position: "relative",
              fontFamily: FONTS.body,
            }}
          >
            {/* Portal Top Header matching figma-board-command.png */}
            <div
              style={{
                height: 54,
                backgroundColor: "#FFFFFF",
                borderBottom: "1px solid #E2E8F0",
                padding: "0 20px",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                flexShrink: 0,
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span
                  style={{
                    fontSize: 16.5,
                    fontWeight: 800,
                    color: "#0F172A",
                    fontFamily: FONTS.heading,
                  }}
                >
                  Admin Command Center Live Portal
                </span>
                <span
                  style={{
                    fontSize: 11.5,
                    fontWeight: 700,
                    backgroundColor: "#DCFCE7",
                    color: "#166534",
                    padding: "4px 10px",
                    borderRadius: 999,
                    fontFamily: civicTypography.monoFont,
                  }}
                >
                  ● Langfuse Trace Active
                </span>
                <span
                  style={{
                    fontSize: 11.5,
                    fontWeight: 700,
                    backgroundColor: "#EFF6FF",
                    color: "#1D4ED8",
                    padding: "4px 10px",
                    borderRadius: 999,
                    fontFamily: civicTypography.monoFont,
                  }}
                >
                  Active Case: #GRV-20261109-0042
                </span>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span
                  style={{
                    fontSize: 11.5,
                    fontWeight: 600,
                    color: "#475569",
                    backgroundColor: "#F1F5F9",
                    padding: "5px 10px",
                    borderRadius: 8,
                  }}
                >
                  Webhook Inbox (Mock) · Role: OFFICER
                </span>
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 700,
                    backgroundColor: "#7C3AED",
                    color: "#FFFFFF",
                    padding: "6px 12px",
                    borderRadius: 8,
                  }}
                >
                  Trace #TRC-892109
                </span>
              </div>
            </div>

            {/* Body: Left Dark Sidebar + Workspace */}
            <div style={{ flex: 1, display: "flex", minHeight: 0 }}>
              {/* Sidebar (200px) */}
              <div
                style={{
                  width: 200,
                  backgroundColor: "#0F172A",
                  padding: "16px 12px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                  flexShrink: 0,
                }}
              >
                {SIDEBAR_TABS.map((tab) => {
                  const active = tab.id === activeTab;
                  return (
                    <div
                      key={tab.id}
                      style={{
                        height: 42,
                        borderRadius: 10,
                        padding: "0 12px",
                        display: "flex",
                        alignItems: "center",
                        gap: 10,
                        backgroundColor: active ? "#7C3AED" : "transparent",
                        color: active ? "#FFFFFF" : "#CBD5E1",
                        fontSize: 13,
                        fontWeight: active ? 700 : 500,
                        fontFamily: FONTS.heading,
                      }}
                    >
                      <Icon name={tab.icon} size={15} color={active ? "#FFFFFF" : "#94A3B8"} />
                      <span>{tab.label}</span>
                    </div>
                  );
                })}

                <div
                  style={{
                    marginTop: "auto",
                    borderTop: "1px solid #1E293B",
                    paddingTop: 12,
                    fontSize: 11,
                    color: "#94A3B8",
                    lineHeight: 1.4,
                  }}
                >
                  <div style={{ fontWeight: 700, color: "#E2E8F0" }}>Single Command App</div>
                  Admin &amp; Sensitive Cell tabs are RBAC-gated here.
                </div>
              </div>

              {/* Main Workspace (1130px) */}
              <div style={{ flex: 1, padding: 20, overflow: "hidden" }}>
                {/* STEP 1: REVIEW QUEUE */}
                {activeTab === "queue" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <h3 style={{ margin: 0, fontSize: 20, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                          Officer Triage &amp; Review Queue
                        </h3>
                        <p style={{ margin: "2px 0 0 0", fontSize: 13, color: "#64748B" }}>
                          Live Grievance Dispatch Stream · Mapped to Category Master &amp; Policy Gate
                        </p>
                      </div>
                      <span
                        style={{
                          fontSize: 12,
                          fontWeight: 700,
                          backgroundColor: "#EFF6FF",
                          color: "#2563EB",
                          padding: "5px 12px",
                          borderRadius: 999,
                        }}
                      >
                        Simulated Queue Data
                      </span>
                    </div>

                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 14,
                        overflow: "hidden",
                      }}
                    >
                      <div
                        style={{
                          display: "grid",
                          gridTemplateColumns: "180px 210px 210px 180px 120px 1fr",
                          padding: "12px 16px",
                          backgroundColor: "#F8FAFC",
                          borderBottom: "1px solid #E2E8F0",
                          fontSize: 11.5,
                          fontWeight: 800,
                          color: "#475569",
                          textTransform: "uppercase",
                        }}
                      >
                        <span>Reference ID</span>
                        <span>Citizen / Location</span>
                        <span>Category</span>
                        <span>Policy Decision</span>
                        <span>SLA</span>
                        <span style={{ textAlign: "right" }}>Action</span>
                      </div>

                      {[
                        {
                          id: "#GRV-20261109-0042",
                          loc: "Pranav K. · Vishnupuri, Gate 4",
                          cat: "Water Supply > Pipe Leakage",
                          pol: "AUTO_ROUTE (0.94)",
                          polBg: "#DBEAFE",
                          polCol: "#1D4ED8",
                          sla: "2 Days (On Track)",
                          slaCol: "#16A34A",
                          btn: "Open Case",
                          highlight: true,
                        },
                        {
                          id: "#GRV-20261109-0017",
                          loc: "Citizen-**18 · Station Road",
                          cat: "Roads > Potholes",
                          pol: "AI_SYSTEM (0.89)",
                          polBg: "#EDE9FE",
                          polCol: "#6D28D9",
                          sla: "5d / 7d (At Risk)",
                          slaCol: "#D97706",
                          btn: "Inspect Trace",
                          highlight: false,
                        },
                        {
                          id: "#GRV-102915",
                          loc: "ANON-7F3A · Restricted",
                          cat: "Harassment (Sensitive)",
                          pol: "HUMAN_REVIEW_RESTRICTED",
                          polBg: "#FEE2E2",
                          polCol: "#DC2626",
                          sla: "24 Hours",
                          slaCol: "#DC2626",
                          btn: "Sensitive Review",
                          highlight: false,
                        },
                      ].map((row) => (
                        <div
                          key={row.id}
                          style={{
                            display: "grid",
                            gridTemplateColumns: "180px 210px 210px 180px 120px 1fr",
                            padding: "16px",
                            borderBottom: "1px solid #F1F5F9",
                            alignItems: "center",
                            backgroundColor: row.highlight ? "#F5F3FF" : "#FFFFFF",
                          }}
                        >
                          <span
                            style={{
                              fontSize: 13,
                              fontWeight: 700,
                              color: row.highlight ? "#7C3AED" : "#0F172A",
                              fontFamily: civicTypography.monoFont,
                            }}
                          >
                            {row.id}
                          </span>
                          <span style={{ fontSize: 13, color: "#334155", fontWeight: 500 }}>{row.loc}</span>
                          <span style={{ fontSize: 13, color: "#0F172A", fontWeight: 600 }}>{row.cat}</span>
                          <div>
                            <span
                              style={{
                                fontSize: 11,
                                fontWeight: 700,
                                backgroundColor: row.polBg,
                                color: row.polCol,
                                padding: "4px 8px",
                                borderRadius: 999,
                              }}
                            >
                              {row.pol}
                            </span>
                          </div>
                          <span style={{ fontSize: 12.5, fontWeight: 700, color: row.slaCol }}>
                            {row.sla}
                          </span>
                          <div style={{ textAlign: "right" }}>
                            <span
                              style={{
                                display: "inline-block",
                                fontSize: 12.5,
                                fontWeight: 700,
                                backgroundColor: row.highlight ? "#7C3AED" : "#FFFFFF",
                                color: row.highlight ? "#FFFFFF" : "#334155",
                                border: `1px solid ${row.highlight ? "#7C3AED" : "#CBD5E1"}`,
                                padding: "7px 14px",
                                borderRadius: 8,
                              }}
                            >
                              {row.btn}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* STEP 2 & 3: CASE DETAIL + CATEGORY MASTER MATCH */}
                {activeTab === "detail" && (
                  <div style={{ display: "grid", gridTemplateColumns: "1.15fr 0.85fr", gap: 18, height: "100%" }}>
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: `2px solid ${currentStep === 1 ? "#7C3AED" : "#E2E8F0"}`,
                        borderRadius: 16,
                        padding: 18,
                        display: "flex",
                        flexDirection: "column",
                        gap: 14,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span
                          style={{
                            fontSize: 16,
                            fontWeight: 800,
                            color: "#0F172A",
                            fontFamily: civicTypography.monoFont,
                          }}
                        >
                          #GRV-20261109-0042
                        </span>
                        <span
                          style={{
                            fontSize: 11.5,
                            fontWeight: 700,
                            backgroundColor: "#FFFBEB",
                            color: "#B45309",
                            border: "1px solid #FDE68A",
                            padding: "4px 10px",
                            borderRadius: 999,
                          }}
                        >
                          AI-generated summary (Unverified)
                        </span>
                      </div>

                      <div
                        style={{
                          backgroundColor: "#F8FAFC",
                          borderRadius: 12,
                          padding: 13,
                          border: "1px solid #E2E8F0",
                        }}
                      >
                        <div style={{ fontSize: 11, fontWeight: 700, color: "#64748B", marginBottom: 4 }}>
                          ORIGINAL MARATHI VOICE TRANSCRIPT (WHISPER STT)
                        </div>
                        <div style={{ fontSize: 14, fontWeight: 600, color: "#0F172A" }}>
                          &ldquo;आमच्या भागात पाण्याची पाइपलाइन फुटली आहे, खूप पाणी वाया जात आहे.&rdquo;
                        </div>
                      </div>

                      <div
                        style={{
                          backgroundColor: "#EFF6FF",
                          borderRadius: 12,
                          padding: 13,
                          border: "1px solid #BFDBFE",
                        }}
                      >
                        <div style={{ fontSize: 11, fontWeight: 700, color: "#1D4ED8", marginBottom: 4 }}>
                          STRUCTURED AI SUMMARY (CONFIRMED BY CITIZEN)
                        </div>
                        <div style={{ fontSize: 14, fontWeight: 600, color: "#0F172A", lineHeight: 1.45 }}>
                          Water supply pipeline burst near Vishnupuri, Gate 4 causing continuous street flooding and service loss.
                        </div>
                      </div>

                      <div style={{ display: "flex", gap: 12 }}>
                        <div
                          style={{
                            flex: 1,
                            backgroundColor: "#F8FAFC",
                            border: "1px solid #E2E8F0",
                            borderRadius: 12,
                            padding: 12,
                          }}
                        >
                          <div style={{ fontSize: 11, fontWeight: 700, color: "#64748B" }}>CITIZEN</div>
                          <div style={{ fontSize: 14, fontWeight: 700, color: "#0F172A", marginTop: 2 }}>
                            Pranav Khaire
                          </div>
                        </div>
                        <div
                          style={{
                            flex: 1,
                            backgroundColor: "#F8FAFC",
                            border: "1px solid #E2E8F0",
                            borderRadius: 12,
                            padding: 12,
                          }}
                        >
                          <div style={{ fontSize: 11, fontWeight: 700, color: "#64748B" }}>VERIFIED LOCATION</div>
                          <div style={{ fontSize: 14, fontWeight: 700, color: "#16A34A", marginTop: 2 }}>
                            Vishnupuri, Gate 4
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Right: Category Master Source of Truth */}
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: `2px solid ${currentStep === 2 ? "#2563EB" : "#E2E8F0"}`,
                        borderRadius: 16,
                        padding: 18,
                        boxShadow:
                          currentStep === 2 ? "0 12px 28px -8px rgba(37, 99, 235, 0.25)" : "none",
                      }}
                    >
                      <div style={{ fontSize: 12, fontWeight: 800, color: "#2563EB", textTransform: "uppercase" }}>
                        Category Master (Source of Truth)
                      </div>
                      <h4 style={{ margin: "4px 0 14px 0", fontSize: 18, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                        Deterministic Lookup: CAT-020
                      </h4>
                      {[
                        ["Category", "Water Supply > Pipe Leakage"],
                        ["Responsible Dept", "Public Health Engineering (PHE)"],
                        ["Default Assignee", "water.supply@college.edu"],
                        ["Target SLA", "2 Days"],
                        ["Sensitive Flag", "false (Standard Queue)"],
                        ["Identity-Hiding", "false"],
                        ["Severity Weight", "0.40"],
                      ].map(([k, v]) => (
                        <div
                          key={k}
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "10px 0",
                            borderBottom: "1px solid #F1F5F9",
                            fontSize: 13,
                          }}
                        >
                          <span style={{ color: "#64748B", fontWeight: 600 }}>{k}</span>
                          <span style={{ color: "#0F172A", fontWeight: 700, fontFamily: civicTypography.monoFont }}>
                            {v}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* STEP 4: RAG EVIDENCE (H-0311, H-0204) */}
                {activeTab === "rag" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <h3 style={{ margin: 0, fontSize: 20, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                          Agent 3 · Case Memory (RAG) Precedent Pack
                        </h3>
                        <p style={{ margin: "2px 0 0 0", fontSize: 13, color: "#64748B" }}>
                          Querying Qdrant `grievances_v1` · PII scrubbed prior to embedding
                        </p>
                      </div>
                      <span
                        style={{
                          fontSize: 12,
                          fontWeight: 700,
                          backgroundColor: "#F0FDFA",
                          color: "#0D9488",
                          border: "1px solid #99F6E4",
                          padding: "6px 12px",
                          borderRadius: 999,
                        }}
                      >
                        Evidence Supports Decision (Never Decides Alone)
                      </span>
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
                      {[
                        {
                          id: "H-0311",
                          sim: "0.92",
                          title: "Main pipe joint burst near Vishnupuri road",
                          res: "Resolved in 2 days · Public Health Engineering",
                          note: "Valve isolated, steel clamp fitted, pressure verified.",
                        },
                        {
                          id: "H-0204",
                          sim: "0.86",
                          title: "Gate 4 supply line crack & leakage",
                          res: "Resolved in 2 days · Public Health Engineering",
                          note: "Emergency crew patched joint; citizen confirmed.",
                        },
                      ].map((caseItem) => (
                        <div
                          key={caseItem.id}
                          style={{
                            backgroundColor: "#FFFFFF",
                            border: "2px solid #99F6E4",
                            borderRadius: 16,
                            padding: 18,
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <span
                              style={{
                                fontSize: 15,
                                fontWeight: 800,
                                color: "#0D9488",
                                fontFamily: civicTypography.monoFont,
                              }}
                            >
                              {caseItem.id}
                            </span>
                            <span
                              style={{
                                fontSize: 12,
                                fontWeight: 800,
                                backgroundColor: "#DCFCE7",
                                color: "#15803D",
                                padding: "4px 10px",
                                borderRadius: 999,
                                fontFamily: civicTypography.monoFont,
                              }}
                            >
                              Similarity: {caseItem.sim}
                            </span>
                          </div>
                          <div style={{ fontSize: 15.5, fontWeight: 700, color: "#0F172A", marginTop: 10 }}>
                            {caseItem.title}
                          </div>
                          <div style={{ fontSize: 13, color: "#475569", marginTop: 6, lineHeight: 1.45 }}>
                            {caseItem.note}
                          </div>
                          <div style={{ fontSize: 12, fontWeight: 700, color: "#0D9488", marginTop: 12 }}>
                            ✓ {caseItem.res}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* STEP 5: DUPLICATE SUGGESTION (INC-20261109-0018) */}
                {activeTab === "dup" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                    <div
                      style={{
                        backgroundColor: "#EEF2FF",
                        border: "2px solid #4F46E5",
                        borderRadius: 16,
                        padding: 18,
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                      }}
                    >
                      <div>
                        <div style={{ fontSize: 11.5, fontWeight: 800, color: "#4F46E5", textTransform: "uppercase" }}>
                          Agent 4 · Human Duplicate Suggestion (Score: 0.79)
                        </div>
                        <h3 style={{ margin: "2px 0 0 0", fontSize: 20, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                          Link to Incident Cluster: INC-20261109-0018
                        </h3>
                      </div>
                      <span
                        style={{
                          fontSize: 12.5,
                          fontWeight: 800,
                          backgroundColor: "#DCFCE7",
                          color: "#15803D",
                          border: "1px solid #86EFAC",
                          padding: "8px 14px",
                          borderRadius: 10,
                        }}
                      >
                        ✓ Individual Tickets Preserved (Zero Silent Drops)
                      </span>
                    </div>

                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 16,
                        padding: 18,
                      }}
                    >
                      <div style={{ fontSize: 13, fontWeight: 800, color: "#475569", marginBottom: 12 }}>
                        MEMBER TICKETS IN INC-20261109-0018 (ALL RETAIN UNIQUE IDS &amp; NOTIFICATIONS)
                      </div>
                      {[
                        { id: "#GRV-20261109-0042", rep: "Citizen-***4 (Pranav K.)", loc: "Vishnupuri, Gate 4", status: "Active · Linked" },
                        { id: "#GRV-20261109-0039", rep: "Citizen-***9", loc: "Vishnupuri Main Valve", status: "Active · Linked" },
                      ].map((m) => (
                        <div
                          key={m.id}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            padding: "13px 16px",
                            borderRadius: 12,
                            backgroundColor: "#F8FAFC",
                            border: "1px solid #E2E8F0",
                            marginBottom: 10,
                          }}
                        >
                          <span style={{ fontWeight: 800, color: "#4F46E5", fontFamily: civicTypography.monoFont }}>
                            {m.id}
                          </span>
                          <span style={{ fontSize: 13, color: "#334155" }}>{m.rep}</span>
                          <span style={{ fontSize: 13, color: "#0F172A", fontWeight: 600 }}>{m.loc}</span>
                          <span
                            style={{
                              fontSize: 11.5,
                              fontWeight: 700,
                              backgroundColor: "#DCFCE7",
                              color: "#15803D",
                              padding: "4px 10px",
                              borderRadius: 999,
                            }}
                          >
                            {m.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* STEP 6 & 7: POLICY FLAGS + APPROVE & DISPATCH */}
                {activeTab === "policy" && (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18, height: 410 }}>
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "2px solid #2563EB",
                        borderRadius: 16,
                        padding: 20,
                      }}
                    >
                      <div style={{ fontSize: 12, fontWeight: 800, color: "#2563EB", textTransform: "uppercase" }}>
                        Agent 2 · Deterministic Policy Gate
                      </div>
                      <h3 style={{ margin: "4px 0 14px 0", fontSize: 21, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                        Decision: AUTO_ROUTE
                      </h3>
                      {[
                        ["Rule Applied", "R-03 (Category Master Source of Truth)"],
                        ["Sensitivity Flag", "Non-Sensitive (false)"],
                        ["Identity-Hiding", "false"],
                        ["Final Confidence", "0.94 (Threshold >= 0.60)"],
                        ["No Auto-Reject", "Enforced by State Machine"],
                      ].map(([k, v]) => (
                        <div
                          key={k}
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            padding: "10px 0",
                            borderBottom: "1px solid #F1F5F9",
                            fontSize: 13,
                          }}
                        >
                          <span style={{ color: "#64748B", fontWeight: 600 }}>{k}</span>
                          <span style={{ color: "#0F172A", fontWeight: 700 }}>{v}</span>
                        </div>
                      ))}
                    </div>

                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: `2px solid ${actionDispatched ? "#16A34A" : "#7C3AED"}`,
                        borderRadius: 16,
                        padding: 20,
                        display: "flex",
                        flexDirection: "column",
                        justifyContent: "space-between",
                      }}
                    >
                      <div>
                        <div style={{ fontSize: 12, fontWeight: 800, color: "#7C3AED", textTransform: "uppercase" }}>
                          Officer Action Gate
                        </div>
                        <h3 style={{ margin: "4px 0 10px 0", fontSize: 20, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                          Dispatch via Tool Gateway
                        </h3>
                        <p style={{ fontSize: 13.5, color: "#475569", lineHeight: 1.5 }}>
                          Creates work order in Public Health Engineering, dispatches signed webhook, and updates citizen timeline.
                        </p>
                        <div
                          style={{
                            marginTop: 12,
                            backgroundColor: actionDispatched ? "#ECFDF5" : "#F8FAFC",
                            border: `1px solid ${actionDispatched ? "#16A34A" : "#E2E8F0"}`,
                            borderRadius: 12,
                            padding: 12,
                            fontSize: 12.5,
                            fontFamily: civicTypography.monoFont,
                            color: actionDispatched ? "#15803D" : "#334155",
                          }}
                        >
                          {actionDispatched
                            ? "✓ Tool Gateway Executed · WO-20261109-042 Queued in Outbox"
                            : "Ready: ticket.assign + workorder.create (Allowlisted)"}
                        </div>
                      </div>

                      <div
                        style={{
                          backgroundColor: actionDispatched ? "#16A34A" : "#7C3AED",
                          color: "#FFFFFF",
                          borderRadius: 12,
                          padding: "14px 18px",
                          fontSize: 15,
                          fontWeight: 800,
                          textAlign: "center",
                          boxShadow: "0 10px 22px rgba(124, 58, 237, 0.25)",
                        }}
                      >
                        {actionDispatched ? "Dispatched & Logged ✓" : "Approve & Dispatch Action ✓"}
                      </div>
                    </div>
                  </div>
                )}

                {/* STEP 8: WORK ORDER + EXTERNAL DEPT WEBHOOK */}
                {activeTab === "action" && (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 }}>
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "2px solid #16A34A",
                        borderRadius: 16,
                        padding: 20,
                      }}
                    >
                      <div style={{ fontSize: 12, fontWeight: 800, color: "#16A34A", textTransform: "uppercase" }}>
                        Work Order Dispatched (Agent 6)
                      </div>
                      <h3 style={{ margin: "4px 0 12px 0", fontSize: 22, fontWeight: 800, color: "#0F172A", fontFamily: civicTypography.monoFont }}>
                        WO-20261109-042
                      </h3>
                      <div style={{ fontSize: 13.5, color: "#334155", lineHeight: 1.6 }}>
                        <div><strong>Department:</strong> Public Health Engineering</div>
                        <div><strong>Linked Incident:</strong> INC-20261109-0018</div>
                        <div><strong>Citizen Ticket:</strong> #GRV-20261109-0042</div>
                        <div><strong>Outbox Delivery:</strong> Committed &amp; Retried Safely</div>
                      </div>
                    </div>

                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "2px solid #0D9488",
                        borderRadius: 16,
                        padding: 20,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ fontSize: 12, fontWeight: 800, color: "#0D9488", textTransform: "uppercase" }}>
                          External Dept Webhook
                        </span>
                        <span
                          style={{
                            fontSize: 12,
                            fontWeight: 800,
                            backgroundColor: "#DCFCE7",
                            color: "#15803D",
                            padding: "4px 10px",
                            borderRadius: 999,
                            fontFamily: civicTypography.monoFont,
                          }}
                        >
                          200 OK · Signed
                        </span>
                      </div>
                      <div
                        style={{
                          marginTop: 12,
                          backgroundColor: "#0F172A",
                          color: "#E2E8F0",
                          borderRadius: 12,
                          padding: 13,
                          fontSize: 11.5,
                          fontFamily: civicTypography.monoFont,
                          lineHeight: 1.55,
                        }}
                      >
                        POST https://phe-dept.webhook/events
                        <br />
                        X-Signature: sha256=9f8a4c...e102
                        <br />
                        event: &quot;workorder.created&quot;
                        <br />
                        work_order_id: &quot;WO-20261109-042&quot;
                      </div>
                      <div style={{ marginTop: 10, fontSize: 12, fontWeight: 700, color: "#475569" }}>
                        Webhook Integration Only · External departments are not a 3rd Voice2Fix app
                      </div>
                    </div>
                  </div>
                )}

                {/* STEP 9: SLA RISK BOARD */}
                {activeTab === "sla" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    <h3 style={{ margin: 0, fontSize: 20, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                      Agent 5 · Predictive SLA Risk Board (Parallel Monitor)
                    </h3>
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 16,
                        padding: 16,
                        display: "flex",
                        flexDirection: "column",
                        gap: 10,
                      }}
                    >
                      {[
                        {
                          id: "#GRV-20261109-0042",
                          cat: "Water Supply > Pipe Leakage",
                          age: "4h / 2d SLA",
                          status: "On Track",
                          bg: "#DCFCE7",
                          col: "#15803D",
                        },
                        {
                          id: "#GRV-20261109-0017",
                          cat: "Roads > Potholes",
                          age: "5d / 7d SLA · Stagnant 48h",
                          status: "At Risk · Pre-Breach Alert",
                          bg: "#FEE2E2",
                          col: "#DC2626",
                        },
                        {
                          id: "#GRV-20261109-0023",
                          cat: "Water Supply · Ward 12",
                          age: "3d / 5d SLA",
                          status: "Watchlist",
                          bg: "#FEF3C7",
                          col: "#B45309",
                        },
                      ].map((row) => (
                        <div
                          key={row.id}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            padding: "14px 16px",
                            borderRadius: 12,
                            backgroundColor: "#F8FAFC",
                            border: "1px solid #E2E8F0",
                          }}
                        >
                          <span style={{ fontWeight: 800, fontFamily: civicTypography.monoFont, color: "#0F172A" }}>
                            {row.id}
                          </span>
                          <span style={{ fontSize: 13.5, fontWeight: 600, color: "#334155" }}>{row.cat}</span>
                          <span style={{ fontSize: 13, color: "#475569" }}>{row.age}</span>
                          <span
                            style={{
                              fontSize: 12,
                              fontWeight: 800,
                              backgroundColor: row.bg,
                              color: row.col,
                              padding: "5px 12px",
                              borderRadius: 999,
                            }}
                          >
                            {row.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* STEP 10: AUDIT TIMELINE & LANGFUSE TRACE */}
                {activeTab === "audit" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 16,
                        padding: 16,
                      }}
                    >
                      <div style={{ fontSize: 12, fontWeight: 800, color: "#475569", marginBottom: 10 }}>
                        APPEND-ONLY AUDIT TIMELINE (#GRV-20261109-0042)
                      </div>
                      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                        {[
                          { actor: "CITIZEN", bg: "#EDE9FE", col: "#6D28D9", msg: "Confirmed draft DRF-0042 -> #GRV-20261109-0042" },
                          { actor: "AI_SYSTEM", bg: "#DBEAFE", col: "#1D4ED8", msg: "Agent 2 AUTO_ROUTE · CAT-020 · Conf 0.94" },
                          { actor: "HUMAN", bg: "#CCFBF1", col: "#0F766E", msg: "Officer approved work order dispatch via Tool Gateway" },
                          { actor: "DEPARTMENT", bg: "#DCFCE7", col: "#15803D", msg: "Signed webhook callback · WO-20261109-042 accepted (200 OK)" },
                        ].map((ev) => (
                          <div
                            key={ev.actor}
                            style={{
                              display: "flex",
                              alignItems: "center",
                              gap: 12,
                              padding: "8px 12px",
                              borderRadius: 10,
                              backgroundColor: "#F8FAFC",
                            }}
                          >
                            <span
                              style={{
                                fontSize: 11,
                                fontWeight: 800,
                                backgroundColor: ev.bg,
                                color: ev.col,
                                padding: "3px 9px",
                                borderRadius: 6,
                                minWidth: 98,
                                textAlign: "center",
                                fontFamily: civicTypography.monoFont,
                              }}
                            >
                              {ev.actor}
                            </span>
                            <span style={{ fontSize: 13, fontWeight: 600, color: "#0F172A" }}>{ev.msg}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Dark Trace Card matching figma-board-command.png */}
                    <div
                      style={{
                        backgroundColor: "#0F172A",
                        border: "1px solid #334155",
                        borderRadius: 16,
                        padding: 16,
                        color: "#FFFFFF",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 10 }}>
                        <span style={{ fontSize: 14, fontWeight: 700, fontFamily: FONTS.heading }}>
                          Live Agentic Chain of Thought (Trace #TRC-892109)
                        </span>
                        <span style={{ fontSize: 12, color: "#34D399", fontFamily: civicTypography.monoFont }}>
                          Duration: 2.4s · Langfuse Verified
                        </span>
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 10 }}>
                        {[
                          { t: "1. INTAKE AGENT", c: "#A78BFA", d: "Marathi audio parsed -> CAT-020", m: "Conf: 0.96" },
                          { t: "2. RAG MEMORY", c: "#60A5FA", d: "Matched H-0311 & H-0204", m: "Sim: 0.92" },
                          { t: "3. POLICY AGENT", c: "#FBBF24", d: "Sensitive=False · R-03", m: "AUTO_ROUTE" },
                          { t: "4. ACTION AGENT", c: "#34D399", d: "WO-042 + Signed Webhook", m: "200 OK (0.4s)" },
                        ].map((box) => (
                          <div
                            key={box.t}
                            style={{
                              backgroundColor: "#1E293B",
                              border: "1px solid #334155",
                              borderRadius: 10,
                              padding: 10,
                            }}
                          >
                            <div style={{ fontSize: 11, fontWeight: 800, color: box.c }}>{box.t}</div>
                            <div style={{ fontSize: 11.5, color: "#CBD5E1", marginTop: 4 }}>{box.d}</div>
                            <div style={{ fontSize: 11, color: "#34D399", marginTop: 6, fontFamily: civicTypography.monoFont }}>
                              {box.m}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Animated Cursor running inside BrowserFrame content */}
            <AnimatedCursor
              keyframes={cursorKeyframes}
              rippleColor="rgba(37, 99, 235, 0.35)"
            />
          </div>
        </BrowserFrame>
      </div>

      {/* Right Column: Compact 10-Step Officer Action Tracker (430px) */}
      <div
        style={{
          flex: 1,
          backgroundColor: "#FFFFFF",
          border: "1px solid #E2E8F0",
          borderRadius: 18,
          padding: "16px 18px",
          height: 700,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          boxShadow: "0 10px 28px rgba(15, 23, 42, 0.05)",
        }}
      >
        <div>
          <div style={{ fontSize: 11.5, fontWeight: 800, color: "#2563EB", textTransform: "uppercase", fontFamily: FONTS.heading }}>
            Part 6B · Officer Command Center
          </div>
          <h3 style={{ margin: "2px 0 10px 0", fontSize: 20, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
            10 Officer Workflow Actions
          </h3>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: 1, justifyContent: "space-between" }}>
          {OFFICER_STEPS.map((step, idx) => {
            const isActive = idx === currentStep;
            const isDone = idx < currentStep;
            const enter = spring({
              frame,
              fps,
              delay: Math.min(idx * 2, 18),
              config: { mass: 0.7, damping: 15, stiffness: 120 },
            });

            return (
              <div
                key={step.num}
                style={{
                  borderRadius: 11,
                  padding: "7px 11px",
                  backgroundColor: isActive ? "#EFF6FF" : isDone ? "#F0FDF4" : "#F8FAFC",
                  border: `1.5px solid ${isActive ? "#2563EB" : isDone ? "#BBF7D0" : "#E2E8F0"}`,
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  opacity: enter * (idx > currentStep ? 0.65 : 1),
                }}
              >
                <div
                  style={{
                    width: 24,
                    height: 24,
                    borderRadius: 7,
                    backgroundColor: isActive ? "#2563EB" : isDone ? "#16A34A" : "#E2E8F0",
                    color: isActive || isDone ? "#FFFFFF" : "#475569",
                    fontSize: 11.5,
                    fontWeight: 800,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                  }}
                >
                  {isDone ? "✓" : step.num}
                </div>
                <div style={{ minWidth: 0 }}>
                  <div
                    style={{
                      fontSize: 12.5,
                      fontWeight: 700,
                      color: "#0F172A",
                      fontFamily: FONTS.heading,
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {step.title}
                  </div>
                  <div
                    style={{
                      fontSize: 11,
                      color: isActive ? "#1D4ED8" : "#475569",
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {step.detail}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
