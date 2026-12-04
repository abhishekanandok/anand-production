import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { RemotionSceneSpec } from "../schema";

export const CameraRig: React.FC<{
  cameraMotion: string;
  children: React.ReactNode;
}> = ({ cameraMotion, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const progress = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 1], {
    extrapolateRight: "clamp",
  });

  const low = cameraMotion.toLowerCase();
  let scale = 1.0 + progress * 0.11;
  let translateX = interpolate(progress, [0, 1], [-10, 10]);
  let translateY = 0;

  if (low.includes("pull")) {
    scale = 1.14 - progress * 0.14;
    translateX = 0;
  } else if (low.includes("pan")) {
    scale = 1.12;
    translateX = interpolate(progress, [0, 1], [32, -32]);
  } else if (low.includes("tilt")) {
    scale = 1.12;
    translateX = 0;
    translateY = interpolate(progress, [0, 1], [24, -24]);
  } else if (low.includes("static")) {
    scale = 1;
    translateX = 0;
  }

  return (
    <AbsoluteFill
      style={{
        transform: `scale(${scale.toFixed(4)}) translate(${translateX.toFixed(1)}px, ${translateY.toFixed(1)}px)`,
        transformOrigin: "center center",
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

export const AtmosphereLayer: React.FC<{
  accentColor: string;
  secondaryColor: string;
  backgroundColor: string;
}> = ({ accentColor, secondaryColor, backgroundColor }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const drift = interpolate(frame, [0, Math.max(1, durationInFrames)], [0, 40]);

  return (
    <AbsoluteFill style={{ backgroundColor, overflow: "hidden" }}>
      <div
        style={{
          position: "absolute",
          inset: -120,
          background: `radial-gradient(circle at ${28 + drift * 0.2}% 22%, ${accentColor}33, transparent 48%), radial-gradient(circle at ${76 - drift * 0.15}% 78%, ${secondaryColor}28, transparent 52%)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: 0.14,
          backgroundImage:
            "linear-gradient(to right, rgba(148,163,184,0.22) 1px, transparent 1px), linear-gradient(to bottom, rgba(148,163,184,0.22) 1px, transparent 1px)",
          backgroundSize: "72px 72px",
          transform: `translate(${-drift * 0.4}px, ${-drift * 0.25}px)`,
        }}
      />
    </AbsoluteFill>
  );
};

export const WordSyncCaptions: React.FC<{
  wordTimings: RemotionSceneSpec["wordTimings"];
  accentColor: string;
}> = ({ wordTimings, accentColor }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!wordTimings.length) return null;

  const currentSec = frame / fps;
  // Show a rolling window of up to 8 words centered around current spoken time
  let activeIndex = wordTimings.findIndex(
    (w) => currentSec >= w.start && currentSec <= w.end
  );
  if (activeIndex < 0) {
    activeIndex = wordTimings.findIndex((w) => w.start > currentSec);
    if (activeIndex < 0) activeIndex = wordTimings.length - 1;
  }
  const winStart = Math.max(0, activeIndex - 3);
  const windowWords = wordTimings.slice(winStart, winStart + 8);

  const pop = spring({
    frame: frame % 15,
    fps,
    config: { damping: 18, stiffness: 200 },
  });

  return (
    <div
      style={{
        position: "absolute",
        bottom: 54,
        left: 80,
        right: 80,
        display: "flex",
        justifyContent: "center",
        flexWrap: "wrap",
        gap: "10px 14px",
        padding: "16px 24px",
        borderRadius: 18,
        backgroundColor: "rgba(7, 9, 15, 0.78)",
        border: "1px solid rgba(148, 163, 184, 0.24)",
        backdropFilter: "blur(8px)",
      }}
    >
      {windowWords.map((w, idx) => {
        const isSpoken = currentSec >= w.start && currentSec <= w.end;
        const alreadySaid = currentSec > w.end;
        return (
          <span
            key={`${winStart + idx}-${w.word}`}
            style={{
              fontSize: 32,
              fontWeight: isSpoken ? 800 : 600,
              color: isSpoken ? "#ffffff" : alreadySaid ? "#cbd5e1" : "#64748b",
              padding: "2px 8px",
              borderRadius: 8,
              backgroundColor: isSpoken ? accentColor : "transparent",
              transform: isSpoken ? `scale(${1 + pop * 0.05})` : "scale(1)",
            }}
          >
            {w.word}
          </span>
        );
      })}
    </div>
  );
};
