import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { AmbientBackground } from "../components/appshot";
import { AGENTS_META } from "../components/swag";
import { appConfig } from "../app-config";
import { FONTS } from "../fonts";
import { PipelineStrip, type StageKey } from "./scene04/PipelineStrip";
import { Panel04A_Intake } from "./scene04/Panel04A_Intake";
import { Panel04B_CaseMemory } from "./scene04/Panel04B_CaseMemory";
import { Panel04C_Duplicate } from "./scene04/Panel04C_Duplicate";
import { Panel04D_Policy } from "./scene04/Panel04D_Policy";
import { Panel04E_Action } from "./scene04/Panel04E_Action";
import { Panel04F_Predictive } from "./scene04/Panel04F_Predictive";

/**
 * Scene 04 — Six Specialized AI Agents (0 .. 3693 frames = 123.10s @ 30fps)
 *
 * Sub-segments synced to `docs/cue-sheet.md` & `audio-data/timeline.json`:
 * - 04A (   0 ..  609f, dur=609f): Agent 1 — Conversational Intake
 * - 04B ( 609 .. 1235f, dur=626f): Agent 3 — Case Memory (RAG)
 * - 04C (1235 .. 1911f, dur=676f): Agent 4 — Duplicate Detection & Grouping
 * - 04D (1911 .. 2586f, dur=675f): Agent 2 — Safety & Policy Gatekeeper
 * - 04E (2586 .. 3152f, dur=566f): Agent 6 — Tool-Use & Action Execution
 * - 04F (3152 .. 3693f, dur=541f): Agent 5 — Predictive SLA Intelligence (Parallel Track)
 */

const STAGES: {
  key: StageKey;
  start: number;
  duration: number;
  stageNum: string;
  title: string;
  color: string;
}[] = [
  {
    key: "04a",
    start: 0,
    duration: 609,
    stageNum: "Stage 1 of 6",
    title: AGENTS_META.agent1.name,
    color: AGENTS_META.agent1.color,
  },
  {
    key: "04b",
    start: 609,
    duration: 626,
    stageNum: "Stage 2 of 6",
    title: AGENTS_META.agent3.name,
    color: AGENTS_META.agent3.color,
  },
  {
    key: "04c",
    start: 1235,
    duration: 676,
    stageNum: "Stage 3 of 6",
    title: AGENTS_META.agent4.name,
    color: AGENTS_META.agent4.color,
  },
  {
    key: "04d",
    start: 1911,
    duration: 675,
    stageNum: "Stage 4 of 6",
    title: AGENTS_META.agent2.name,
    color: AGENTS_META.agent2.color,
  },
  {
    key: "04e",
    start: 2586,
    duration: 566,
    stageNum: "Stage 5 of 6",
    title: AGENTS_META.agent6.name,
    color: AGENTS_META.agent6.color,
  },
  {
    key: "04f",
    start: 3152,
    duration: 541,
    stageNum: "Stage 6 of 6 (Parallel Track)",
    title: AGENTS_META.agent5.name,
    color: AGENTS_META.agent5.color,
  },
];

export const Scene04: React.FC = () => {
  const frame = useCurrentFrame();

  const currentStage =
    STAGES.find((s) => frame >= s.start && frame < s.start + s.duration) ?? STAGES[5];

  return (
    <AbsoluteFill style={{ backgroundColor: "#F8FAFC" }}>
      <AmbientBackground brand={appConfig.brand} variant="light" />

      {/* Synchronized UI Sound Effects */}
      {/* 04A: Citizen confirms draft -> Ticket Created */}
      <Sequence from={522} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.28} />
      </Sequence>
      <Sequence from={536} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      {/* 04B: RAG Case Memory */}
      <Sequence from={609} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={1031} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.26} />
      </Sequence>
      <Sequence from={1137} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.26} />
      </Sequence>

      {/* 04C: Duplicate Detection */}
      <Sequence from={1235} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={1445} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.26} />
      </Sequence>
      <Sequence from={1784} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.26} />
      </Sequence>

      {/* 04D: Policy Gatekeeper */}
      <Sequence from={1911} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={2174} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={2260} durationInFrames={18} layout="none">
        <Audio src={staticFile("assets/audio/sfx-click.wav")} volume={0.25} />
      </Sequence>
      <Sequence from={2507} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.27} />
      </Sequence>

      {/* 04E: Action & Tool Gateway */}
      <Sequence from={2586} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={2935} durationInFrames={45} layout="none">
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={3074} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.27} />
      </Sequence>

      {/* 04F: Predictive SLA */}
      <Sequence from={3152} durationInFrames={36} layout="none">
        <Audio src={staticFile("assets/audio/sfx-whoosh.wav")} volume={0.24} />
      </Sequence>
      <Sequence from={3484} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-alert.wav")} volume={0.26} />
      </Sequence>
      <Sequence from={3582} durationInFrames={52} layout="none">
        <Audio src={staticFile("assets/audio/sfx-chime.wav")} volume={0.28} />
      </Sequence>

      {/* Main Content Layout (strictly above bottom: 124px subtitle clearance) */}
      <div
        style={{
          position: "relative",
          width: "100%",
          height: "100%",
          padding: "24px 56px 124px 56px",
          display: "flex",
          flexDirection: "column",
          boxSizing: "border-box",
          gap: 11,
        }}
      >
        {/* Compact Top Scene 04 Context Bar */}
        <div
          style={{
            height: 44,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span
              style={{
                padding: "5px 12px",
                borderRadius: 999,
                backgroundColor: `${currentStage.color}16`,
                border: `1.5px solid ${currentStage.color}40`,
                color: currentStage.color,
                fontSize: 12.5,
                fontWeight: 800,
                letterSpacing: "0.07em",
                textTransform: "uppercase",
                fontFamily: FONTS.heading,
              }}
            >
              MULTI-AGENT ORCHESTRATION
            </span>

            <h1
              style={{
                margin: 0,
                fontSize: 30,
                fontWeight: 700,
                color: "#0F172A",
                fontFamily: FONTS.heading,
                letterSpacing: "-0.02em",
              }}
            >
              {currentStage.title}
            </h1>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span
              style={{
                padding: "6px 12px",
                borderRadius: 10,
                backgroundColor: "#FFFFFF",
                border: "1px solid #CBD5E1",
                fontSize: 13,
                fontWeight: 700,
                color: currentStage.color,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            >
              {currentStage.stageNum}
            </span>

            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                padding: "6px 13px",
                borderRadius: 12,
                backgroundColor: "#FFFFFF",
                border: "1px solid #E2E8F0",
                boxShadow: "0 2px 8px rgba(15,23,42,0.04)",
              }}
            >
              <Img
                src={staticFile("assets/svg/voice2fix-logo-emblem.svg")}
                style={{ width: 22, height: 22 }}
              />
              <span
                style={{
                  fontSize: 14,
                  fontWeight: 700,
                  color: "#0F172A",
                  fontFamily: FONTS.heading,
                  whiteSpace: "nowrap",
                }}
              >
                Voice2Fix
              </span>
            </div>
          </div>
        </div>

        {/* PERSISTENT TOP ORCHESTRATION PIPELINE STRIP */}
        <PipelineStrip activeStage={currentStage.key} />

        {/* ACTIVE DEEP-DIVE SUB-PANEL WORKSPACE */}
        <div style={{ flex: 1, minHeight: 0, position: "relative" }}>
          <Sequence from={0} durationInFrames={609}>
            <Panel04A_Intake />
          </Sequence>

          <Sequence from={609} durationInFrames={626}>
            <Panel04B_CaseMemory />
          </Sequence>

          <Sequence from={1235} durationInFrames={676}>
            <Panel04C_Duplicate />
          </Sequence>

          <Sequence from={1911} durationInFrames={675}>
            <Panel04D_Policy />
          </Sequence>

          <Sequence from={2586} durationInFrames={566}>
            <Panel04E_Action />
          </Sequence>

          <Sequence from={3152} durationInFrames={541}>
            <Panel04F_Predictive />
          </Sequence>
        </div>
      </div>
    </AbsoluteFill>
  );
};
