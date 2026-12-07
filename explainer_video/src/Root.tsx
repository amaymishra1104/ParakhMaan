import React from "react";
import { Composition } from "remotion";
import { ParakhMaanPitch } from "./ParakhMaanPitch";
import { SCENE_META, VIDEO_CONFIG } from "./config/scenes";
import { CinematicStage } from "./components/CinematicStage";
import { Scene01Hook } from "./scenes/Scene01Hook";
import { Scene02Problem } from "./scenes/Scene02Problem";
import { Scene03Introducing } from "./scenes/Scene03Introducing";
import { Scene04Workflow } from "./scenes/Scene04Workflow";
import { Scene05Trust } from "./scenes/Scene05Trust";
import { Scene06Results } from "./scenes/Scene06Results";
import { Scene07Closing } from "./scenes/Scene07Closing";

const SCENE_LIST: Array<{ id: string; Comp: React.FC }> = [
  { id: "hook", Comp: Scene01Hook },
  { id: "problem", Comp: Scene02Problem },
  { id: "introducing", Comp: Scene03Introducing },
  { id: "workflow", Comp: Scene04Workflow },
  { id: "trust", Comp: Scene05Trust },
  { id: "results", Comp: Scene06Results },
  { id: "closing", Comp: Scene07Closing },
];

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="ParakhMaanPitch"
        component={ParakhMaanPitch}
        durationInFrames={VIDEO_CONFIG.totalFrames}
        fps={VIDEO_CONFIG.fps}
        width={VIDEO_CONFIG.width}
        height={VIDEO_CONFIG.height}
        defaultProps={{ includePreviewAudio: false }}
      />

      {VIDEO_CONFIG.scenes.map((sc) => {
        const entry = SCENE_LIST.find((x) => x.id === sc.id);
        if (!entry) return null;
        const Comp = entry.Comp;
        const meta = SCENE_META[sc.id] || { accentMode: "navy", showChrome: true };
        const Standalone: React.FC = () =>
          sc.id === "hook" ? (
            <Comp />
          ) : (
            <CinematicStage
              chapterIndex={sc.index}
              chapterTitle={sc.title}
              accentMode={meta.accentMode}
              showChrome={meta.showChrome}
              globalFrame={sc.start_frame}
              totalFrames={VIDEO_CONFIG.totalFrames}
            >
              <Comp />
            </CinematicStage>
          );
        return (
          <Composition
            key={sc.id}
            id={`Scene0${sc.index}-${sc.id}`}
            component={Standalone}
            durationInFrames={sc.duration_frames}
            fps={VIDEO_CONFIG.fps}
            width={VIDEO_CONFIG.width}
            height={VIDEO_CONFIG.height}
          />
        );
      })}
    </>
  );
};
