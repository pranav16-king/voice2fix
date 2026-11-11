import React from "react";
import { Composition } from "remotion";
import { MainVideo, TOTAL_DURATION } from "./MainVideo";
import { appConfig } from "./app-config";
import "./styles.css";
import "./fonts";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="MainVideo"
      component={MainVideo}
      durationInFrames={TOTAL_DURATION}
      fps={appConfig.video.fps}
      width={appConfig.video.width}
      height={appConfig.video.height}
    />
  );
};
