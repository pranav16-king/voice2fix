import captionsJson from "../../audio-data/captions.json";

export interface CaptionWord {
  text: string;
  startMs: number;
  endMs: number;
}

export interface SyncedCaption {
  segmentId: string;
  scene: string;
  index: number;
  text: string;
  startMs: number;
  endMs: number;
  sceneStartFrame: number;
  sceneEndFrame: number;
  startFrame: number;
  endFrame: number;
  words?: CaptionWord[];
}

export const FLAT_CAPTIONS: SyncedCaption[] = captionsJson.flatCaptions as SyncedCaption[];

export const SCENE_CAPTIONS: Record<string, string> = {
  S01: "Every complaint deserves an accountable resolution.",
  S02: "Connecting citizens, evidence, policies, and departments.",
  S03: "SWAG — Agentic AI for Intelligent Grievance Redressal.",
  S04: "Six specialized AI agents cooperate through a secure backend.",
  S05: "Layered architecture separating reasoning from deterministic control.",
  S06: "Unified workflows for citizens and officers.",
  S07: "Trust built into every policy gate and audit log.",
  S08: "Measurable transparency across municipal workflows.",
  S09: "From complaint submission to accountable resolution.",
};
