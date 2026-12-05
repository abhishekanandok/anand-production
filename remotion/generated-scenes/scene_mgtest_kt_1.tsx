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

  // --- ANIMATION TIMELINES ---

  // Top Pill Badge entrance (Frames 2-24)
  const badgeSpring = spring({
    frame: Math.max(0, frame - 2),
    fps,
    config: { damping: 14, mass: 0.8, stiffness: 180 },
  });
  const badgeY = interpolate(badgeSpring, [0, 1], [-40, 0]);
  const badgeOpacity = interpolate(badgeSpring, [0, 0.4, 1], [0, 1, 1]);

  // PHASE 1: "MOTIVATION FADES." (Frames 6 - 48)
  const p1Word1Spring = spring({
    frame: Math.max(0, frame - 6),
    fps,
    config: { damping: 15, mass: 0.7, stiffness: 200 },
  });
  const p1Word1Y = interpolate(p1Word1Spring, [0, 1], [140, 0]);
  const p1Word1Opacity = interpolate(p1Word1Spring, [0, 0.3, 1], [0, 1, 1]);

  const p1Word2Spring = spring({
    frame: Math.max(0, frame - 14),
    fps,
    config: { damping: 16, mass: 0.8, stiffness: 190 },
  });
  const p1Word2Y = interpolate(p1Word2Spring, [0, 1], [140, 0]);
  const p1Word2Opacity = interpolate(p1Word2Spring, [0, 0.3, 1], [0, 1, 1]);

  // Phase 1 Dissolve / Fade out (Frames 38 - 50)
  const p1Exit = interpolate(frame, [38, 50], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const p1GroupOpacity = interpolate(p1Exit, [0, 1], [1, 0]);
  const p1GroupBlur = interpolate(p1Exit, [0, 1], [0, 24]);
  const p1GroupScale = interpolate(p1Exit, [0, 1], [1, 0.92]);

  // PHASE 2: "DISCIPLINE" (Starts Frame 48)
  const p2DisciplineSpring = spring({
    frame: Math.max(0, frame - 48),
    fps,
    config: { damping: 13, mass: 0.75, stiffness: 220 },
  });
  const p2DisciplineY = interpolate(p2DisciplineSpring, [0, 1], [120, 0]);
  const p2DisciplineOpacity = interpolate(p2DisciplineSpring, [0, 0.3, 1], [0, 1, 1]);

  // PHASE 2: "STAYS." SLAM IMPACT (Starts Frame 66)
  const slamFrame = Math.max(0, frame - 66);
  const slamSpring = spring({
    frame: slamFrame,
    fps,
    config: { damping: 12, mass: 1.25, stiffness: 280 },
  });
  const slamScale = interpolate(slamSpring, [0, 1], [2.6, 1]);
  const slamOpacity = interpolate(slamFrame, [0, 2], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Camera Shake on slam impact (Frames 66 - 84)
  const shakeIntensity = interpolate(frame, [66, 84], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const shakeY = Math.sin(frame * 3.4) * 22 * shakeIntensity;
  const shakeX = Math.cos(frame * 2.8) * 14 * shakeIntensity;

  // Impact Flash & Aura expansion
  const shockwaveScale = interpolate(frame, [66, 88], [0.6, 2.0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const shockwaveOpacity = interpolate(frame, [66, 70, 88], [0, 0.7, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const flashBg = interpolate(frame, [66, 71, 92], [0, 0.45, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Ambient Kinetic Grid movement
  const gridScroll = interpolate(frame, [0, 138], [0, 90], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Ambient gradient pulse
  const ambientGlow = interpolate(frame, [0, 66, 120], [0.25, 0.45, 0.3], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#07080B",
        width,
        height,
        overflow: "hidden",
        fontFamily: '"Inter", system-ui, -apple-system, sans-serif',
        transform: `translate(${shakeX}px, ${shakeY}px)`,
      }}
    >
      {/* ATMOSPHERIC BACKGROUND: Layer 1 - Deep Radial Glow */}
      <AbsoluteFill
        style={{
          opacity: ambientGlow,
          background:
            "radial-gradient(circle at 50% 50%, #FF3D00 0%, rgba(255, 61, 0, 0.08) 55%, transparent 80%)",
          transform: `scale(${interpolate(frame, [0, 138], [1, 1.15], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          })})`,
        }}
      />

      {/* ATMOSPHERIC BACKGROUND: Layer 2 - High-tech Blueprint Grid */}
      <div
        style={{
          position: "absolute",
          inset: -120,
          opacity: 0.22,
          backgroundImage:
            "linear-gradient(rgba(255, 255, 255, 0.12) 1.5px, transparent 1.5px), linear-gradient(90deg, rgba(255, 255, 255, 0.12) 1.5px, transparent 1.5px)",
          backgroundSize: "100px 100px",
          transform: `translateY(${gridScroll}px)`,
        }}
      />

      {/* Subtle Vertical Energy Lines */}
      <div
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          left: "10%",
          width: 1,
          backgroundColor: "rgba(255, 255, 255, 0.15)",
        }}
      />
      <div
        style={{
          position: "absolute",
          top: 0,
          bottom: 0,
          right: "10%",
          width: 1,
          backgroundColor: "rgba(255, 255, 255, 0.15)",
        }}
      />

      {/* Impact Shockwave Ring */}
      <div
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          width: 800,
          height: 800,
          marginLeft: -400,
          marginTop: -400,
          borderRadius: "50%",
          border: "4px solid #FF5100",
          opacity: shockwaveOpacity,
          transform: `scale(${shockwaveScale})`,
          pointerEvents: "none",
        }}
      />

      {/* Impact Flash Bloom */}
      <AbsoluteFill
        style={{
          backgroundColor: "#FF5100",
          opacity: flashBg,
          mixBlendMode: "screen",
          pointerEvents: "none",
        }}
      />

      {/* MAIN CONTENT CONTAINER */}
      <AbsoluteFill
        style={{
          padding: "0 70px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          alignItems: "center",
          paddingTop: 180,
          paddingBottom: 160,
          boxSizing: "border-box",
          zIndex: 3,
        }}
      >
        {/* TOP: Bold Eyebrow Badge (Noticeable & legible on mobile) */}
        <div
          style={{
            transform: `translateY(${badgeY}px)`,
            opacity: badgeOpacity,
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: "16px 36px",
            borderRadius: 999,
            backgroundColor: "rgba(255, 255, 255, 0.08)",
            border: "1.5px solid rgba(255, 255, 255, 0.2)",
            backdropFilter: "blur(16px)",
          }}
        >
          <div
            style={{
              width: 14,
              height: 14,
              borderRadius: "50%",
              backgroundColor: frame >= 66 ? "#FF3D00" : "#38BDF8",
              boxShadow:
                frame >= 66
                  ? "0 0 16px #FF3D00, 0 0 32px #FF3D00"
                  : "0 0 16px #38BDF8",
            }}
          />
          <span
            style={{
              color: "#FFFFFF",
              fontSize: 32,
              fontWeight: 800,
              letterSpacing: "0.18em",
              textTransform: "uppercase",
            }}
          >
            MINDSET PRINCIPLE
          </span>
        </div>

        {/* CENTER HERO LOCKUP: Fills full width & generous height */}
        <div
          style={{
            width: "100%",
            position: "relative",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            minHeight: 700,
          }}
        >
          {/* --- PHASE 1: MOTIVATION FADES --- */}
          {frame < 54 && (
            <div
              style={{
                position: "absolute",
                width: "100%",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
                opacity: p1GroupOpacity,
                filter: `blur(${p1GroupBlur}px)`,
                transform: `scale(${p1GroupScale})`,
              }}
            >
              {/* Line 1: MOTIVATION */}
              <div style={{ overflow: "hidden", padding: "4px 0" }}>
                <h1
                  style={{
                    margin: 0,
                    fontSize: 142,
                    lineHeight: 0.95,
                    fontWeight: 900,
                    letterSpacing: "-0.035em",
                    color: "#EAEFF8",
                    textTransform: "uppercase",
                    textAlign: "center",
                    transform: `translateY(${p1Word1Y}px)`,
                    opacity: p1Word1Opacity,
                  }}
                >
                  MOTIVATION
                </h1>
              </div>

              {/* Line 2: FADES. */}
              <div
                style={{
                  overflow: "hidden",
                  padding: "4px 0",
                  marginTop: 12,
                }}
              >
                <h1
                  style={{
                    margin: 0,
                    fontSize: 142,
                    lineHeight: 0.95,
                    fontWeight: 900,
                    letterSpacing: "-0.035em",
                    color: "#6B7280",
                    textTransform: "uppercase",
                    textAlign: "center",
                    transform: `translateY(${p1Word2Y}px)`,
                    opacity: p1Word2Opacity,
                  }}
                >
                  FADES.
                </h1>
              </div>
            </div>
          )}

          {/* --- PHASE 2: DISCIPLINE STAYS --- */}
          {frame >= 46 && (
            <div
              style={{
                position: "absolute",
                width: "100%",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              {/* DISCIPLINE */}
              <div
                style={{
                  overflow: "hidden",
                  padding: "8px 0",
                }}
              >
                <div
                  style={{
                    fontSize: 148,
                    lineHeight: 0.95,
                    fontWeight: 900,
                    letterSpacing: "-0.04em",
                    color: "#FFFFFF",
                    textTransform: "uppercase",
                    textAlign: "center",
                    transform: `translateY(${p2DisciplineY}px)`,
                    opacity: p2DisciplineOpacity,
                  }}
                >
                  DISCIPLINE
                </div>
              </div>

              {/* STAYS. (GIGANTIC SLAM LOCKUP) */}
              <div
                style={{
                  marginTop: 14,
                  transform: `scale(${slamScale})`,
                  opacity: slamOpacity,
                  transformOrigin: "center center",
                }}
              >
                <div
                  style={{
                    fontSize: 224,
                    lineHeight: 0.88,
                    fontWeight: 900,
                    letterSpacing: "-0.05em",
                    color: "#FF3D00",
                    textTransform: "uppercase",
                    textAlign: "center",
                    textShadow: "0 0 70px rgba(255, 61, 0, 0.7)",
                  }}
                >
                  STAYS.
                </div>
              </div>
            </div>
          )}
        </div>

        {/* BOTTOM: High-contrast Accent Footer & Indicator */}
        <div
          style={{
            width: "100%",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 18,
          }}
        >
          {/* Dynamic Progress Anchor Bar */}
          <div
            style={{
              width: "100%",
              height: 5,
              backgroundColor: "rgba(255, 255, 255, 0.1)",
              borderRadius: 4,
              overflow: "hidden",
            }}
          >
            <div
              style={{
                height: "100%",
                width: `${interpolate(frame, [0, 138], [12, 100], {
                  extrapolateLeft: "clamp",
                  extrapolateRight: "clamp",
                })}%`,
                backgroundColor: frame >= 66 ? "#FF3D00" : "#FFFFFF",
                boxShadow: frame >= 66 ? "0 0 16px #FF3D00" : "none",
              }}
            />
          </div>

          {/* Bottom Label */}
          <div
            style={{
              fontSize: 24,
              fontWeight: 700,
              letterSpacing: "0.22em",
              color: "rgba(255, 255, 255, 0.45)",
              textTransform: "uppercase",
            }}
          >
            PROVEN DAILY EXECUTION
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
