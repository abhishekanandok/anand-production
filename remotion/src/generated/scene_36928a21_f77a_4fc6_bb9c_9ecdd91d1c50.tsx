import React from "react";
import { AbsoluteFill } from "remotion";
import type { RemotionSceneSpec } from "../schema";

export const generatedSceneSpec: RemotionSceneSpec = {
  "sceneId": "36928a21-f77a-4fc6-bb9c-9ecdd91d1c50",
  "templateType": "ui_demo",
  "headline": "COMMENT & FOLLOW",
  "subheadline": "Tap in for more crazy facts and forgotten history!",
  "accentColor": "#D62828",
  "secondaryColor": "#EAA221",
  "backgroundColor": "#FFF7EE",
  "cameraMotion": "Static eye-level locked frame",
  "items": [
    {
      "label": "Comment Thoughts",
      "value": "\ud83c\udf45 \ud83d\udc8a \ud83c\udf5f",
      "detail": "Would you have taken tomato pills in 1834?"
    },
    {
      "label": "Follow Channel",
      "value": "FOLLOW",
      "detail": "Instant daily doses of wild historical truths",
      "numericValue": 1.0
    },
    {
      "label": "Notification Bell",
      "value": "ALL ALERTS",
      "detail": "Never miss the next bizarre origin story",
      "numericValue": 100.0
    }
  ],
  "wordTimings": [],
  "width": 1080,
  "height": 1920,
  "fps": 30,
  "durationInFrames": 90
};

export const GeneratedSceneOverlay: React.FC<{ spec: RemotionSceneSpec }> = ({
  spec,
}) => {
  void spec;
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      <></>
    </AbsoluteFill>
  );
};
