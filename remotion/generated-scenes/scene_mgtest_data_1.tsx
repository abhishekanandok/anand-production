import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

interface DataPoint {
  year: string;
  value: number;
  highlight?: boolean;
}

const DATA: DataPoint[] = [
  { year: "2017", value: 0.1 },
  { year: "2018", value: 0.6 },
  { year: "2019", value: 1.3 },
  { year: "2020", value: 2.2 },
  { year: "2021", value: 4.6 },
  { year: "2022", value: 7.8 },
  { year: "2023", value: 11.2 },
  { year: "2024", value: 15.0 },
  { year: "2025", value: 18.0, highlight: true },
];

const MAX_VAL = 20;
const GRID_STEPS = [0, 5, 10, 15, 20];

export const GeneratedScene: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Header entrance
  const headerSpring = spring({
    frame,
    fps,
    config: { damping: 16, stiffness: 120 },
  });
  const headerOpacity = interpolate(headerSpring, [0, 1], [0, 1]);
  const headerY = interpolate(headerSpring, [0, 1], [-20, 0]);

  // Running counter for highlight headline
  const counterValue = interpolate(frame, [25, 110], [0.1, 18.0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Chart sizing
  const chartWidth = 1620;
  const chartHeight = 540;

  // Accent pulse on the 2025 climax
  const pulse = interpolate(
    Math.sin((frame / fps) * 4),
    [-1, 1],
    [0.85, 1.15],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#070D1D",
        fontFamily: '"Inter", system-ui, -apple-system, sans-serif',
        color: "#FFFFFF",
        overflow: "hidden",
      }}
    >
      {/* Ambient background glows */}
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(circle at 82% 58%, rgba(0, 245, 160, 0.16) 0%, rgba(7, 13, 29, 0) 55%), radial-gradient(circle at 25% 25%, rgba(59, 130, 246, 0.22) 0%, rgba(7, 13, 29, 0) 60%)",
        }}
      />

      {/* Background geometric accents */}
      <div
        style={{
          position: "absolute",
          top: -120,
          right: -80,
          width: 520,
          height: 520,
          borderRadius: "50%",
          border: "1px solid rgba(148, 163, 184, 0.08)",
          pointerEvents: "none",
        }}
      />

      {/* Main Safe Area Container */}
      <div
        style={{
          position: "absolute",
          left: 110,
          top: 72,
          right: 110,
          bottom: 64,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
        }}
      >
        {/* Header Block */}
        <div
          style={{
            opacity: headerOpacity,
            transform: `translateY(${headerY}px)`,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            gap: 40,
          }}
        >
          <div style={{ flex: 1 }}>
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 10,
                padding: "6px 14px",
                borderRadius: 20,
                backgroundColor: "rgba(0, 245, 160, 0.12)",
                border: "1px solid rgba(0, 245, 160, 0.35)",
                color: "#00F5A0",
                fontSize: 15,
                fontWeight: 800,
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                marginBottom: 14,
              }}
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: "50%",
                  backgroundColor: "#00F5A0",
                  boxShadow: "0 0 8px #00F5A0",
                }}
              />
              Monthly UPI Transaction Volume
            </div>

            <div
              style={{
                fontSize: 66,
                fontWeight: 900,
                letterSpacing: "-0.035em",
                lineHeight: 1.05,
                color: "#F8FAFC",
              }}
            >
              <span
                style={{
                  color: "#00F5A0",
                  textShadow: "0 0 35px rgba(0, 245, 160, 0.45)",
                }}
              >
                {counterValue.toFixed(1)} Billion
              </span>{" "}
              payments a month
            </div>
          </div>

          {/* Stat Pill & Growth Highlight */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 20,
              marginTop: 10,
            }}
          >
            <div
              style={{
                textAlign: "right",
                padding: "16px 28px",
                borderRadius: 18,
                background: "rgba(15, 23, 42, 0.85)",
                border: "1px solid rgba(148, 163, 184, 0.25)",
                boxShadow: "0 12px 30px rgba(0,0,0,0.35)",
              }}
            >
              <div
                style={{
                  fontSize: 13,
                  fontWeight: 700,
                  color: "#94A3B8",
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  marginBottom: 4,
                }}
              >
                Growth Multiple
              </div>
              <div
                style={{
                  fontSize: 42,
                  fontWeight: 900,
                  color: "#00F5A0",
                  lineHeight: 1,
                  letterSpacing: "-0.02em",
                }}
              >
                180×
              </div>
            </div>
          </div>
        </div>

        {/* Chart Canvas Area */}
        <div
          style={{
            position: "relative",
            width: chartWidth,
            height: chartHeight,
            alignSelf: "center",
          }}
        >
          {/* Grid lines and horizontal values */}
          {GRID_STEPS.map((stepVal) => {
            const yPos = chartHeight - (stepVal / MAX_VAL) * (chartHeight - 60) - 40;
            return (
              <div key={stepVal}>
                <div
                  style={{
                    position: "absolute",
                    left: 0,
                    top: yPos - 12,
                    width: 55,
                    textAlign: "right",
                    fontSize: 20,
                    fontWeight: 700,
                    color: stepVal === 0 ? "#E2E8F0" : "#94A3B8",
                    letterSpacing: "-0.01em",
                  }}
                >
                  {stepVal}B
                </div>
                <div
                  style={{
                    position: "absolute",
                    left: 75,
                    right: 0,
                    top: yPos,
                    height: stepVal === 0 ? 2 : 1,
                    backgroundColor:
                      stepVal === 0
                        ? "rgba(226, 232, 240, 0.6)"
                        : "rgba(148, 163, 184, 0.22)",
                  }}
                />
              </div>
            );
          })}Status

          {/* Bars Container */}
          <div
            style={{
              position: "absolute",
              left: 95,
              right: 15,
              bottom: 40,
              height: chartHeight - 60,
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-end",
            }}
          >
            {DATA.map((item, idx) => {
              const startFrame = 10 + idx * 8;
              const barSpring = spring({
                frame: Math.max(0, frame - startFrame),
                fps,
                config: { damping: 14, stiffness: 110 },
              });

              const barProgress = interpolate(barSpring, [0, 1], [0, 1], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              });

              const maxHeight = chartHeight - 80;
              const targetHeight = (item.value / MAX_VAL) * maxHeight;
              const currentHeight = Math.max(8, targetHeight * barProgress);

              const isHighlight = item.highlight;
              const barGlow = isHighlight && frame > 90 ? pulse * 25 : 0;

              return (
                <div
                  key={item.year}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    width: 120,
                    transform: `scale(${isHighlight && frame > 100 ? 1.02 : 1})`,
                    transition: "transform 0.15s ease",
                  }}
                >
                  {/* Numerical Value Label Above Bar */}
                  <div
                    style={{
                      fontSize: isHighlight ? 28 : 22,
                      fontWeight: 800,
                      color: isHighlight ? "#00F5A0" : "#F1F5F9",
                      marginBottom: 10,
                      opacity: barProgress,
                      transform: `translateY(${(1 - barProgress) * 14}px)`,
                      letterSpacing: "-0.02em",
                      textShadow: isHighlight
                        ? "0 0 20px rgba(0,245,160,0.8)"
                        : "0 2px 8px rgba(0,0,0,0.7)",
                    }}
                  >
                    {item.value < 1
                      ? item.value.toFixed(1)
                      : item.value >= 10
                      ? item.value.toFixed(1)
                      : item.value.toFixed(1)}
                    B
                  </div>

                  {/* Bar shape */}
                  <div
                    style={{
                      width: "100%",
                      height: currentHeight,
                      borderRadius: "10px 10px 4px 4px",
                      background: isHighlight
                        ? "linear-gradient(180deg, #00F5A0 0%, #059669 100%)"
                        : "linear-gradient(180deg, #38BDF8 0%, #1E3A8A 100%)",
                      boxShadow: isHighlight
                        ? `0 0 ${25 + barGlow}px rgba(0, 245, 160, 0.65), 0 8px 30px rgba(0, 245, 160, 0.4)`
                        : "0 4px 20px rgba(14, 165, 233, 0.25)",
                      border: isHighlight
                        ? "2px solid #A7F3D0"
                        : "1px solid rgba(125, 211, 252, 0.45)",
                      position: "relative",
                    }}
                  >
                    {/* Top edge gloss */}
                    <div
                      style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        right: 0,
                        height: 3,
                        background: isHighlight
                          ? "rgba(255,255,255,0.8)"
                          : "rgba(255,255,255,0.45)",
                        borderRadius: "10px 10px 0 0",
                      }}
                    />
                  </div>

                  {/* Year X-Axis Label */}
                  <div
                    style={{
                      marginTop: 14,
                      fontSize: 22,
                      fontWeight: isHighlight ? 800 : 700,
                      color: isHighlight ? "#00F5A0" : "#CBD5E1",
                      letterSpacing: "0.02em",
                    }}
                  >
                    {item.year}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
