"use client";

import Link from "next/link";
import { Activity, CheckCircle2, Loader2, Play, XCircle } from "lucide-react";
import { resolveBackendUrl } from "@/lib/api";
import type { AutopilotStatusResponse } from "@/types/studio";

export const AUTO_MODE_STAGES: {
  step: string;
  doneKey: string;
  shortLabel: string;
  fullLabel: string;
}[] = [
  {
    step: "analyzing_youtube_trends",
    doneKey: "youtube_trend_strategy",
    shortLabel: "1. Trends",
    fullLabel: "Analyzing YouTube Trends",
  },
  {
    step: "research",
    doneKey: "research",
    shortLabel: "2. Research",
    fullLabel: "Deep Research",
  },
  {
    step: "script",
    doneKey: "script",
    shortLabel: "3. Script",
    fullLabel: "Writing Script",
  },
  {
    step: "voice_and_alignment",
    doneKey: "voice_and_alignment",
    shortLabel: "4. Voice",
    fullLabel: "Gemini Voice & Alignment",
  },
  {
    step: "storyboard",
    doneKey: "storyboard",
    shortLabel: "5. Storyboard",
    fullLabel: "Storyboard Planning",
  },
  {
    step: "visual_assets",
    doneKey: "visual_assets",
    shortLabel: "6. Visuals",
    fullLabel: "Generating Visuals & Motion",
  },
  {
    step: "rendering",
    doneKey: "rendering",
    shortLabel: "7. Render",
    fullLabel: "Composing Final Video",
  },
  {
    step: "metadata",
    doneKey: "metadata",
    shortLabel: "8. SEO",
    fullLabel: "Packaging SEO & Thumbnail",
  },
];

function computeFallbackProgress(autopilot: AutopilotStatusResponse): number {
  if (typeof autopilot.progress_pct === "number" && autopilot.progress_pct > 0) {
    return Math.min(100, Math.max(0, autopilot.progress_pct));
  }
  if (autopilot.status === "completed") return 100;
  return Math.min(
    98,
    Math.round((autopilot.completed_steps.length / AUTO_MODE_STAGES.length) * 100)
  );
}

export function AutoModeStageTracker({
  autopilot,
  projectTitle,
  projectHref,
  compact = false,
  onResume,
  resuming = false,
}: {
  autopilot: AutopilotStatusResponse;
  projectTitle?: string;
  projectHref?: string;
  compact?: boolean;
  onResume?: () => void;
  resuming?: boolean;
}) {
  const pct = computeFallbackProgress(autopilot);
  const doneSet = new Set(autopilot.completed_steps);
  const activeMeta = AUTO_MODE_STAGES.find((s) => s.step === autopilot.current_step);
  const stageLabel =
    autopilot.stage_label ||
    activeMeta?.fullLabel ||
    autopilot.current_step.replaceAll("_", " ");

  const accentBorder =
    autopilot.status === "failed"
      ? "border-rose-500/45"
      : autopilot.status === "completed"
        ? "border-emerald-500/40"
        : "border-primary/40";

  return (
    <div className={`glass-surface ${accentBorder} p-5 space-y-3.5 text-xs`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div
            className={`h-9 w-9 rounded-2xl flex items-center justify-center shrink-0 border ${
              autopilot.status === "failed"
                ? "bg-rose-500/15 border-rose-500/35 text-rose-400"
                : autopilot.status === "completed"
                  ? "bg-emerald-500/15 border-emerald-500/35 text-emerald-400"
                  : "bg-primary/15 border-primary/35 text-primary"
            }`}
          >
            {autopilot.status === "running" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : autopilot.status === "completed" ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : autopilot.status === "failed" ? (
              <XCircle className="h-4 w-4" />
            ) : (
              <Activity className="h-4 w-4" />
            )}
          </div>
          <div className="min-w-0">
            <div className="font-bricolage text-sm font-semibold text-foreground truncate">
              {projectTitle ? `${projectTitle} · ` : ""}
              Auto Mode Worker ({autopilot.status}) · {stageLabel}
            </div>
            {autopilot.detail ? (
              <div className="text-[11px] text-muted-foreground mt-0.5 truncate">
                {autopilot.detail}
              </div>
            ) : null}
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span className="rounded-full bg-card border border-border px-3 py-1 text-[11px] font-semibold text-[#fe6e58]">
            {pct}%
          </span>
          {autopilot.status === "failed" && onResume ? (
            <button
              type="button"
              disabled={resuming}
              onClick={onResume}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#fe6e58] hover:bg-[#f45b43] disabled:opacity-50 px-3.5 py-1 text-[11px] font-semibold text-white shadow-sm transition"
            >
              {resuming ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
              Resume {activeMeta ? activeMeta.shortLabel : "Auto Mode"}
            </button>
          ) : null}
          {projectHref ? (
            <Link
              href={projectHref}
              className="rounded-full border border-white/60 dark:border-white/15 bg-white/60 dark:bg-white/5 hover:bg-white/90 dark:hover:bg-white/10 px-3 py-1 text-[11px] font-medium text-foreground transition"
            >
              Open Workspace
            </Link>
          ) : null}
          {autopilot.export_url ? (
            <a
              href={resolveBackendUrl(autopilot.export_url)}
              className="rounded-full bg-emerald-500 hover:bg-emerald-400 px-3.5 py-1 font-semibold text-white shadow-md shadow-emerald-500/25 transition"
            >
              Download Final MP4
            </a>
          ) : null}
        </div>
      </div>

      {/* Liquid Glass Progress Track */}
      <div className="h-2.5 w-full rounded-full bg-black/5 dark:bg-white/10 overflow-hidden border border-black/5 dark:border-white/10 p-0.5">
        <div
          className={`h-full rounded-full transition-all duration-500 ${
            autopilot.status === "failed"
              ? "bg-rose-500"
              : autopilot.status === "completed"
                ? "bg-emerald-500"
                : "bg-gradient-to-r from-primary to-amber-400 shadow-[0_0_12px_hsl(var(--primary)/0.65)]"
          }`}
          style={{ width: `${pct}%` }}
        />
      </div>

      {/* 8-Stage Pill Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
        {AUTO_MODE_STAGES.map((stage) => {
          const isDone = doneSet.has(stage.doneKey) || autopilot.status === "completed";
          const isCurrent =
            !isDone && autopilot.current_step === stage.step && autopilot.status === "running";
          const isFailed =
            !isDone && autopilot.current_step === stage.step && autopilot.status === "failed";

          const pillClass = isDone
            ? "border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
            : isCurrent
              ? "border-primary/50 bg-primary/15 text-foreground font-semibold shadow-[0_4px_16px_-4px_hsl(var(--primary)/0.45)]"
              : isFailed
                ? "border-rose-500/45 bg-rose-500/15 text-rose-600 dark:text-rose-300"
                : "border-black/5 dark:border-white/10 bg-white/40 dark:bg-white/5 text-muted-foreground";

          return (
            <div
              key={stage.step}
              className={`rounded-xl border px-2.5 py-2 text-[11px] flex items-center gap-1.5 truncate transition ${pillClass}`}
              title={stage.fullLabel}
            >
              {isDone ? (
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500 dark:text-emerald-400 shrink-0" />
              ) : isCurrent ? (
                <Loader2 className="h-3.5 w-3.5 text-primary animate-spin shrink-0" />
              ) : isFailed ? (
                <XCircle className="h-3.5 w-3.5 text-rose-500 shrink-0" />
              ) : (
                <span className="h-1.5 w-1.5 rounded-full bg-current opacity-40 shrink-0" />
              )}
              <span className="truncate">{stage.shortLabel}</span>
            </div>
          );
        })}
      </div>

      {!compact && autopilot.trend_plan ? (
        <div className="text-[11px] text-muted-foreground glass-subtle px-3.5 py-2">
          <span className="font-semibold text-foreground">Trend Hook:</span>{" "}
          {autopilot.trend_plan.viral_hook_angle} ·{" "}
          <span className="font-semibold text-foreground">Visual Mix:</span>{" "}
          {autopilot.trend_plan.visual_direction}
        </div>
      ) : null}

      {!compact && autopilot.recent_logs && autopilot.recent_logs.length > 0 ? (
        <div className="rounded-xl border border-black/5 dark:border-white/10 bg-black/5 dark:bg-black/25 px-3.5 py-2.5 space-y-1 font-mono text-[11px] text-muted-foreground">
          {autopilot.recent_logs.slice(-4).map((line, i) => (
            <div key={`${i}-${line}`} className="truncate">
              {line}
            </div>
          ))}
        </div>
      ) : null}

      {autopilot.error_message ? (
        <div className="text-rose-500 dark:text-rose-300 font-medium">
          {autopilot.error_message}
        </div>
      ) : null}
    </div>
  );
}
