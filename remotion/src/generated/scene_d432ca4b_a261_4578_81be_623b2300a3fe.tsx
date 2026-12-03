import React from "react";
import { AbsoluteFill } from "remotion";
import type { RemotionSceneSpec } from "../schema";

export const generatedSceneSpec: RemotionSceneSpec = {
  "sceneId": "d432ca4b-a261-4578-81be-623b2300a3fe",
  "templateType": "ui_demo",
  "headline": "WELCOME TO THE 25-HOUR DAY",
  "subheadline": "Planetary rotational deceleration reaches +1 hr milestone: 25:00:00",
  "accentColor": "#f59e0b",
  "secondaryColor": "#38bdf8",
  "backgroundColor": "#050814",
  "cameraMotion": "Micro-zoom into hour digits",
  "items": [
    {
      "label": "Universal Diurnal Standard",
      "value": "25:00:00",
      "detail": "New solar day baseline established",
      "numericValue": 25.0
    },
    {
      "label": "Transition Event",
      "value": "24:59:59 \u2192 25:00:00",
      "detail": "Epoch clock tick sequence complete"
    },
    {
      "label": "Net Day Extension",
      "value": "+3,600 Seconds",
      "detail": "Cumulative lunar tidal braking impact",
      "numericValue": 3600.0
    },
    {
      "label": "Geological Forecast",
      "value": "+200M Years",
      "detail": "Estimated era for natural 25-hour day",
      "numericValue": 200.0
    }
  ],
  "wordTimings": [
    {
      "word": "Matlab",
      "start": 0.386,
      "end": 0.816
    },
    {
      "word": "hamara",
      "start": 0.906,
      "end": 1.256
    },
    {
      "word": "24-hour",
      "start": 1.546,
      "end": 2.116
    },
    {
      "word": "day",
      "start": 2.306,
      "end": 2.586
    },
    {
      "word": "slowly",
      "start": 2.946,
      "end": 3.316
    },
    {
      "word": "disappear",
      "start": 3.736,
      "end": 4.146
    },
    {
      "word": "ho",
      "start": 4.296,
      "end": 4.416
    },
    {
      "word": "raha",
      "start": 4.626,
      "end": 4.906
    },
    {
      "word": "hai.",
      "start": 4.936,
      "end": 5.166
    },
    {
      "word": "Future",
      "start": 5.566,
      "end": 5.896
    },
    {
      "word": "mein",
      "start": 5.996,
      "end": 6.136
    },
    {
      "word": "hamare",
      "start": 6.356,
      "end": 6.646
    },
    {
      "word": "descendants",
      "start": 6.996,
      "end": 7.556
    },
    {
      "word": "25",
      "start": 7.856,
      "end": 8.166
    },
    {
      "word": "ghante",
      "start": 8.446,
      "end": 8.786
    },
    {
      "word": "ka",
      "start": 8.876,
      "end": 9.026
    },
    {
      "word": "din",
      "start": 9.206,
      "end": 9.426
    },
    {
      "word": "dekhenge!",
      "start": 9.876,
      "end": 10.156
    },
    {
      "word": "Kaisi",
      "start": 0.0,
      "end": 0.35
    },
    {
      "word": "lagi",
      "start": 0.35,
      "end": 0.73
    },
    {
      "word": "ye",
      "start": 0.73,
      "end": 0.96
    },
    {
      "word": "cosmic",
      "start": 1.25,
      "end": 1.76
    },
    {
      "word": "reality?",
      "start": 1.83,
      "end": 2.44
    },
    {
      "word": "Subscribe",
      "start": 2.94,
      "end": 3.44
    },
    {
      "word": "for",
      "start": 3.52,
      "end": 3.69
    },
    {
      "word": "more",
      "start": 3.82,
      "end": 4.01
    },
    {
      "word": "science!",
      "start": 4.01,
      "end": 4.14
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
