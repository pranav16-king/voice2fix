import { SCENE_TIMINGS } from "./timings";
import { SCENE_CAPTIONS } from "./captions";

export interface StoryboardScene {
  id: string;
  name: string;
  durationInFrames: number;
  caption: string;
  accentToken: "primary" | "teal" | "violet" | "amber" | "green" | "red";
  primitives: string[];
}

export const STORYBOARD: StoryboardScene[] = [
  {
    id: "S01",
    name: SCENE_TIMINGS[0].name,
    durationInFrames: SCENE_TIMINGS[0].durationInFrames,
    caption: SCENE_CAPTIONS.S01,
    accentToken: "red",
    primitives: ["AmbientBackground", "FloatingCard", "StatCard", "Caption"],
  },
  {
    id: "S02",
    name: SCENE_TIMINGS[1].name,
    durationInFrames: SCENE_TIMINGS[1].durationInFrames,
    caption: SCENE_CAPTIONS.S02,
    accentToken: "violet",
    primitives: ["AmbientBackground", "FloatingCard", "FadeIn", "Icon", "Caption"],
  },
  {
    id: "S03",
    name: SCENE_TIMINGS[2].name,
    durationInFrames: SCENE_TIMINGS[2].durationInFrames,
    caption: SCENE_CAPTIONS.S03,
    accentToken: "primary",
    primitives: ["AmbientBackground", "PhoneFrame", "TypeWriter", "FadeIn", "Caption"],
  },
  {
    id: "S04",
    name: SCENE_TIMINGS[3].name,
    durationInFrames: SCENE_TIMINGS[3].durationInFrames,
    caption: SCENE_CAPTIONS.S04,
    accentToken: "amber",
    primitives: ["AmbientBackground", "BrowserFrame", "AnimatedCursor", "ProgressBar", "Caption"],
  },
  {
    id: "S05",
    name: SCENE_TIMINGS[4].name,
    durationInFrames: SCENE_TIMINGS[4].durationInFrames,
    caption: SCENE_CAPTIONS.S05,
    accentToken: "teal",
    primitives: ["AmbientBackground", "BrowserFrame", "FloatingCard", "ProgressBar", "Caption"],
  },
  {
    id: "S06",
    name: SCENE_TIMINGS[5].name,
    durationInFrames: SCENE_TIMINGS[5].durationInFrames,
    caption: SCENE_CAPTIONS.S06,
    accentToken: "violet",
    primitives: ["AmbientBackground", "BrowserFrame", "AnimatedCursor", "FadeIn", "Caption"],
  },
  {
    id: "S07",
    name: SCENE_TIMINGS[6].name,
    durationInFrames: SCENE_TIMINGS[6].durationInFrames,
    caption: SCENE_CAPTIONS.S07,
    accentToken: "amber",
    primitives: ["AmbientBackground", "BrowserFrame", "HeatMap", "ProgressBar", "Caption"],
  },
  {
    id: "S08",
    name: SCENE_TIMINGS[7].name,
    durationInFrames: SCENE_TIMINGS[7].durationInFrames,
    caption: SCENE_CAPTIONS.S08,
    accentToken: "green",
    primitives: ["AmbientBackground", "PhoneFrame", "BrowserFrame", "FadeIn", "Caption"],
  },
  {
    id: "S09",
    name: SCENE_TIMINGS[8].name,
    durationInFrames: SCENE_TIMINGS[8].durationInFrames,
    caption: SCENE_CAPTIONS.S09,
    accentToken: "primary",
    primitives: ["AmbientBackground", "AppIcon", "StatCard", "FloatingCard", "Caption"],
  },
];
