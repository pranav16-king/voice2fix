import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { AmbientBackground } from "../components/appshot";
import { SceneShell } from "../components/swag";
import { appConfig, civicTypography } from "../app-config";
import { CitizenPhoneDemo } from "./scene06/CitizenPhoneDemo";
import { CommandCenterDemo } from "./scene06/CommandCenterDemo";

export const Scene06: React.FC = () => {
  const frame = useCurrentFrame();
  const isOfficerPart = frame >= 368;

  return (
    <AbsoluteFill>
      <AmbientBackground brand={appConfig.brand} variant="light" />

      {/* Subtle transition whoosh when switching from Citizen Mobile App -> Officer Command Center */}
      <Sequence from={366} durationInFrames={34}>
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.28} />
      </Sequence>

      <SceneShell
        eyebrow={isOfficerPart ? "Unified Officer Workspace" : "Real Application Experience"}
        eyebrowColor={isOfficerPart ? "#2563EB" : "#7C3AED"}
        title={
          isOfficerPart
            ? "Officer Command Center: Evidence, Policy & Execution"
            : "Citizen Mobile App: Report, Verify & Track"
        }
        subtitle={
          isOfficerPart
            ? "Every action connects back to the individual grievance timeline and Langfuse trace"
            : "Multilingual voice intake with mandatory citizen draft confirmation and dispute control"
        }
        immediate
        rightBadge={
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              padding: "7px 14px",
              borderRadius: 999,
              backgroundColor: isOfficerPart ? "#EFF6FF" : "#F5F3FF",
              border: `1.5px solid ${isOfficerPart ? "#BFDBFE" : "#DDD6FE"}`,
              fontSize: 12.5,
              fontWeight: 700,
              color: isOfficerPart ? "#1D4ED8" : "#6D28D9",
              fontFamily: civicTypography.monoFont,
            }}
          >
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: "50%",
                backgroundColor: isOfficerPart ? "#2563EB" : "#7C3AED",
              }}
            />
            {isOfficerPart
              ? "Command Center UI Concept · Mapped to Backend Specs"
              : "Prototype UI · Interactive Citizen Flow"}
          </div>
        }
      >
        <Sequence from={0} durationInFrames={368} layout="none">
          <CitizenPhoneDemo />
        </Sequence>
        <Sequence from={368} durationInFrames={539} layout="none">
          <CommandCenterDemo />
        </Sequence>
      </SceneShell>
    </AbsoluteFill>
  );
};
