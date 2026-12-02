import React from "react";
import { Composition } from "remotion";
import { DynamicSceneHost } from "./DynamicSceneHost";
import { type RemotionSceneSpec, SceneHostPropsSchema } from "./schema";

const DEFAULT_SPEC: RemotionSceneSpec = {
  sceneId: "preview-scene",
  templateType: "kinetic_text",
  headline: "AI Creator Studio Motion Engine",
  subheadline: "Programmatic, audio-synchronized motion graphics powered by Remotion.",
  accentColor: "#6366f1",
  secondaryColor: "#22d3ee",
  backgroundColor: "#07090f",
  cameraMotion: "Slow push-in",
  items: [
    {
      label: "Deterministic",
      value: "React + TypeScript",
      detail: "Zod-validated specs rendered to crisp frames.",
    },
    {
      label: "Audio-Synced",
      value: "Word Timings",
      detail: "Aligned directly to Whisper speaker timestamps.",
    },
  ],
  wordTimings: [],
  width: 1920,
  height: 1080,
  fps: 30,
  durationInFrames: 180,
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="SceneSpecComposition"
      component={DynamicSceneHost}
      schema={SceneHostPropsSchema}
      durationInFrames={DEFAULT_SPEC.durationInFrames}
      fps={DEFAULT_SPEC.fps}
      width={DEFAULT_SPEC.width}
      height={DEFAULT_SPEC.height}
      defaultProps={{ spec: DEFAULT_SPEC }}
      calculateMetadata={({ props }) => ({
        durationInFrames: props.spec.durationInFrames,
        fps: props.spec.fps,
        width: props.spec.width,
        height: props.spec.height,
      })}
    />
  );
};
