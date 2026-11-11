import React from "react";
import {
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { AnimatedCursor, Icon, TypeWriter } from "../../components/appshot";
import { AGENTS_META } from "../../components/swag";
import { FONTS } from "../../fonts";

/**
 * Panel 04A — Agent 1: Conversational Intake (0 .. 609f)
 */
export const Panel04A_Intake: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const fadeIn = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const fadeOut = interpolate(frame, [597, 609], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const meta = AGENTS_META.agent1;
  const showLangs = frame >= 160;
  const showDraft = frame >= 252;
  const missingPatched = frame >= 342;
  const showNeverAutoBanner = frame >= 412;
  const isConfirmed = frame >= 528;

  const draftEnter = spring({
    frame,
    fps,
    delay: 252,
    config: { mass: 0.7, damping: 14, stiffness: 120 },
  });

  const gateEnter = spring({
    frame,
    fps,
    delay: 412,
    config: { mass: 0.7, damping: 14, stiffness: 125 },
  });

  const ticketEnter = spring({
    frame,
    fps,
    delay: 528,
    config: { mass: 0.65, damping: 13, stiffness: 130 },
  });

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "grid",
        gridTemplateColumns: "1fr 1.15fr 0.95fr",
        gap: 22,
        opacity: Math.min(fadeIn, fadeOut),
      }}
    >
      {/* COLUMN 1: Multimodal Voice + Multilingual Input */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: "1.5px solid #DDD6FE",
          borderRadius: 20,
          padding: 22,
          display: "flex",
          flexDirection: "column",
          gap: 14,
          boxShadow: "0 10px 28px rgba(124, 58, 237, 0.08)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <Img src={staticFile(meta.badgeSvg)} style={{ width: 42, height: 42 }} />
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: meta.color, fontFamily: FONTS.heading }}>
              STEP 1 · MULTIMODAL INPUT
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              Voice & Natural Text
            </div>
          </div>
        </div>

        {/* Live Animated Audio Waveform Card */}
        <div
          style={{
            padding: 16,
            borderRadius: 16,
            background: "linear-gradient(135deg, #F5F3FF 0%, #EFF6FF 100%)",
            border: "1.5px solid #DDD6FE",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <div
                style={{
                  width: 30,
                  height: 30,
                  borderRadius: 999,
                  background: "#7C3AED",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <Icon name="mic" size={16} color="#FFFFFF" />
              </div>
              <span style={{ fontSize: 13.5, fontWeight: 700, color: "#4C1D95" }}>
                Citizen Voice Memo (0:24)
              </span>
            </div>
            <span
              style={{
                fontSize: 11.5,
                fontWeight: 700,
                color: "#6D28D9",
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              Whisper STT
            </span>
          </div>

          {/* 26 Animated Waveform Bars */}
          <div style={{ display: "flex", alignItems: "center", gap: 4, height: 42, padding: "0 4px" }}>
            {Array.from({ length: 26 }).map((_, i) => {
              const activeWave = frame < 190;
              const h = activeWave
                ? 10 + Math.abs(Math.sin(frame * 0.25 + i * 0.55)) * 28
                : 12 + Math.abs(Math.sin(i * 0.7)) * 16;
              return (
                <div
                  key={i}
                  style={{
                    flex: 1,
                    height: h,
                    borderRadius: 999,
                    background: i < 18 ? "#7C3AED" : "#A78BFA",
                  }}
                />
              );
            })}
          </div>
        </div>

        {/* Spoken Marathi Transcript */}
        <div
          style={{
            padding: 16,
            borderRadius: 14,
            background: "#F8FAFC",
            border: "1px solid #E2E8F0",
          }}
        >
          <div style={{ fontSize: 12, fontWeight: 700, color: "#64748B", marginBottom: 6 }}>
            DETECTED TRANSCRIPT (MARATHI)
          </div>
          <div style={{ fontSize: 16, fontWeight: 600, color: "#0F172A", lineHeight: 1.5 }}>
            <TypeWriter
              text="“आमच्या मुख्य रस्त्यावर मोठे खड्डे पडले आहेत, पावसाळ्यात खूप पाणी साचते.”"
              startFrame={26}
              charsPerFrame={1.6}
              cursorColor="#7C3AED"
            />
          </div>
        </div>

        {/* Supported Multilingual Chips (160f+) */}
        <div
          style={{
            padding: 16,
            borderRadius: 16,
            background: showLangs ? "#FFFFFF" : "#F8FAFC",
            border: showLangs ? "1.5px solid #C4B5FD" : "1px solid #E2E8F0",
            opacity: showLangs ? 1 : 0.45,
            display: "flex",
            flexDirection: "column",
            gap: 10,
            marginTop: "auto",
          }}
        >
          <div style={{ fontSize: 12.5, fontWeight: 700, color: "#6D28D9", textTransform: "uppercase" }}>
            Multilingual & Mixed-Language Support
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            {[
              { label: "मराठी · Marathi", at: 164, color: "#7C3AED", bg: "#F5F3FF" },
              { label: "हिंदी · Hindi", at: 184, color: "#0D9488", bg: "#F0FDFA" },
              { label: "English", at: 204, color: "#2563EB", bg: "#EFF6FF" },
              { label: "Hinglish / Mixed", at: 224, color: "#D97706", bg: "#FFFBEB" },
            ].map((lang) => {
              const lit = frame >= lang.at;
              return (
                <div
                  key={lang.label}
                  style={{
                    padding: "8px 12px",
                    borderRadius: 10,
                    background: lit ? lang.bg : "#F8FAFC",
                    border: `1.5px solid ${lit ? lang.color : "#E2E8F0"}`,
                    color: lit ? lang.color : "#64748B",
                    fontSize: 13.5,
                    fontWeight: 700,
                    textAlign: "center",
                  }}
                >
                  {lang.label}
                </div>
              );
            })}
          </div>
          <div style={{ fontSize: 12.5, color: "#475569", fontStyle: "italic" }}>
            e.g. “Station road par bahut bade potholes hain, water logging ho raha”
          </div>
        </div>
      </div>

      {/* COLUMN 2: Category Master Proposal + Editable Draft Card (252f+) */}
      <div
        style={{
          backgroundColor: "#FFFFFF",
          border: showDraft ? "2px solid #7C3AED" : "1.5px solid #E2E8F0",
          borderRadius: 20,
          padding: 22,
          display: "flex",
          flexDirection: "column",
          gap: 12,
          boxShadow: showDraft
            ? "0 16px 36px -10px rgba(124, 58, 237, 0.16)"
            : "0 8px 24px rgba(15, 23, 42, 0.04)",
          opacity: showDraft ? 0.35 + draftEnter * 0.65 : 0.35,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontSize: 12, fontWeight: 800, color: "#7C3AED", fontFamily: FONTS.heading }}>
              STEP 2 · STRUCTURED DRAFT EXTRACTION
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
              Editable Draft Card
            </div>
          </div>
          <span
            style={{
              padding: "5px 11px",
              borderRadius: 9,
              background: "#F5F3FF",
              border: "1px solid #DDD6FE",
              color: "#6D28D9",
              fontSize: 13,
              fontWeight: 700,
              fontFamily: "'JetBrains Mono', monospace",
            }}
          >
            DRF-20261109-0042
          </span>
        </div>

        {/* Category Master Auto-Proposal */}
        <div
          style={{
            padding: "12px 14px",
            borderRadius: 12,
            background: "#EFF6FF",
            border: "1.5px solid #BFDBFE",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <div>
            <div style={{ fontSize: 11.5, fontWeight: 700, color: "#1D4ED8" }}>
              PROPOSED VIA CATEGORY MASTER (CAT-014)
            </div>
            <div style={{ fontSize: 16, fontWeight: 700, color: "#0F172A", marginTop: 2 }}>
              Roads & Infrastructure → Potholes
            </div>
          </div>
          <span
            style={{
              padding: "4px 10px",
              borderRadius: 8,
              background: "#FFFFFF",
              border: "1px solid #93C5FD",
              color: "#1E40AF",
              fontSize: 12,
              fontWeight: 700,
            }}
          >
            Dept: Public Works
          </span>
        </div>

        {/* Location + Description */}
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <div style={{ padding: 12, borderRadius: 12, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <div style={{ fontSize: 11.5, fontWeight: 700, color: "#64748B" }}>LOCATION</div>
            <div style={{ fontSize: 14, fontWeight: 700, color: "#0F172A", marginTop: 3 }}>
              Station Road, Ward 4
            </div>
          </div>
          <div
            style={{
              padding: 12,
              borderRadius: 12,
              background: missingPatched ? "#F0FDF4" : "#FFFBEB",
              border: `1.5px ${missingPatched ? "solid #86EFAC" : "dashed #F59E0B"}`,
            }}
          >
            <div
              style={{
                fontSize: 11.5,
                fontWeight: 700,
                color: missingPatched ? "#15803D" : "#B45309",
              }}
            >
              {missingPatched ? "✓ MISSING DETAIL ADDED" : "⚠ MISSING INFO DETECTED"}
            </div>
            <div style={{ fontSize: 13.5, fontWeight: 700, color: "#0F172A", marginTop: 3 }}>
              {missingPatched ? "Landmark: Near Gate 4" : "Ask citizen: Nearest landmark?"}
            </div>
          </div>
        </div>

        <div style={{ padding: 13, borderRadius: 12, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
          <div style={{ fontSize: 11.5, fontWeight: 700, color: "#64748B", marginBottom: 4 }}>
            POLISHED ENGLISH DESCRIPTION (AI-EXTRACTED, EDITABLE)
          </div>
          <div style={{ fontSize: 14, color: "#0F172A", lineHeight: 1.45, fontWeight: 500 }}>
            “Large potholes on the main road near Gate 4 causing severe traffic congestion and water logging during rains.”
          </div>
        </div>

        {/* Optional Photo Evidence Attachment */}
        <div
          style={{
            marginTop: "auto",
            padding: 12,
            borderRadius: 14,
            background: "#FFFFFF",
            border: "1px solid #E2E8F0",
            display: "flex",
            alignItems: "center",
            gap: 12,
          }}
        >
          <div
            style={{
              width: 58,
              height: 58,
              borderRadius: 12,
              background: "#F8FAFC",
              border: "1px solid #CBD5E1",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              flexShrink: 0,
            }}
          >
            <Img src={staticFile("assets/svg/issue-pothole-road.svg")} style={{ width: 48, height: 48 }} />
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 13.5, fontWeight: 700, color: "#0F172A" }}>
                Optional Photo Evidence Attached
              </span>
              <span style={{ fontSize: 11, fontWeight: 700, padding: "2px 7px", borderRadius: 6, background: "#ECFDF5", color: "#065F46" }}>
                EXIF Stripped
              </span>
            </div>
            <div style={{ fontSize: 12.5, color: "#64748B", marginTop: 3 }}>
              pothole_gate4.jpg · AI Vision Note (Unverified): Surface crater
            </div>
          </div>
        </div>
      </div>

      {/* COLUMN 3: Citizen Confirmation Gate -> Ticket Creation (412f+) */}
      <div
        style={{
          position: "relative",
          backgroundColor: "#FFFFFF",
          border: isConfirmed ? "2px solid #16A34A" : showNeverAutoBanner ? "2px solid #7C3AED" : "1.5px solid #E2E8F0",
          borderRadius: 20,
          padding: 22,
          display: "flex",
          flexDirection: "column",
          gap: 14,
          boxShadow: showNeverAutoBanner
            ? "0 16px 36px -10px rgba(124, 58, 237, 0.16)"
            : "0 8px 24px rgba(15, 23, 42, 0.04)",
          opacity: showNeverAutoBanner ? 0.35 + gateEnter * 0.65 : 0.35,
        }}
      >
        <div>
          <div style={{ fontSize: 12, fontWeight: 800, color: "#7C3AED", fontFamily: FONTS.heading }}>
            STEP 3 · EXPLICIT HUMAN CONTROL
          </div>
          <div style={{ fontSize: 20, fontWeight: 700, color: "#0F172A", fontFamily: FONTS.heading }}>
            Citizen Confirmation Gate
          </div>
        </div>

        {/* Non-negotiable Draft != Ticket Safeguard Banner */}
        <div
          style={{
            padding: "12px 14px",
            borderRadius: 12,
            background: "#FFFBEB",
            border: "1.5px solid #F59E0B",
            display: "flex",
            alignItems: "center",
            gap: 10,
          }}
        >
          <Icon name="shield" size={20} color="#D97706" />
          <div style={{ fontSize: 13.5, fontWeight: 700, color: "#92400E", lineHeight: 1.35 }}>
            Draft is NEVER submitted automatically. Citizen approval required.
          </div>
        </div>

        {/* Interactive Action Buttons */}
        <div
          style={{
            padding: 16,
            borderRadius: 16,
            background: "#F8FAFC",
            border: "1px solid #E2E8F0",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          <div style={{ fontSize: 12.5, fontWeight: 700, color: "#475569" }}>
            REVIEW DRAFT · CHOOSE ACTION:
          </div>

          <div
            style={{
              padding: "13px 16px",
              borderRadius: 12,
              background: isConfirmed ? "#16A34A" : "#7C3AED",
              color: "#FFFFFF",
              fontSize: 15,
              fontWeight: 700,
              textAlign: "center",
              boxShadow: "0 8px 18px rgba(124, 58, 237, 0.25)",
            }}
          >
            {isConfirmed ? "✓ Confirmed by Citizen" : "Confirm & Create Ticket"}
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <div
              style={{
                padding: "10px 12px",
                borderRadius: 10,
                background: "#FFFFFF",
                border: "1.5px solid #CBD5E1",
                color: "#334155",
                fontSize: 13.5,
                fontWeight: 700,
                textAlign: "center",
              }}
            >
              ✎ Edit Draft
            </div>
            <div
              style={{
                padding: "10px 12px",
                borderRadius: 10,
                background: "#FFFFFF",
                border: "1.5px solid #FECACA",
                color: "#DC2626",
                fontSize: 13.5,
                fontWeight: 700,
                textAlign: "center",
              }}
            >
              ✕ Cancel
            </div>
          </div>
        </div>

        {/* Ticket Created Result Card (528f+) */}
        <div
          style={{
            marginTop: "auto",
            padding: 16,
            borderRadius: 16,
            background: isConfirmed ? "#F0FDF4" : "#F8FAFC",
            border: isConfirmed ? "2px solid #16A34A" : "1.5px dashed #CBD5E1",
            opacity: isConfirmed ? ticketEnter : 0.45,
            transform: isConfirmed ? `scale(${0.95 + ticketEnter * 0.05})` : "none",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 12, fontWeight: 800, color: isConfirmed ? "#15803D" : "#64748B" }}>
              {isConfirmed ? "✓ OFFICIAL TICKET CREATED" : "WAITING FOR CONFIRMATION"}
            </span>
            <span style={{ fontSize: 11.5, fontWeight: 700, color: "#475569" }}>Next: Agent 3</span>
          </div>
          <div
            style={{
              marginTop: 6,
              fontSize: 22,
              fontWeight: 700,
              color: "#0F172A",
              fontFamily: "'JetBrains Mono', monospace",
            }}
          >
            GRV-20261109-0017
          </div>
          <div style={{ fontSize: 12.5, color: "#475569", marginTop: 4 }}>
            Immutable Ticket ID issued · Audit actor: CITIZEN
          </div>
        </div>

        {/* Cursor clicking Confirm */}
        <AnimatedCursor
          visible={frame >= 485 && frame <= 545}
          keyframes={[
            { frame: 488, x: 380, y: 315 },
            { frame: 522, x: 245, y: 245, click: true },
          ]}
          rippleColor="rgba(124, 58, 237, 0.38)"
        />
      </div>
    </div>
  );
};
