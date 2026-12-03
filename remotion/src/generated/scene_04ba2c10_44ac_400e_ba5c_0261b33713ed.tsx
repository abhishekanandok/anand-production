import React from "react";
import { AbsoluteFill } from "remotion";
import type { RemotionSceneSpec } from "../schema";

export const generatedSceneSpec: RemotionSceneSpec = {
  "sceneId": "04ba2c10-44ac-400e-ba5c-0261b33713ed",
  "templateType": "infographic",
  "headline": "MORE MASS AT EQUATOR = SLOWER SPIN",
  "subheadline": "Conservation of Angular Momentum: L = I \u00b7 \u03c9",
  "accentColor": "#38bdf8",
  "secondaryColor": "#f59e0b",
  "backgroundColor": "#080c16",
  "cameraMotion": "Smooth drift with spring snap",
  "items": [
    {
      "label": "Angular Momentum (L)",
      "value": "Conserved",
      "detail": "Planetary system momentum remains constant without external torque"
    },
    {
      "label": "Mass Redistribution",
      "value": "Poles \u2192 Equator",
      "detail": "Melting glacial water shifts mass outward away from Earth's spin axis"
    },
    {
      "label": "Moment of Inertia (I)",
      "value": "Rises (\u2191)",
      "detail": "Increased radial distance dramatically elevates rotational inertia"
    },
    {
      "label": "Angular Velocity (\u03c9)",
      "value": "Drops (\u2193)",
      "detail": "Rotation slows like an ice skater extending arms, lengthening the day"
    }
  ],
  "wordTimings": [
    {
      "word": "Aur",
      "start": 0.0,
      "end": 0.43
    },
    {
      "word": "ab,",
      "start": 0.43,
      "end": 0.73
    },
    {
      "word": "global",
      "start": 1.13,
      "end": 1.57
    },
    {
      "word": "warming",
      "start": 1.57,
      "end": 1.96
    },
    {
      "word": "ne",
      "start": 2.08,
      "end": 2.27
    },
    {
      "word": "game",
      "start": 2.51,
      "end": 2.76
    },
    {
      "word": "hi",
      "start": 2.87,
      "end": 3.0
    },
    {
      "word": "badal",
      "start": 3.23,
      "end": 3.49
    },
    {
      "word": "diya",
      "start": 3.49,
      "end": 3.73
    },
    {
      "word": "Polar",
      "start": 0.385,
      "end": 0.695
    },
    {
      "word": "ice",
      "start": 0.815,
      "end": 1.055
    },
    {
      "word": "rapidly",
      "start": 1.055,
      "end": 1.515
    },
    {
      "word": "pighal",
      "start": 1.515,
      "end": 1.835
    },
    {
      "word": "kar",
      "start": 1.935,
      "end": 2.195
    },
    {
      "word": "equator",
      "start": 2.225,
      "end": 2.655
    },
    {
      "word": "ki",
      "start": 2.765,
      "end": 2.925
    },
    {
      "word": "taraf",
      "start": 3.125,
      "end": 3.395
    },
    {
      "word": "shift",
      "start": 3.655,
      "end": 4.15
    },
    {
      "word": "ho",
      "start": 4.15,
      "end": 4.29
    },
    {
      "word": "rahi",
      "start": 4.49,
      "end": 4.79
    },
    {
      "word": "hai\u2014bilkul",
      "start": 4.79,
      "end": 5.43
    },
    {
      "word": "ek",
      "start": 5.57,
      "end": 0.05
    },
    {
      "word": "spinning",
      "start": 5.86,
      "end": 0.05
    },
    {
      "word": "figure",
      "start": 6.22,
      "end": 0.05
    },
    {
      "word": "skater",
      "start": 6.55,
      "end": 0.05
    },
    {
      "word": "ki",
      "start": 6.74,
      "end": 0.05
    },
    {
      "word": "tarah",
      "start": 7.02,
      "end": 0.05
    },
    {
      "word": "jo",
      "start": 7.18,
      "end": 0.05
    },
    {
      "word": "apne",
      "start": 7.46,
      "end": 0.05
    },
    {
      "word": "haath",
      "start": 7.74,
      "end": 0.05
    },
    {
      "word": "phaila",
      "start": 8.08,
      "end": 0.05
    },
    {
      "word": "kar",
      "start": 8.32,
      "end": 0.05
    },
    {
      "word": "slow",
      "start": 8.57,
      "end": 0.05
    },
    {
      "word": "ho",
      "start": 8.76,
      "end": 0.05
    },
    {
      "word": "jati",
      "start": 9.0,
      "end": 0.05
    },
    {
      "word": "hai.",
      "start": 9.22,
      "end": 0.05
    }
  ],
  "width": 1920,
  "height": 1080,
  "fps": 30,
  "durationInFrames": 120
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
