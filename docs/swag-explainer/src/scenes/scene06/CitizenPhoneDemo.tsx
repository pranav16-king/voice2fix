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
  FadeIn,
  Icon,
  PhoneFrame,
  StatusBarIcons,
  type CursorKeyframe,
} from "../../components/appshot";
import { civicTypography } from "../../app-config";
import { FONTS } from "../../fonts";

const CITIZEN_STEPS = [
  { num: 1, title: "Opens Citizen App", detail: "Namaskar, Pranav · 6 Agents Active", start: 0 },
  { num: 2, title: "Taps Voice Input", detail: "One-tap multilingual voice intake", start: 34 },
  { num: 3, title: "Speaks Marathi Complaint", detail: "Water pipeline burst reported naturally", start: 68 },
  { num: 4, title: "Agent 1 Generates Editable Draft", detail: "DRF-20261109-0042 · Draft ≠ Ticket", start: 108 },
  { num: 5, title: "Citizen Fixes Missing Location", detail: "Fills 'Vishnupuri, Gate 4' before submit", start: 148 },
  { num: 6, title: "Taps Confirm & Submit ✓", detail: "Explicit Citizen Confirmation Gate", start: 188 },
  { num: 7, title: "Ticket #GRV-20261109-0042 Created", detail: "Zero silent drop guarantee recorded", start: 224 },
  { num: 8, title: "Views Live Ticket Timeline", detail: "Intake → PHE Assigned → Work Order", start: 258 },
  { num: 9, title: "Receives Resolution Notification", detail: "Department marks repair completed", start: 296 },
  { num: 10, title: "Chooses Confirm or Dispute", detail: "Citizen controls closure or reopen", start: 332 },
];

export const CitizenPhoneDemo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Determine current step index (0..9)
  let currentStep = 0;
  for (let i = CITIZEN_STEPS.length - 1; i >= 0; i--) {
    if (frame >= CITIZEN_STEPS[i].start) {
      currentStep = i;
      break;
    }
  }

  // Exit fade at end of 6A (frames 354..368)
  const exitOpacity = interpolate(frame, [354, 368], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Phone screen view mapping
  const screenView: "home" | "intake" | "draft" | "success" | "timeline" =
    frame < 52
      ? "home"
      : frame < 108
      ? "intake"
      : frame < 224
      ? "draft"
      : frame < 258
      ? "success"
      : "timeline";

  const locationTypedLen = Math.floor(
    interpolate(frame, [154, 182], [0, 19], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );
  const locationText = "Vishnupuri, Gate 4".slice(0, locationTypedLen);
  const locationFixed = frame >= 180;

  const cursorKeyframes: CursorKeyframe[] = [
    { frame: 10, x: 250, y: 420 },
    { frame: 44, x: 112, y: 288, click: true }, // Tap Voice Note button
    { frame: 88, x: 196, y: 760 }, // Hover bottom mic during speech
    { frame: 132, x: 196, y: 332 }, // Hover missing location field
    { frame: 156, x: 196, y: 332, click: true }, // Click location field to fix
    { frame: 194, x: 196, y: 438 }, // Move to Confirm & Submit
    { frame: 208, x: 196, y: 438, click: true }, // Click Confirm & Submit
    { frame: 245, x: 196, y: 420 }, // Ticket #GRV-20261109-0042 Created
    { frame: 315, x: 196, y: 145 }, // View Resolution Notification
    { frame: 348, x: 110, y: 448 }, // Hover Confirm / Dispute actions
  ];

  // Waveform bars for Marathi voice input
  const waveHeights = [10, 22, 16, 28, 19, 25, 14, 27, 20, 13, 24, 17];

  return (
    <div
      style={{
        display: "flex",
        gap: 36,
        width: "100%",
        height: 768,
        alignItems: "center",
        opacity: exitOpacity,
      }}
    >
      {/* Sound effects synced to Citizen Phone clicks & confirmations */}
      <Sequence from={42} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={154} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={206} durationInFrames={20}>
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={224} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={296} durationInFrames={45}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.26} />
      </Sequence>

      {/* Left Column: Faithful iPhone 16 Pro Mobile App Mockup */}
      <div
        style={{
          width: 470,
          height: 750,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          position: "relative",
        }}
      >
        <div
          style={{
            marginBottom: 8,
            padding: "4px 12px",
            borderRadius: 999,
            backgroundColor: "#F5F3FF",
            border: "1px solid #DDD6FE",
            fontSize: 12,
            fontWeight: 700,
            color: "#6D28D9",
            fontFamily: FONTS.heading,
          }}
        >
          Citizen Mobile App · Step {currentStep + 1} of 10
        </div>

        <div
          style={{
            width: 393,
            height: 690,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <PhoneFrame device="iphone-16-pro" scale={0.77} delay={0} screenBackground="#FFFFFF">
            <div
              style={{
                width: "100%",
                height: "100%",
                backgroundColor: "#F8FAFC",
                display: "flex",
                flexDirection: "column",
                position: "relative",
                fontFamily: FONTS.body,
              }}
            >
              {/* iOS Status Bar */}
              <div
                style={{
                  height: 54,
                  padding: "16px 24px 0 24px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  backgroundColor: "#FFFFFF",
                }}
              >
                <span style={{ fontSize: 14, fontWeight: 700, color: "#0F172A" }}>9:41</span>
                <StatusBarIcons color="#0F172A" />
              </div>

              {/* Dynamic Screen Body */}
              <div style={{ flex: 1, padding: "12px 16px", overflow: "hidden", position: "relative" }}>
                {/* SCREEN 1: HOME */}
                {screenView === "home" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    {/* Header Greeting matching ui-citizen-home.png */}
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        borderRadius: 16,
                        padding: 14,
                        border: "1px solid #E2E8F0",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <div
                          style={{
                            width: 40,
                            height: 40,
                            borderRadius: "50%",
                            backgroundColor: "#7C3AED",
                            color: "#FFFFFF",
                            fontWeight: 800,
                            fontSize: 15,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                          }}
                        >
                          PK
                        </div>
                        <div>
                          <div style={{ fontSize: 15, fontWeight: 800, color: "#0F172A" }}>
                            Namaskar, Pranav
                          </div>
                          <div style={{ fontSize: 11, color: "#64748B" }}>
                            Chhatrapati Sambhajinagar · Citizen
                          </div>
                        </div>
                      </div>
                      <span
                        style={{
                          fontSize: 10.5,
                          fontWeight: 700,
                          backgroundColor: "#ECFDF5",
                          color: "#065F46",
                          border: "1px solid #A7F3D0",
                          padding: "4px 8px",
                          borderRadius: 999,
                        }}
                      >
                        ● 6 Agents Active
                      </span>
                    </div>

                    {/* Hero Report Card */}
                    <div
                      style={{
                        borderRadius: 20,
                        padding: 18,
                        background: "linear-gradient(135deg, #7C3AED 0%, #6D28D9 60%, #4F46E5 100%)",
                        color: "#FFFFFF",
                        boxShadow: "0 12px 24px rgba(124, 58, 237, 0.28)",
                      }}
                    >
                      <span
                        style={{
                          fontSize: 10,
                          fontWeight: 700,
                          backgroundColor: "rgba(255,255,255,0.18)",
                          padding: "3px 9px",
                          borderRadius: 999,
                          letterSpacing: "0.06em",
                        }}
                      >
                        MULTIMODAL INTAKE ACTIVE
                      </span>
                      <div
                        style={{
                          fontSize: 22,
                          fontWeight: 800,
                          marginTop: 8,
                          fontFamily: FONTS.heading,
                        }}
                      >
                        Report a Grievance
                      </div>
                      <div style={{ fontSize: 12, opacity: 0.9, marginTop: 4, lineHeight: 1.4 }}>
                        Speak, type or upload photo in Marathi, Hindi or English.
                      </div>
                      <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
                        <div
                          style={{
                            flex: 1,
                            backgroundColor: "#FFFFFF",
                            color: "#6D28D9",
                            borderRadius: 999,
                            padding: "10px 12px",
                            fontWeight: 800,
                            fontSize: 13,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                            gap: 6,
                            boxShadow: frame >= 34 ? "0 0 0 3px rgba(255,255,255,0.45)" : "none",
                          }}
                        >
                          <Icon name="mic" size={15} color="#6D28D9" />
                          Voice Note
                        </div>
                        <div
                          style={{
                            flex: 1,
                            backgroundColor: "rgba(255,255,255,0.2)",
                            color: "#FFFFFF",
                            borderRadius: 999,
                            padding: "10px 12px",
                            fontWeight: 700,
                            fontSize: 13,
                            textAlign: "center",
                          }}
                        >
                          Type Issue
                        </div>
                      </div>
                    </div>

                    {/* Recent Grievances matching ui-citizen-home.png */}
                    <div style={{ fontSize: 13.5, fontWeight: 800, color: "#0F172A" }}>
                      Recent Grievances
                    </div>
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        borderRadius: 14,
                        padding: 13,
                        border: "1px solid #E2E8F0",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span
                          style={{
                            fontSize: 11,
                            fontFamily: civicTypography.monoFont,
                            color: "#64748B",
                          }}
                        >
                          #GRV-20261109-0017
                        </span>
                        <span
                          style={{
                            fontSize: 10,
                            fontWeight: 700,
                            backgroundColor: "#FFFBEB",
                            color: "#B45309",
                            padding: "2px 8px",
                            borderRadius: 999,
                          }}
                        >
                          In Progress · 5d SLA
                        </span>
                      </div>
                      <div style={{ fontSize: 14, fontWeight: 700, color: "#0F172A", marginTop: 4 }}>
                        Potholes near main road
                      </div>
                      <div style={{ fontSize: 11.5, color: "#64748B", marginTop: 3 }}>
                        Public Works · Station Road, Ward 4
                      </div>
                    </div>
                  </div>
                )}

                {/* SCREEN 2: CONVERSATIONAL VOICE INTAKE */}
                {screenView === "intake" && (
                  <div style={{ display: "flex", flexDirection: "column", height: "100%", gap: 12 }}>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        paddingBottom: 8,
                        borderBottom: "1px solid #E2E8F0",
                      }}
                    >
                      <span style={{ fontSize: 12, color: "#64748B", fontWeight: 600 }}>← Dashboard</span>
                      <span style={{ fontSize: 13.5, fontWeight: 800, color: "#0F172A", whiteSpace: "nowrap" }}>
                        Voice2Fix Intake
                      </span>
                      <span style={{ fontSize: 11, fontWeight: 700, color: "#16A34A" }}>● Online</span>
                    </div>

                    {/* Bot prompt */}
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 16,
                        padding: 12,
                        fontSize: 12.5,
                        color: "#0F172A",
                        lineHeight: 1.45,
                      }}
                    >
                      <strong>Namaskar!</strong> Speak in Marathi, Hindi, or English. I will draft your grievance for review.
                    </div>

                    {/* Marathi Voice Bubble */}
                    {frame >= 66 && (
                      <div
                        style={{
                          alignSelf: "flex-end",
                          maxWidth: "90%",
                          backgroundColor: "#7C3AED",
                          color: "#FFFFFF",
                          borderRadius: 16,
                          padding: 13,
                          boxShadow: "0 8px 18px rgba(124, 58, 237, 0.22)",
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 8 }}>
                          <div
                            style={{
                              width: 24,
                              height: 24,
                              borderRadius: "50%",
                              backgroundColor: "rgba(255,255,255,0.2)",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                            }}
                          >
                            <Icon name="mic" size={13} color="#FFFFFF" />
                          </div>
                          <div style={{ display: "flex", alignItems: "center", gap: 3, height: 26 }}>
                            {waveHeights.map((h, i) => {
                              const anim =
                                0.55 + 0.45 * Math.abs(Math.sin(frame * 0.28 + i * 0.7));
                              return (
                                <div
                                  key={i}
                                  style={{
                                    width: 3,
                                    height: h * anim,
                                    borderRadius: 2,
                                    backgroundColor: "#FFFFFF",
                                  }}
                                />
                              );
                            })}
                          </div>
                          <span style={{ fontSize: 11, fontFamily: civicTypography.monoFont }}>
                            0:14 · MR
                          </span>
                        </div>
                        <div style={{ fontSize: 13.5, fontWeight: 600, lineHeight: 1.45 }}>
                          &ldquo;आमच्या भागात पाण्याची पाइपलाइन फुटली आहे, खूप पाणी वाया जात आहे.&rdquo;
                        </div>
                      </div>
                    )}

                    {/* Agent 1 Structuring Chip */}
                    {frame >= 88 && (
                      <div
                        style={{
                          backgroundColor: "#F5F3FF",
                          border: "1px solid #DDD6FE",
                          borderRadius: 14,
                          padding: 12,
                          fontSize: 12,
                          color: "#4C1D95",
                        }}
                      >
                        <div style={{ fontWeight: 800, marginBottom: 3 }}>
                          Agent 1 · Whisper STT + Category Master
                        </div>
                        <div>
                          Detected: <strong>Water Supply &gt; Pipe Leakage</strong>. Location incomplete — preparing editable draft...
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* SCREEN 3: AI DRAFT VERIFICATION & LOCATION FIX */}
                {screenView === "draft" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    <div>
                      <div style={{ fontSize: 10.5, fontWeight: 800, color: "#7C3AED", letterSpacing: "0.08em" }}>
                        CITIZEN CONFIRMATION GATE
                      </div>
                      <div style={{ fontSize: 18, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                        AI Draft Verification
                      </div>
                    </div>

                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        borderRadius: 16,
                        padding: 14,
                        border: "1px solid #E2E8F0",
                        display: "flex",
                        flexDirection: "column",
                        gap: 10,
                      }}
                    >
                      <div>
                        <div style={{ fontSize: 10, fontWeight: 700, color: "#64748B" }}>DRAFT REFERENCE ID</div>
                        <div
                          style={{
                            fontSize: 13.5,
                            fontWeight: 700,
                            color: "#7C3AED",
                            fontFamily: civicTypography.monoFont,
                          }}
                        >
                          DRF-20261109-0042
                        </div>
                      </div>

                      <div>
                        <div style={{ fontSize: 10, fontWeight: 700, color: "#64748B", marginBottom: 3 }}>
                          CATEGORY (SOURCE OF TRUTH)
                        </div>
                        <div
                          style={{
                            border: "1px solid #CBD5E1",
                            borderRadius: 10,
                            padding: "8px 10px",
                            fontSize: 12.5,
                            fontWeight: 700,
                            color: "#0F172A",
                            backgroundColor: "#F8FAFC",
                          }}
                        >
                          Water Supply &gt; Pipe Leakage (PHE)
                        </div>
                      </div>

                      <div>
                        <div style={{ fontSize: 10, fontWeight: 700, color: "#64748B", marginBottom: 3 }}>
                          EXTRACTED DESCRIPTION (EDITABLE)
                        </div>
                        <div
                          style={{
                            border: "1px solid #E2E8F0",
                            borderRadius: 10,
                            padding: "8px 10px",
                            fontSize: 12,
                            color: "#334155",
                            lineHeight: 1.4,
                          }}
                        >
                          Water supply pipeline has burst in our area causing heavy water wastage. Urgent repair requested.
                        </div>
                      </div>

                      {/* Missing Location fixed by citizen */}
                      <div>
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            fontSize: 10,
                            fontWeight: 700,
                            color: locationFixed ? "#16A34A" : "#D97706",
                            marginBottom: 3,
                          }}
                        >
                          <span>LOCATION / LANDMARK</span>
                          <span>{locationFixed ? "✓ Verified" : "⚠ Missing Detail"}</span>
                        </div>
                        <div
                          style={{
                            border: `2px solid ${locationFixed ? "#16A34A" : "#F59E0B"}`,
                            backgroundColor: locationFixed ? "#F0FDF4" : "#FFFBEB",
                            borderRadius: 10,
                            padding: "8px 10px",
                            fontSize: 12.5,
                            fontWeight: 700,
                            color: "#0F172A",
                            minHeight: 36,
                          }}
                        >
                          {locationTypedLen > 0 ? (
                            <>
                              {locationText}
                              {frame < 182 && <span style={{ color: "#7C3AED" }}>|</span>}
                            </>
                          ) : (
                            <span style={{ color: "#B45309", fontWeight: 600 }}>
                              Tap to enter street / gate...
                            </span>
                          )}
                        </div>
                      </div>

                      <div
                        style={{
                          backgroundColor: "#ECFDF5",
                          borderRadius: 10,
                          padding: "8px 10px",
                          fontSize: 11,
                          fontWeight: 700,
                          color: "#065F46",
                        }}
                      >
                        ✓ Draft Never Auto-Submitted · Non-Sensitive (Conf: 0.94)
                      </div>
                    </div>

                    <div
                      style={{
                        background: locationFixed
                          ? "linear-gradient(135deg, #7C3AED 0%, #5B21B6 100%)"
                          : "#CBD5E1",
                        color: "#FFFFFF",
                        borderRadius: 14,
                        padding: "13px 16px",
                        fontSize: 14.5,
                        fontWeight: 800,
                        textAlign: "center",
                        boxShadow: locationFixed
                          ? "0 10px 22px rgba(124, 58, 237, 0.3)"
                          : "none",
                      }}
                    >
                      Confirm &amp; Submit ✓
                    </div>
                  </div>
                )}

                {/* SCREEN 4: SUBMISSION SUCCESS */}
                {screenView === "success" && (
                  <div
                    style={{
                      height: "100%",
                      display: "flex",
                      flexDirection: "column",
                      alignItems: "center",
                      justifyContent: "center",
                      textAlign: "center",
                      gap: 14,
                    }}
                  >
                    <div
                      style={{
                        width: 74,
                        height: 74,
                        borderRadius: "50%",
                        backgroundColor: "#DCFCE7",
                        border: "2px solid #16A34A",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                      }}
                    >
                      <Icon name="check" size={38} color="#16A34A" strokeWidth={3} />
                    </div>
                    <div>
                      <div style={{ fontSize: 22, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
                        Grievance Submitted!
                      </div>
                      <div style={{ fontSize: 12.5, color: "#475569", marginTop: 4 }}>
                        Recorded with zero silent drop guarantee.
                      </div>
                    </div>

                    <div
                      style={{
                        width: "100%",
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 16,
                        padding: 16,
                      }}
                    >
                      <div style={{ fontSize: 10.5, fontWeight: 700, color: "#64748B", textTransform: "uppercase" }}>
                        Official Ticket Reference
                      </div>
                      <div
                        style={{
                          fontSize: 19,
                          fontWeight: 800,
                          color: "#7C3AED",
                          fontFamily: civicTypography.monoFont,
                          marginTop: 4,
                        }}
                      >
                        #GRV-20261109-0042
                      </div>
                      <div
                        style={{
                          marginTop: 10,
                          fontSize: 11.5,
                          fontWeight: 700,
                          color: "#065F46",
                          backgroundColor: "#ECFDF5",
                          padding: "6px 10px",
                          borderRadius: 8,
                        }}
                      >
                        Public Health Eng. · Vishnupuri, Gate 4
                      </div>
                    </div>
                  </div>
                )}

                {/* SCREEN 5: LIVE TIMELINE + NOTIFICATION + CONFIRM/DISPUTE */}
                {screenView === "timeline" && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 11 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <span
                        style={{
                          fontSize: 13,
                          fontWeight: 800,
                          color: "#0F172A",
                          fontFamily: civicTypography.monoFont,
                        }}
                      >
                        #GRV-20261109-0042
                      </span>
                      <span
                        style={{
                          fontSize: 10.5,
                          fontWeight: 700,
                          backgroundColor: frame >= 296 ? "#DCFCE7" : "#FFFBEB",
                          color: frame >= 296 ? "#15803D" : "#B45309",
                          padding: "3px 9px",
                          borderRadius: 999,
                        }}
                      >
                        {frame >= 296 ? "Resolved · Pending Confirm" : "In Progress"}
                      </span>
                    </div>

                    {/* Resolution Notification Card at frame 296+ */}
                    {frame >= 296 && (
                      <div
                        style={{
                          backgroundColor: "#ECFDF5",
                          border: "1.5px solid #16A34A",
                          borderRadius: 14,
                          padding: 11,
                          boxShadow: "0 8px 18px rgba(22, 163, 74, 0.14)",
                        }}
                      >
                        <div style={{ fontSize: 11.5, fontWeight: 800, color: "#15803D" }}>
                          ✅ Resolution Notification Received
                        </div>
                        <div style={{ fontSize: 11.5, color: "#065F46", marginTop: 2 }}>
                          Public Health Eng. marked pipe leakage repaired at Vishnupuri, Gate 4.
                        </div>
                      </div>
                    )}

                    {/* Timeline card */}
                    <div
                      style={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E2E8F0",
                        borderRadius: 16,
                        padding: 14,
                      }}
                    >
                      <div style={{ fontSize: 10.5, fontWeight: 800, color: "#64748B", marginBottom: 10 }}>
                        LIVE TICKET TIMELINE
                      </div>
                      {[
                        { label: "Submitted & AI Intake", sub: "Draft DRF-0042 confirmed by Citizen", color: "#16A34A" },
                        { label: "Assigned to Public Health Eng.", sub: "CAT-020 · Auto-routed (0.94)", color: "#16A34A" },
                        { label: "Work Order WO-20261109-042", sub: "Webhook signed · Dept notified", color: "#16A34A" },
                        {
                          label: frame >= 296 ? "Resolution Reported" : "Repair Scheduled",
                          sub: frame >= 296 ? "Awaiting Citizen Confirm or Dispute" : "Field crew dispatched",
                          color: frame >= 296 ? "#2563EB" : "#D97706",
                        },
                      ].map((item, idx) => (
                        <div key={item.label} style={{ display: "flex", gap: 10, marginBottom: idx === 3 ? 0 : 11 }}>
                          <div style={{ display: "flex", flexDirection: "column", alignItems: "center" }}>
                            <div
                              style={{
                                width: 10,
                                height: 10,
                                borderRadius: "50%",
                                backgroundColor: item.color,
                                marginTop: 4,
                              }}
                            />
                            {idx < 3 && (
                              <div style={{ width: 2, flex: 1, backgroundColor: "#E2E8F0", marginTop: 3 }} />
                            )}
                          </div>
                          <div>
                            <div style={{ fontSize: 12.5, fontWeight: 700, color: "#0F172A" }}>{item.label}</div>
                            <div style={{ fontSize: 11, color: "#64748B" }}>{item.sub}</div>
                          </div>
                        </div>
                      ))}
                    </div>

                    {/* Step 10: Confirm or Dispute Buttons */}
                    {frame >= 332 && (
                      <div style={{ display: "flex", gap: 10, marginTop: 2 }}>
                        <div
                          style={{
                            flex: 1,
                            backgroundColor: "#16A34A",
                            color: "#FFFFFF",
                            borderRadius: 12,
                            padding: "11px 10px",
                            fontSize: 12.5,
                            fontWeight: 800,
                            textAlign: "center",
                            boxShadow: "0 6px 14px rgba(22, 163, 74, 0.25)",
                          }}
                        >
                          Confirm ✓
                        </div>
                        <div
                          style={{
                            flex: 1,
                            backgroundColor: "#FEF2F2",
                            border: "1.5px solid #DC2626",
                            color: "#DC2626",
                            borderRadius: 12,
                            padding: "11px 10px",
                            fontSize: 12.5,
                            fontWeight: 800,
                            textAlign: "center",
                          }}
                        >
                          Dispute ↺
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Persistent Bottom Nav */}
              <div
                style={{
                  height: 70,
                  backgroundColor: "#FFFFFF",
                  borderTop: "1px solid #E2E8F0",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-around",
                  paddingBottom: 8,
                }}
              >
                {["Home", "Track", "Mic", "Alerts", "Profile"].map((tab) =>
                  tab === "Mic" ? (
                    <div
                      key={tab}
                      style={{
                        width: 44,
                        height: 44,
                        borderRadius: "50%",
                        backgroundColor: "#7C3AED",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        marginTop: -18,
                        boxShadow: "0 8px 18px rgba(124, 58, 237, 0.35)",
                      }}
                    >
                      <Icon name="mic" size={20} color="#FFFFFF" />
                    </div>
                  ) : (
                    <span
                      key={tab}
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color:
                          (tab === "Home" && screenView === "home") ||
                          (tab === "Track" && screenView === "timeline")
                            ? "#7C3AED"
                            : "#94A3B8",
                      }}
                    >
                      {tab}
                    </span>
                  ),
                )}
              </div>

              {/* Animated Cursor inside the exact 393x852 Phone Screen */}
              <AnimatedCursor
                keyframes={cursorKeyframes}
                rippleColor="rgba(124, 58, 237, 0.35)"
              />
            </div>
          </PhoneFrame>
        </div>
      </div>

      {/* Right Column: 10-Step Citizen Journey Tracker */}
      <div
        style={{
          flex: 1,
          height: 740,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
        }}
      >
        <FadeIn delay={6} direction="left" distance={20}>
          <div
            style={{
              backgroundColor: "#FFFFFF",
              border: "1px solid #E2E8F0",
              borderRadius: 18,
              padding: "18px 22px",
              boxShadow: "0 10px 28px rgba(15, 23, 42, 0.05)",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: 14,
              }}
            >
              <div>
                <div
                  style={{
                    fontSize: 12,
                    fontWeight: 800,
                    color: "#7C3AED",
                    letterSpacing: "0.08em",
                    textTransform: "uppercase",
                    fontFamily: FONTS.heading,
                  }}
                >
                  Part 6A · Citizen Mobile Experience
                </div>
                <h2
                  style={{
                    margin: "2px 0 0 0",
                    fontSize: 25,
                    fontWeight: 700,
                    color: "#0F172A",
                    fontFamily: FONTS.heading,
                  }}
                >
                  End-to-End 10-Step Citizen Journey
                </h2>
              </div>
              <span
                style={{
                  fontSize: 12,
                  fontWeight: 700,
                  color: "#475569",
                  backgroundColor: "#F8FAFC",
                  border: "1px solid #E2E8F0",
                  padding: "6px 12px",
                  borderRadius: 999,
                  fontFamily: civicTypography.monoFont,
                }}
              >
                Voice2Fix Mobile App · Citizen Flow
              </span>
            </div>

            {/* 2-Column 10-Step Grid */}
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 1fr",
                gap: 12,
              }}
            >
              {CITIZEN_STEPS.map((step, idx) => {
                const isActive = idx === currentStep;
                const isDone = idx < currentStep;
                const enter = spring({
                  frame,
                  fps,
                  delay: Math.min(idx * 3, 24),
                  config: { mass: 0.7, damping: 15, stiffness: 120 },
                });

                return (
                  <div
                    key={step.num}
                    style={{
                      borderRadius: 14,
                      padding: "12px 14px",
                      backgroundColor: isActive
                        ? "#F5F3FF"
                        : isDone
                        ? "#F0FDF4"
                        : "#F8FAFC",
                      border: `2px solid ${
                        isActive ? "#7C3AED" : isDone ? "#BBF7D0" : "#E2E8F0"
                      }`,
                      boxShadow: isActive
                        ? "0 10px 22px -6px rgba(124, 58, 237, 0.25)"
                        : "none",
                      display: "flex",
                      alignItems: "center",
                      gap: 12,
                      opacity: enter * (idx > currentStep ? 0.65 : 1),
                      transform: `scale(${isActive ? 1.02 : 1})`,
                    }}
                  >
                    <div
                      style={{
                        width: 32,
                        height: 32,
                        borderRadius: 10,
                        backgroundColor: isActive
                          ? "#7C3AED"
                          : isDone
                          ? "#16A34A"
                          : "#E2E8F0",
                        color: isActive || isDone ? "#FFFFFF" : "#475569",
                        fontWeight: 800,
                        fontSize: 13,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        flexShrink: 0,
                        fontFamily: FONTS.heading,
                      }}
                    >
                      {isDone ? "✓" : step.num}
                    </div>
                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          fontSize: 14,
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
                          fontSize: 12,
                          color: isActive ? "#5B21B6" : "#475569",
                          fontWeight: 500,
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
        </FadeIn>

        {/* Bottom Citizen Sovereignty Callout */}
        <div
          style={{
            backgroundColor: "#FFFFFF",
            border: "1px solid #E2E8F0",
            borderRadius: 16,
            padding: "16px 22px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            boxShadow: "0 8px 20px rgba(15, 23, 42, 0.04)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                width: 42,
                height: 42,
                borderRadius: 12,
                backgroundColor: "#EDE9FE",
                color: "#7C3AED",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <Icon name="shield" size={22} />
            </div>
            <div>
              <div style={{ fontSize: 15, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
                Citizen Control at Submission &amp; Resolution
              </div>
              <div style={{ fontSize: 13, color: "#475569" }}>
                Citizens explicitly confirm drafts before ticket creation and can dispute any resolution to reopen their case.
              </div>
            </div>
          </div>
          <span
            style={{
              fontSize: 12,
              fontWeight: 700,
              color: "#7C3AED",
              backgroundColor: "#F5F3FF",
              border: "1px solid #DDD6FE",
              padding: "6px 12px",
              borderRadius: 999,
              fontFamily: civicTypography.monoFont,
              flexShrink: 0,
            }}
          >
            Draft ≠ Ticket
          </span>
        </div>
      </div>
    </div>
  );
};
