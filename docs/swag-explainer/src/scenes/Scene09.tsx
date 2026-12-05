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
import { Icon } from "../components/appshot";
import { civicTypography } from "../app-config";
import { FONTS } from "../fonts";

export const Scene09: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Gentle radial map drift & convergence
  const mapScale = interpolate(frame, [0, 375], [1.0, 1.045], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Central card & logo spring
  const cardSpring = spring({
    frame,
    fps,
    delay: 8,
    config: { mass: 0.9, damping: 15, stiffness: 105 },
  });

  const logoSpring = spring({
    frame,
    fps,
    delay: 16,
    config: { mass: 0.85, damping: 13, stiffness: 120 },
  });

  const headlineSpring = spring({
    frame,
    fps,
    delay: 78,
    config: { mass: 0.85, damping: 14, stiffness: 110 },
  });

  const supportSpring = spring({
    frame,
    fps,
    delay: 164,
    config: { mass: 0.85, damping: 15, stiffness: 110 },
  });

  // Node entrance + gentle convergence offset toward center
  const convergeProgress = interpolate(frame, [12, 130], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const citizenX = interpolate(convergeProgress, [0, 1], [35, 86]);
  const officerX = interpolate(convergeProgress, [0, 1], [1565, 1514]);
  const deptY = interpolate(convergeProgress, [0, 1], [46, 72]);

  // Animated convergence energy pulses along the 3 lines
  const p1 = (frame % 48) / 48;
  const p2 = ((frame + 16) % 48) / 48;
  const p3 = ((frame + 32) % 48) / 48;

  const lineDraw = interpolate(frame, [20, 75], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const glowBreathing = 0.5 + 0.5 * Math.sin(frame * 0.08);

  return (
    <AbsoluteFill style={{ backgroundColor: "#F8FAFC", overflow: "hidden" }}>
      {/* Soft closing confirmation chime on "Voice2Fix. In your language, on your phone." */}
      <Sequence from={172} durationInFrames={50}>
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      {/* Bright, Hopeful Aerial City Map Backdrop */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `scale(${mapScale})`,
          transformOrigin: "center center",
        }}
      >
        <Img
          src={staticFile("assets/svg/city-map-backdrop.svg")}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            opacity: 0.72,
          }}
        />
      </div>

      {/* Clean Light Whitewash Gradient for luminous readability */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(circle at 50% 46%, rgba(255, 255, 255, 0.92) 0%, rgba(248, 250, 252, 0.80) 52%, rgba(241, 245, 249, 0.65) 100%)",
        }}
      />

      {/* Glowing Converging Connector Lines (SVG) */}
      <svg
        width={1920}
        height={1080}
        style={{
          position: "absolute",
          inset: 0,
          pointerEvents: "none",
          zIndex: 5,
        }}
      >
        <defs>
          <filter id="softGlow" x="-30%" y="-30%" width="160%" height="160%">
            <feGaussianBlur stdDeviation="4" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Citizen (left) -> Central Card */}
        {[
          {
            x1: citizenX + 310,
            y1: 492,
            x2: 530,
            y2: 492,
            color: "#7C3AED",
            pulse: p1,
          },
          // Officer (right) -> Central Card
          {
            x1: officerX,
            y1: 492,
            x2: 1390,
            y2: 492,
            color: "#2563EB",
            pulse: p2,
          },
          // Department Webhook (top) -> Central Card
          {
            x1: 960,
            y1: deptY + 96,
            x2: 960,
            y2: 272,
            color: "#16A34A",
            pulse: p3,
          },
        ].map((conn, idx) => {
          const cx = conn.x1 + (conn.x2 - conn.x1) * lineDraw;
          const cy = conn.y1 + (conn.y2 - conn.y1) * lineDraw;
          const px = conn.x1 + (conn.x2 - conn.x1) * conn.pulse;
          const py = conn.y1 + (conn.y2 - conn.y1) * conn.pulse;

          return (
            <g key={`conv-${idx}`} opacity={lineDraw}>
              <line
                x1={conn.x1}
                y1={conn.y1}
                x2={cx}
                y2={cy}
                stroke={conn.color}
                strokeWidth={5}
                strokeOpacity={0.22}
                strokeLinecap="round"
              />
              <line
                x1={conn.x1}
                y1={conn.y1}
                x2={cx}
                y2={cy}
                stroke={conn.color}
                strokeWidth={2.5}
                strokeDasharray="8 6"
                strokeLinecap="round"
              />
              {lineDraw > 0.8 && (
                <g filter="url(#softGlow)">
                  <circle cx={px} cy={py} r={6.5} fill={conn.color} stroke="#FFFFFF" strokeWidth={2} />
                </g>
              )}
            </g>
          );
        })}
      </svg>

      {/* Node 1: Citizen Mobile App (Left) */}
      <div
        style={{
          position: "absolute",
          left: citizenX,
          top: 444,
          width: 310,
          height: 96,
          borderRadius: 18,
          backgroundColor: "rgba(255, 255, 255, 0.96)",
          border: "2px solid #7C3AED",
          boxShadow: `0 16px 34px -8px rgba(124, 58, 237, ${0.22 + glowBreathing * 0.1})`,
          padding: "14px 18px",
          display: "flex",
          alignItems: "center",
          gap: 14,
          zIndex: 10,
          opacity: cardSpring,
        }}
      >
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: 14,
            backgroundColor: "#F5F3FF",
            color: "#7C3AED",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <Icon name="smartphone" size={24} />
        </div>
        <div>
          <div style={{ fontSize: 12, fontWeight: 800, color: "#7C3AED", textTransform: "uppercase", fontFamily: FONTS.heading }}>
            Citizen Node
          </div>
          <div style={{ fontSize: 16, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
            Citizen Mobile App
          </div>
          <div style={{ fontSize: 12, color: "#475569", fontWeight: 500 }}>
            Voice · Confirm · Dispute
          </div>
        </div>
      </div>

      {/* Node 2: Officer Command Center (Right) */}
      <div
        style={{
          position: "absolute",
          left: officerX,
          top: 444,
          width: 320,
          height: 96,
          borderRadius: 18,
          backgroundColor: "rgba(255, 255, 255, 0.96)",
          border: "2px solid #2563EB",
          boxShadow: `0 16px 34px -8px rgba(37, 99, 235, ${0.22 + glowBreathing * 0.1})`,
          padding: "14px 18px",
          display: "flex",
          alignItems: "center",
          gap: 14,
          zIndex: 10,
          opacity: cardSpring,
        }}
      >
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: 14,
            backgroundColor: "#EFF6FF",
            color: "#2563EB",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <Icon name="layers" size={24} />
        </div>
        <div>
          <div style={{ fontSize: 12, fontWeight: 800, color: "#2563EB", textTransform: "uppercase", fontFamily: FONTS.heading }}>
            Officer Node
          </div>
          <div style={{ fontSize: 16, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
            Officer Command Center
          </div>
          <div style={{ fontSize: 12, color: "#475569", fontWeight: 500 }}>
            Evidence · Policy · Oversight
          </div>
        </div>
      </div>

      {/* Node 3: Department Webhook Integration (Top Center) */}
      <div
        style={{
          position: "absolute",
          left: 765,
          top: deptY,
          width: 390,
          height: 96,
          borderRadius: 18,
          backgroundColor: "rgba(255, 255, 255, 0.96)",
          border: "2px solid #16A34A",
          boxShadow: `0 16px 34px -8px rgba(22, 163, 74, ${0.22 + glowBreathing * 0.1})`,
          padding: "14px 20px",
          display: "flex",
          alignItems: "center",
          gap: 14,
          zIndex: 10,
          opacity: cardSpring,
        }}
      >
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: 14,
            backgroundColor: "#DCFCE7",
            color: "#16A34A",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <Icon name="globe" size={24} />
        </div>
        <div>
          <div style={{ fontSize: 12, fontWeight: 800, color: "#16A34A", textTransform: "uppercase", fontFamily: FONTS.heading }}>
            External Integration Node
          </div>
          <div style={{ fontSize: 16, fontWeight: 800, color: "#0F172A", fontFamily: FONTS.heading }}>
            Department Webhooks
          </div>
          <div style={{ fontSize: 12, color: "#475569", fontWeight: 500 }}>
            HMAC-SHA256 Signed · Verified Execution
          </div>
        </div>
      </div>

      {/* Central Voice2Fix Closing Lockup Card (Positioned well above bottom subtitle strip) */}
      <div
        style={{
          position: "absolute",
          left: 530,
          top: 272,
          width: 860,
          height: 448,
          borderRadius: 28,
          backgroundColor: "rgba(255, 255, 255, 0.96)",
          border: "2px solid #E2E8F0",
          boxShadow: `0 32px 72px -14px rgba(15, 23, 42, 0.14), 0 0 0 ${
            4 + glowBreathing * 4
          }px rgba(124, 58, 237, 0.08)`,
          padding: "38px 48px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "space-between",
          textAlign: "center",
          zIndex: 12,
          opacity: cardSpring,
          transform: `scale(${0.92 + cardSpring * 0.08})`,
        }}
      >
        {/* Voice2Fix Logo Lockup */}
        <div
          style={{
            transform: `scale(${0.78 + logoSpring * 0.22})`,
            opacity: logoSpring,
          }}
        >
          <Img
            src={staticFile("assets/svg/voice2fix-logo.svg")}
            style={{ height: 84, width: "auto" }}
          />
        </div>

        {/* Main Headline */}
        <div
          style={{
            opacity: headlineSpring,
            transform: `translateY(${(1 - headlineSpring) * 16}px)`,
          }}
        >
          <h1
            style={{
              margin: 0,
              fontSize: 44,
              fontWeight: 700,
              lineHeight: 1.15,
              color: "#0F172A",
              fontFamily: FONTS.heading,
              letterSpacing: "-0.025em",
            }}
          >
            From Complaint Submission to{" "}
            <span
              style={{
                background: "linear-gradient(135deg, #7C3AED 0%, #2563EB 100%)",
                WebkitBackgroundClip: "text",
                WebkitTextFillColor: "transparent",
              }}
            >
              Accountable Resolution.
            </span>
          </h1>
        </div>

        {/* Supporting Text & Pillars */}
        <div
          style={{
            opacity: supportSpring,
            transform: `translateY(${(1 - supportSpring) * 12}px)`,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 16,
          }}
        >
          <p
            style={{
              margin: 0,
              fontSize: 23,
              fontWeight: 600,
              color: "#475569",
              fontFamily: FONTS.body,
            }}
          >
            <strong style={{ color: "#7C3AED" }}>Team Voice2Fix</strong> — In your language, on your phone.
          </p>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 10,
              padding: "8px 16px",
              borderRadius: 999,
              backgroundColor: "#F8FAFC",
              border: "1px solid #E2E8F0",
              fontSize: 12.5,
              fontWeight: 700,
              color: "#475569",
              fontFamily: civicTypography.monoFont,
              whiteSpace: "nowrap",
            }}
          >
            <span>Team: Voice2Fix</span>
            <span style={{ color: "#CBD5E1" }}>•</span>
            <span>6 Specialized Agents</span>
            <span style={{ color: "#CBD5E1" }}>•</span>
            <span>Hackathon: HackFusion 2026 · SGGS IE&amp;T</span>
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
