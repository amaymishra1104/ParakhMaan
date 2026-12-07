import timeline from "./timeline.json";

export interface SceneTiming {
  id: string;
  index: number;
  title: string;
  speech: string;
  speech_duration_s: number;
  voice_offset_s: number;
  start_frame: number;
  duration_frames: number;
  start_s: number;
  duration_s: number;
}

// Configurable scene accents & chrome visibility (all timings driven from timeline.json)
export const SCENE_META: Record<
  string,
  { accentMode: "navy" | "forest" | "amber" | "defect"; showChrome: boolean }
> = {
  hook: { accentMode: "navy", showChrome: false },
  problem: { accentMode: "amber", showChrome: true },
  introducing: { accentMode: "forest", showChrome: true },
  workflow: { accentMode: "forest", showChrome: true },
  trust: { accentMode: "navy", showChrome: true },
  results: { accentMode: "navy", showChrome: true },
  closing: { accentMode: "defect", showChrome: false },
};

export const VIDEO_CONFIG = {
  fps: timeline.fps,
  width: timeline.width,
  height: timeline.height,
  totalFrames: timeline.total_frames,
  totalDurationSec: timeline.total_duration_s,
  scenes: timeline.scenes as SceneTiming[],
};
