import timelineJson from "../../audio-data/timeline.json";

export interface SceneTiming {
  id: string;
  name: string;
  title: string;
  startFrame: number;
  endFrame: number;
  durationInFrames: number;
  durationInSeconds: number;
  subSegments: string[];
}

export interface SubSegmentTiming {
  id: string;
  scene: string;
  title: string;
  audioFile: string;
  audioOffsetFrames: number;
  audioDurationMs: number;
  audioDurationSeconds: number;
  audioDurationFrames: number;
  postPadFrames: number;
  startFrame: number;
  endFrame: number;
  durationInFrames: number;
  durationInSeconds: number;
}

export const TIMELINE_META = timelineJson.meta;

export const SCENE_TIMINGS: SceneTiming[] = timelineJson.scenes.map((s) => ({
  id: s.id,
  name: s.title,
  title: s.title,
  startFrame: s.startFrame,
  endFrame: s.endFrame,
  durationInFrames: s.durationInFrames,
  durationInSeconds: s.durationInSeconds,
  subSegments: s.subSegments,
}));

export const SUBSEGMENTS: SubSegmentTiming[] = timelineJson.segments.map((seg) => ({
  id: seg.id,
  scene: seg.scene,
  title: seg.title,
  audioFile: seg.audioFile,
  audioOffsetFrames: seg.audioOffsetFrames,
  audioDurationMs: seg.audioDurationMs,
  audioDurationSeconds: seg.audioDurationSeconds,
  audioDurationFrames: seg.audioDurationFrames,
  postPadFrames: seg.postPadFrames,
  startFrame: seg.startFrame,
  endFrame: seg.endFrame,
  durationInFrames: seg.durationInFrames,
  durationInSeconds: seg.durationInSeconds,
}));

export const SUBSEGMENT_MAP: Record<string, SubSegmentTiming> = Object.fromEntries(
  SUBSEGMENTS.map((s) => [s.id, s]),
);

export const TOTAL_VIDEO_FRAMES = timelineJson.meta.totalFrames;
export const TOTAL_VIDEO_SECONDS = timelineJson.meta.totalDurationSeconds;
