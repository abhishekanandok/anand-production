import React from "react";
import {
  AbsoluteFill,
  useCurrentFrame,
  useVideoConfig,
  interpolate,
  spring,
  Easing,
} from "remotion";

export const GeneratedScene: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();

  // Phase 1 (Motivation Fades): frames 0 to 52
  const p1Spring = spring({
    frame,
    fps,
    config: { damping: 15, mass: 0.7, stiffness: 180 },
  });

  const p1Y = interpolate(p1Spring, [0, 1], [90, 0]);
  const p1Opacity = interpolate(p1Spring, [0, 1], [0, 1]);

  // "Fades" blur and exit out
  const fadeOutProgress = interpolate(frame, [34, 48], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const p1ExitOpacity = interpolate(fadeOutProgress, [0, 1], [1, 0]);
  const p1ExitBlur = interpolate(fadeOutProgress, [0, 1], [0, 18]);
  const p1ExitScale = interpolate(fadeOutProgress, [0, 1], [1, 0.94]);

  // Phase 2: "DISCIPLINE" (starts ~frame 46)
  const p2DisciplineSpring = spring({
    frame: Math.max(0, frame - 46),
    fps,
    config: { damping: 14, mass: 0.6, stiffness: 220 },
  });

  const disciplineY = interpolate(p2DisciplineSpring, [0, 1], [100, 0]);
  const disciplineOpacity = interpolate(p2DisciplineSpring, [0, 0.4, 1], [0, 1, 1]);

  // Phase 2: "STAYS." SLAM (starts frame 64)
  const slamFrame = Math.max(0, frame - 64);
  const slamSpring = spring({
    frame: slamFrame,
    fps,
    config: { damping: 13, mass: 1.1, stiffness: 260 },
  });

  const slamScale = interpolate(slamSpring, [0, 1], [2.4, 1]);
  const slamOpacity = interpolate(slamFrame, [0, 2], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Slam impact impact shake (frames 65 - 78)
  const shakeProgress = interpolate(frame, [65, 78], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const shakeOffset =
    Math.sin(frame * 2.8) * 16 * shakeProgress;

  // Secondary impact lines flash
  const lineExpand = interpolate(frame, [64, 82], [0, 420], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const lineOpacity = interpolate(frame, [64, 70, 84], [0, 0.9, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Background pulse accent on impact
  const bgFlash = interpolate(frame, [64, 72, 92], [0, 0.35, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Ambient background slow pan (very subtle, settles completely)
  const bgPan = interpolate(frame, [0, 110], [0, -35], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.quad),
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#0B0D12",
        width,
        height,
        overflow: "hidden",
        transform: `translateY(${shakeOffset}px)`,
        fontFamily: '"Inter", system-ui, -apple-system, sans-serif',
      }}
    >
      {/* Background Graphic Grid & Ambient Lighting */}
      <AbsoluteFill
        style={{
          opacity: 0.45,
          backgroundImage:
            "radial-gradient(circle at 50% 50%, rgba(255, 94, 30, 0.22) 0%, transparent 65%)",
          transform: `translateY(${bgPan}px)`,
        }}
      />

      {/* Subtle geometric line pattern */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: 0.12,
          backgroundImage:
            "linear-gradient(rgba(255, 255, 255, 0.15) 1px, transparent 1px), linear-gradient(90deg, rgba(255, 255, 255, 0.15) 1px, transparent 1px)",
          backgroundSize: "80px 80px",
          backgroundPosition: "center center",
        }}
      />

      {/* Flash impact bloom */}
      <AbsoluteFill
        style={{
          backgroundColor: "#FF5E1E",
          opacity: bgFlash,
          mixBlendMode: "screen",
          pointerEvents: "none",
        }}
      />

      {/* Safe Area Container (Vertical 9:16 safe bounds: 83% W x 73% H) */}
      <AbsoluteFill
        style={{
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          alignItems: "center",
          padding: "0 8.5%",
          zIndex: 2,
        }}
      >
        {/* Top Tagline / Category Micro-label */}
        <div
          style={{
            letterSpacing: "0.28em",
            fontSize: 22,
            fontWeight: 700,
            color: "#FF5E1E",
            textTransform: "uppercase",
            marginBottom: 36,
            opacity: interpolate(frame, [8, 22], [0, 0.85], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            }),
            transform: `translateY(${interpolate(frame, [8, 22], [15, 0], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            })}px)`,
          }}
        >
          Mindset Rule #01
        </div>

        {/* PHASE 1: "Motivation fades." */}
        {frame < 54 && (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              position: "absolute",
              opacity: p1ExitOpacity,
              filter: `blur(${p1ExitBlur}px)`,
              transform: `scale(${p1ExitScale})`,
            }}
          >
            {/* Masked reveal container for MOTIVATION */}
            <div
              style={{
                overflow: "hidden",
                paddingBottom: 8,
              }}
            >
              <h1
                style={{
                  margin: 0,
                  fontSize: 104,
                  lineHeight: 0.95,
                  fontWeight: 900,
                  letterSpacing: "-0.035em",
                  color: "#F2F4F8",
                  textTransform: "uppercase",
                  transform: `translateY(${p1Y}px)`,
                  opacity: p1Opacity,
                }}
              >
                Motivation
              </h1>
            </div>

            {/* Masked reveal for FADES */}
            <div
              style={{
                overflow: "hidden",
                marginTop: 12,
              }}
            >
              <h2
                style={{
                  margin: 0,
                  fontSize: 78,
                  lineHeight: 1,
                  fontWeight: 800,
                  letterSpacing: "-0.02em",
                  color: "#758095",
                  fontStyle: "italic",
                  transform: `translateY(${interpolate(
                    spring({
                      frame: Math.max(0, frame - 10),
                      fps,
                      config: { damping: 16, mass: 0.8, stiffness: 170 },
                    }),
                    [0, 1],
                    [80, 0]
                  )}px)`,
                  opacity: interpolate(frame, [10, 24], [0, 1], {
                    extrapolateLeft: "clamp",
                    extrapolateRight: "clamp",
                  }),
                }}
              >
                fades.
              </h2>
            </div>
          </div>
        )}

        {/* PHASE 2: "Discipline stays." */}
        {frame >= 44 && (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              width: "100%",
            }}
          >
            {/* Word: DISCIPLINE */}
            <div
              style={{
                overflow: "hidden",
                paddingBottom: 6,
              }}
            >
              <div
                style={{
                  fontSize: 82,
                  lineHeight: 1,
                  fontWeight: 900,
                  letterSpacing: "-0.025em",
                  color: "#CCD4E0",
                  textTransform: "uppercase",
                  opacity: disciplineOpacity,
                  transform: `translateY(${disciplineY}px)`,
                }}
              >
                Discipline
              </div>
            </div>

            {/* Huge Word: STAYS. */}
            <div
              style={{
                position: "relative",
                marginTop: 8,
                display: "flex",
                justifyContent: "center",
                alignItems: "center",
                width: "100%",
              }}
            >
              {/* Horizontal impact expansion lines */}
              <div
                style={{
                  position: "absolute",
                  height: 3,
                  width: lineExpand,
                  backgroundColor: "#FF5E1E",
                  opacity: lineOpacity,
                  borderRadius: 2,
                  boxShadow: "0 0 24px rgba(255, 94, 30, 0.9)",
                }}
              />

              <div
                style={{
                  fontSize: 168,
                  lineHeight: 0.9,
                  fontWeight: 950,
                  letterSpacing: "-0.045em",
                  color: "#FFFFFF",
                  textTransform: "uppercase",
                  textShadow:
                    "0 10px 40px rgba(255, 94, 30, 0.45), 0 2px 10px rgba(0, 0, 0, 0.8)",
                  opacity: slamOpacity,
                  transform: `scale(${slamScale})`,
                  transformOrigin: "center center",
                }}
              >
                STAYS<span style={{ color: "#FF5E1E" }}>.</span>
              </div>
            </div>

            {/* Sub-pill badge that anchors the statement */}
            <div
              style={{
                marginTop: 48,
                padding: "14px 34px",
                borderRadius: 999,
                backgroundColor: "rgba(255, 255, 255, 0.06)",
                border: "1px solid rgba(255, 255, 255, 0.16)",
                backdropFilter: "blur(10px)",
                opacity: interpolate(frame, [80, 96], [0, 1], {
                  extrapolateLeft: "clamp",
                  extrapolateRight: "clamp",
                }),
                transform: `translateY(${interpolate(frame, [80, 96], [20, 0], {
                  extrapolateLeft: "clamp",
                  extrapolateRight: "clamp",
                  easing: Easing.out(Easing.cubic),
                })}px)`,
              }}
            >
              <span
                style={{
                  fontSize: 22,
                  fontWeight: 700,
                  color: "#E0E5EC",
                  letterSpacing: "0.08em",
                  textTransform: "uppercase",
                }}
              >
                Every Single Day
              </span>
            </div>
          </div>
        )}
      </AbsoluteFill>

      {/* High-tech Framing Accents on corners */}
      <div
        style={{
          position: "absolute",
          top: 90,
          left: 70,
          width: 32,
          height: 32,
          borderTop: "3px solid rgba(255, 255, 255, 0.35)",
          borderLeft: "3px solid rgba(255, 255, 255, 0.35)",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: 90,
          right: 70,
          width: 32,
          height: 32,
          borderBottom: "3px solid rgba(255, 255, 255, 0.35)",
          borderRight: "3px solid rgba(255, 255, 255, 0.35)",
        }}
      />
    </AbsoluteFill>
  );
};
