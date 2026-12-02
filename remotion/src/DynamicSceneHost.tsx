import React from "react";
import { AbsoluteFill } from "remotion";
import {
  AtmosphereLayer,
  CameraRig,
  WordSyncCaptions,
} from "./components/SceneMotionPrimitives";
import {
  DataChartTemplate,
  DiagramFlowTemplate,
  KineticTitleTemplate,
  MapSpotlightTemplate,
  TimelineTemplate,
  UiDemoTemplate,
} from "./components/Templates";
import { type RemotionSceneSpec, RemotionSceneSpecSchema } from "./schema";

export const DynamicSceneHost: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const parsed = RemotionSceneSpecSchema.parse(spec);

  let sceneBody: React.ReactNode;
  switch (parsed.templateType) {
    case "diagram":
      sceneBody = <DiagramFlowTemplate spec={parsed} />;
      break;
    case "chart":
      sceneBody = <DataChartTemplate spec={parsed} />;
      break;
    case "timeline":
      sceneBody = <TimelineTemplate spec={parsed} />;
      break;
    case "map":
      sceneBody = <MapSpotlightTemplate spec={parsed} />;
      break;
    case "ui_demo":
      sceneBody = <UiDemoTemplate spec={parsed} />;
      break;
    case "infographic":
    case "kinetic_text":
    default:
      sceneBody = <KineticTitleTemplate spec={parsed} />;
      break;
  }

  return (
    <AbsoluteFill
      style={{
        fontFamily: "system-ui, -apple-system, Segoe UI, sans-serif",
        backgroundColor: parsed.backgroundColor,
      }}
    >
      <AtmosphereLayer
        accentColor={parsed.accentColor}
        secondaryColor={parsed.secondaryColor}
        backgroundColor={parsed.backgroundColor}
      />
      <CameraRig cameraMotion={parsed.cameraMotion}>{sceneBody}</CameraRig>
      <WordSyncCaptions wordTimings={parsed.wordTimings} accentColor={parsed.accentColor} />
    </AbsoluteFill>
  );
};
