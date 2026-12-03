import React from "react";
import { AbsoluteFill } from "remotion";
import type { RemotionSceneSpec } from "../schema";

export const generatedSceneSpec: RemotionSceneSpec = {
  "sceneId": "4a239a6c-e280-4dfb-9286-50086b7af1f4",
  "templateType": "ui_demo",
  "headline": "LIKE \u2022 SHARE \u2022 SUBSCRIBE",
  "subheadline": "The 25-Hour Day Awaits \u2022 Explore More Cosmic Mysteries",
  "accentColor": "#00f0ff",
  "secondaryColor": "#6366f1",
  "backgroundColor": "#070913",
  "cameraMotion": "Static frame",
  "items": [
    {
      "label": "Next Episode",
      "value": "PLAY NEXT",
      "detail": "How the Moon Steals Earth's Rotational Energy"
    },
    {
      "label": "Deep Dive",
      "value": "WATCH NOW",
      "detail": "Fossil Corals Reveal Ancient 400-Day Years"
    },
    {
      "label": "Future Clock",
      "value": "25 HOURS",
      "detail": "Estimated day length in 200 million years",
      "numericValue": 25.0
    },
    {
      "label": "Cosmic Science Community",
      "value": "SUBSCRIBE",
      "detail": "Join weekly astrophysics & planetary briefings"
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
  "durationInFrames": 60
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
