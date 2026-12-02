import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { RemotionSceneSpec } from "../schema";

function useEntrance(delayFrames = 0) {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({
    frame: Math.max(0, frame - delayFrames),
    fps,
    config: { damping: 16, stiffness: 120 },
  });
}

const HeaderBlock: React.FC<{
  headline: string;
  subheadline: string;
  accentColor: string;
}> = ({ headline, subheadline, accentColor }) => {
  const enter = useEntrance(0);
  const y = interpolate(enter, [0, 1], [28, 0]);
  return (
    <div style={{ opacity: enter, transform: `translateY(${y}px)` }}>
      <div
        style={{
          width: 84,
          height: 5,
          borderRadius: 99,
          backgroundColor: accentColor,
          marginBottom: 18,
        }}
      />
      <h1
        style={{
          fontSize: 60,
          lineHeight: 1.1,
          fontWeight: 800,
          color: "#f8fafc",
          margin: 0,
          letterSpacing: "-0.02em",
        }}
      >
        {headline}
      </h1>
      {subheadline ? (
        <p
          style={{
            fontSize: 26,
            color: "#94a3b8",
            marginTop: 14,
            maxWidth: 1120,
            lineHeight: 1.4,
          }}
        >
          {subheadline}
        </p>
      ) : null}
    </div>
  );
};

export const KineticTitleTemplate: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const cards = spec.items.length
    ? spec.items
    : [
        { label: "Core Concept", value: "Key Insight", detail: spec.subheadline },
        { label: "Evidence", value: "Verified", detail: "Grounded visual storytelling" },
      ];
  return (
    <div style={{ padding: "86px 96px", display: "flex", flexDirection: "column", gap: 44 }}>
      <HeaderBlock
        headline={spec.headline}
        subheadline={spec.subheadline}
        accentColor={spec.accentColor}
      />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 24 }}>
        {cards.slice(0, 4).map((item, idx) => (
          <KineticCard key={idx} item={item} delay={12 + idx * 10} accent={spec.accentColor} />
        ))}
      </div>
    </div>
  );
};

const KineticCard: React.FC<{
  item: RemotionSceneSpec["items"][number];
  delay: number;
  accent: string;
}> = ({ item, delay, accent }) => {
  const enter = useEntrance(delay);
  return (
    <div
      style={{
        opacity: enter,
        transform: `translateY(${interpolate(enter, [0, 1], [32, 0])}px)`,
        backgroundColor: "rgba(15, 23, 42, 0.85)",
        border: `1px solid ${accent}55`,
        borderRadius: 20,
        padding: 28,
      }}
    >
      <div style={{ fontSize: 16, fontWeight: 700, color: accent, textTransform: "uppercase" }}>
        {item.label}
      </div>
      {item.value ? (
        <div style={{ fontSize: 34, fontWeight: 800, color: "#ffffff", marginTop: 8 }}>
          {item.value}
        </div>
      ) : null}
      {item.detail ? (
        <div style={{ fontSize: 20, color: "#cbd5e1", marginTop: 10, lineHeight: 1.4 }}>
          {item.detail}
        </div>
      ) : null}
    </div>
  );
};

export const DiagramFlowTemplate: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const nodes = spec.items.length
    ? spec.items.slice(0, 4)
    : [
        { label: "Stage 1", value: "Input", detail: "Initial trigger" },
        { label: "Stage 2", value: "Process", detail: "Core transformation" },
        { label: "Stage 3", value: "Outcome", detail: "Observable effect" },
      ];
  return (
    <div style={{ padding: "80px 96px", display: "flex", flexDirection: "column", gap: 52 }}>
      <HeaderBlock
        headline={spec.headline}
        subheadline={spec.subheadline}
        accentColor={spec.secondaryColor}
      />
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 20 }}>
        {nodes.map((node, idx) => (
          <React.Fragment key={idx}>
            <KineticCard
              item={node}
              delay={10 + idx * 14}
              accent={idx % 2 === 0 ? spec.accentColor : spec.secondaryColor}
            />
            {idx < nodes.length - 1 ? (
              <div
                style={{
                  fontSize: 40,
                  fontWeight: 900,
                  color: spec.secondaryColor,
                  flexShrink: 0,
                }}
              >
                -&gt;
              </div>
            ) : null}
          </React.Fragment>
        ))}
      </div>
    </div>
  );
};

export const DataChartTemplate: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const bars = spec.items.length
    ? spec.items.slice(0, 5)
    : [
        { label: "Metric A", value: "72%", numericValue: 72, detail: "" },
        { label: "Metric B", value: "91%", numericValue: 91, detail: "" },
        { label: "Metric C", value: "54%", numericValue: 54, detail: "" },
      ];
  const maxVal = Math.max(1, ...bars.map((b) => b.numericValue ?? 65));
  return (
    <div style={{ padding: "76px 96px", display: "flex", flexDirection: "column", gap: 38 }}>
      <HeaderBlock
        headline={spec.headline}
        subheadline={spec.subheadline}
        accentColor={spec.accentColor}
      />
      <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
        {bars.map((bar, idx) => (
          <AnimatedBarRow
            key={idx}
            label={bar.label}
            valueText={bar.value || String(bar.numericValue ?? 50)}
            ratio={(bar.numericValue ?? 50 + idx * 12) / maxVal}
            delay={12 + idx * 8}
            color={idx % 2 === 0 ? spec.accentColor : spec.secondaryColor}
          />
        ))}
      </div>
    </div>
  );
};

const AnimatedBarRow: React.FC<{
  label: string;
  valueText: string;
  ratio: number;
  delay: number;
  color: string;
}> = ({ label, valueText, ratio, delay, color }) => {
  const enter = useEntrance(delay);
  const pct = Math.max(8, Math.min(100, Math.round(ratio * 100 * enter)));
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 22, color: "#e2e8f0" }}>
        <span style={{ fontWeight: 700 }}>{label}</span>
        <span style={{ color, fontWeight: 800 }}>{valueText}</span>
      </div>
      <div style={{ height: 22, borderRadius: 99, backgroundColor: "rgba(30, 41, 59, 0.85)", overflow: "hidden" }}>
        <div style={{ width: `${pct}%`, height: "100%", borderRadius: 99, backgroundColor: color }} />
      </div>
    </div>
  );
};

export const TimelineTemplate: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const milestones = spec.items.length
    ? spec.items.slice(0, 4)
    : [
        { label: "Phase 1", value: "Origin", detail: "Early discovery" },
        { label: "Phase 2", value: "Breakthrough", detail: "Key milestone" },
        { label: "Phase 3", value: "Today", detail: "Modern impact" },
      ];
  return (
    <div style={{ padding: "80px 96px", display: "flex", flexDirection: "column", gap: 48 }}>
      <HeaderBlock
        headline={spec.headline}
        subheadline={spec.subheadline}
        accentColor={spec.secondaryColor}
      />
      <div style={{ position: "relative", paddingTop: 28 }}>
        <div
          style={{
            position: "absolute",
            top: 40,
            left: 0,
            right: 0,
            height: 4,
            backgroundColor: `${spec.accentColor}66`,
          }}
        />
        <div style={{ display: "grid", gridTemplateColumns: `repeat(${milestones.length}, 1fr)`, gap: 20 }}>
          {milestones.map((m, idx) => (
            <div key={idx} style={{ paddingTop: 32 }}>
              <KineticCard item={m} delay={10 + idx * 12} accent={spec.secondaryColor} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const MapSpotlightTemplate: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const frame = useCurrentFrame();
  const pulse = 1 + Math.sin(frame * 0.14) * 0.08;
  const spots = spec.items.length
    ? spec.items.slice(0, 3)
    : [{ label: "Primary Region", value: "Active Focus", detail: spec.subheadline }];

  return (
    <div style={{ padding: "76px 96px", display: "flex", flexDirection: "column", gap: 36 }}>
      <HeaderBlock
        headline={spec.headline}
        subheadline={spec.subheadline}
        accentColor={spec.secondaryColor}
      />
      <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: 36, alignItems: "center" }}>
        <div
          style={{
            height: 420,
            borderRadius: 24,
            border: `1px solid ${spec.secondaryColor}55`,
            backgroundColor: "rgba(15, 23, 42, 0.7)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            position: "relative",
          }}
        >
          <div
            style={{
              width: 220,
              height: 220,
              borderRadius: "50%",
              border: `2px solid ${spec.secondaryColor}`,
              transform: `scale(${pulse})`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              boxShadow: `0 0 48px ${spec.secondaryColor}44`,
            }}
          >
            <div
              style={{
                width: 24,
                height: 24,
                borderRadius: "50%",
                backgroundColor: spec.accentColor,
              }}
            />
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          {spots.map((s, idx) => (
            <KineticCard key={idx} item={s} delay={12 + idx * 10} accent={spec.secondaryColor} />
          ))}
        </div>
      </div>
    </div>
  );
};

export const UiDemoTemplate: React.FC<{ spec: RemotionSceneSpec }> = ({ spec }) => {
  const lines = spec.items.length
    ? spec.items.slice(0, 4)
    : [
        { label: "STEP 01", value: "Initialize Pipeline", detail: "Validated configuration active" },
        { label: "STEP 02", value: "Run Deterministic Build", detail: "Zero silent errors" },
      ];
  return (
    <div style={{ padding: "76px 96px", display: "flex", flexDirection: "column", gap: 32 }}>
      <HeaderBlock
        headline={spec.headline}
        subheadline={spec.subheadline}
        accentColor={spec.accentColor}
      />
      <div
        style={{
          borderRadius: 20,
          border: `1px solid ${spec.accentColor}55`,
          backgroundColor: "rgba(15, 23, 42, 0.9)",
          padding: 32,
          display: "flex",
          flexDirection: "column",
          gap: 18,
          fontFamily: "monospace",
        }}
      >
        {lines.map((line, idx) => (
          <KineticCard key={idx} item={line} delay={8 + idx * 8} accent={spec.secondaryColor} />
        ))}
      </div>
    </div>
  );
};
