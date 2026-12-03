import React from "react";
import { AbsoluteFill } from "remotion";
import type { RemotionSceneSpec } from "../schema";

export const generatedSceneSpec: RemotionSceneSpec = {
  "sceneId": "ed82e497-45bf-4750-b38d-54833024802e",
  "templateType": "kinetic_text",
  "headline": "24 HOURS IS A LIE",
  "subheadline": "Earth's rotation is slowing down\u2014a day was never fixed in stone.",
  "accentColor": "#ff2a5f",
  "secondaryColor": "#06b6d4",
  "backgroundColor": "#050811",
  "cameraMotion": "Rapid zoom-in",
  "items": [
    {
      "label": "Modern Era",
      "value": "24.0 Hours",
      "detail": "Standard modern day length",
      "numericValue": 24.0
    },
    {
      "label": "600M Years Ago",
      "value": "21.0 Hours",
      "detail": "Early planetary rotation period",
      "numericValue": 21.0
    },
    {
      "label": "Tidal Friction",
      "value": "Decelerating",
      "detail": "Oceanic drag acting as a cosmic brake"
    }
  ],
  "wordTimings": [
    {
      "word": "Aapki",
      "start": 0.06,
      "end": 0.39
    },
    {
      "word": "ghadi",
      "start": 0.67,
      "end": 0.97
    },
    {
      "word": "ka",
      "start": 1.05,
      "end": 1.24
    },
    {
      "word": "ek",
      "start": 1.38,
      "end": 1.56
    },
    {
      "word": "din",
      "start": 1.84,
      "end": 2.07
    },
    {
      "word": "hamesha",
      "start": 2.42,
      "end": 2.81
    },
    {
      "word": "24",
      "start": 3.17,
      "end": 3.37
    },
    {
      "word": "ghante",
      "start": 3.63,
      "end": 3.84
    },
    {
      "word": "ka",
      "start": 3.96,
      "end": 4.05
    },
    {
      "word": "nahi",
      "start": 4.29,
      "end": 4.41
    },
    {
      "word": "tha!",
      "start": 4.5,
      "end": 4.75
    },
    {
      "word": "Exactly",
      "start": 0.042,
      "end": 0.522
    },
    {
      "word": "chhe-sau",
      "start": 0.872,
      "end": 1.322
    },
    {
      "word": "million",
      "start": 1.562,
      "end": 1.912
    },
    {
      "word": "saal",
      "start": 2.072,
      "end": 2.292
    },
    {
      "word": "pehle,",
      "start": 2.592,
      "end": 2.932
    },
    {
      "word": "Earth",
      "start": 3.252,
      "end": 3.552
    },
    {
      "word": "par",
      "start": 3.762,
      "end": 3.932
    },
    {
      "word": "ek",
      "start": 4.082,
      "end": 4.292
    },
    {
      "word": "din",
      "start": 4.522,
      "end": 4.742
    },
    {
      "word": "sirf",
      "start": 4.992,
      "end": 5.292
    },
    {
      "word": "21",
      "start": 5.542,
      "end": 5.682
    },
    {
      "word": "ghante",
      "start": 5.932,
      "end": 6.262
    },
    {
      "word": "ka",
      "start": 6.362,
      "end": 6.502
    },
    {
      "word": "hota",
      "start": 6.692,
      "end": 6.952
    },
    {
      "word": "tha.",
      "start": 7.042,
      "end": 7.242
    },
    {
      "word": "Kyunki",
      "start": 0.0,
      "end": 0.43
    },
    {
      "word": "hamari",
      "start": 0.43,
      "end": 0.77
    },
    {
      "word": "Earth",
      "start": 0.77,
      "end": 1.25
    },
    {
      "word": "silently",
      "start": 1.39,
      "end": 1.84
    },
    {
      "word": "brakes",
      "start": 1.84,
      "end": 2.27
    },
    {
      "word": "laga",
      "start": 2.27,
      "end": 2.51
    },
    {
      "word": "rahi",
      "start": 2.51,
      "end": 2.63
    },
    {
      "word": "hai!",
      "start": 2.63,
      "end": 2.74
    }
  ],
  "width": 1920,
  "height": 1080,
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
