import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile } from "remotion";
import { SceneWrap } from "./components/appshot";
import { SyncedSubtitle } from "./components/swag";
import { appConfig } from "./app-config";
import { SCENE_TIMINGS, SUBSEGMENTS, TOTAL_VIDEO_FRAMES } from "./data/timings";
import {
  Scene01,
  Scene02,
  Scene03,
  Scene04,
  Scene05,
  Scene06,
  Scene07,
  Scene08,
  Scene09,
} from "./scenes";

const SCENE_COMPONENTS = [
  Scene01,
  Scene02,
  Scene03,
  Scene04,
  Scene05,
  Scene06,
  Scene07,
  Scene08,
  Scene09,
];

export const TOTAL_DURATION = TOTAL_VIDEO_FRAMES;

export const MainVideo: React.FC = () => {
  return (
    <AbsoluteFill
      style={{
        background: appConfig.brand.background,
        fontFamily: appConfig.typography?.bodyFont ?? "'Inter', 'Manrope', sans-serif",
      }}
    >
      {/* Subtle Corporate Documentary Background Music */}
      {appConfig.video.backgroundMusic && (
        <Audio
          src={staticFile(appConfig.video.backgroundMusic)}
          volume={appConfig.video.backgroundMusicVolume ?? 0.14}
        />
      )}

      {/* Synchronized Narration Audio Clips (All 15 Segments) */}
      {SUBSEGMENTS.map((seg) => (
        <Sequence
          key={`vo-${seg.id}`}
          from={seg.startFrame + seg.audioOffsetFrames}
          durationInFrames={seg.audioDurationFrames + 12}
        >
          <Audio src={staticFile(seg.audioFile)} volume={1.0} />
        </Sequence>
      ))}

      {/* Nine Visual Scenes */}
      {SCENE_COMPONENTS.map((Scene, i) => {
        const timing = SCENE_TIMINGS[i];
        const isFirst = i === 0;
        const isLast = i === SCENE_COMPONENTS.length - 1;

        return (
          <Sequence
            key={timing.id}
            from={timing.startFrame}
            durationInFrames={timing.durationInFrames}
          >
            <SceneWrap
              durationInFrames={timing.durationInFrames}
              fadeIn={!isFirst}
              fadeOut={!isLast}
            >
              <Scene />
            </SceneWrap>
          </Sequence>
        );
      })}

      {/* Synchronized Sentence-Level Subtitles */}
      <SyncedSubtitle />
    </AbsoluteFill>
  );
};
