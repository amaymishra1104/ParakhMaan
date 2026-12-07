import React from "react";
import { Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { CinematicStage } from "./components/CinematicStage";
import { SCENE_META, VIDEO_CONFIG } from "./config/scenes";
import { Scene01Hook } from "./scenes/Scene01Hook";
import { Scene02Problem } from "./scenes/Scene02Problem";
import { Scene03Introducing } from "./scenes/Scene03Introducing";
import { Scene04Workflow } from "./scenes/Scene04Workflow";
import { Scene05Trust } from "./scenes/Scene05Trust";
import { Scene06Results } from "./scenes/Scene06Results";
import { Scene07Closing } from "./scenes/Scene07Closing";

const SCENE_COMPONENTS: Record<string, React.FC> = {
  hook: Scene01Hook,
  problem: Scene02Problem,
  introducing: Scene03Introducing,
  workflow: Scene04Workflow,
  trust: Scene05Trust,
  results: Scene06Results,
  closing: Scene07Closing,
};

export const ParakhMaanPitch: React.FC<{ includePreviewAudio?: boolean }> = ({
  includePreviewAudio = false,
}) => {
  const globalFrame = useCurrentFrame();

  return (
    <>
      {includePreviewAudio && <Audio src={staticFile("assets/audio/master_mix.m4a")} />}

      {VIDEO_CONFIG.scenes.map((sc) => {
        const Comp = SCENE_COMPONENTS[sc.id];
        const meta = SCENE_META[sc.id] || { accentMode: "navy", showChrome: true };
        return (
          <Sequence
            key={sc.id}
            name={`${sc.index.toString().padStart(2, "0")}-${sc.id}`}
            from={sc.start_frame}
            durationInFrames={sc.duration_frames}
          >
            {sc.id === "hook" ? (
              <Comp />
            ) : (
              <CinematicStage
                chapterIndex={sc.index}
                chapterTitle={sc.title}
                accentMode={meta.accentMode}
                showChrome={meta.showChrome}
                globalFrame={globalFrame}
                totalFrames={VIDEO_CONFIG.totalFrames}
              >
                <Comp />
              </CinematicStage>
            )}
          </Sequence>
        );
      })}
    </>
  );
};
