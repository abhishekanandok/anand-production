"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  CloudOff,
  Gauge,
  OctagonX,
  Hand,
  Loader2,
  RotateCw,
  ShieldAlert,
  Shuffle,
  Timer,
  XCircle,
} from "lucide-react";
import type { AutopilotSceneProgress, AutopilotStatusResponse, ProductionEvent } from "@/types/studio";
import { PIPELINE_STEPS } from "./editorUtils";

const EVENT_STYLE: Record<string, { icon: React.ReactNode; cls: string; verb: string }> = {
  retry: { icon: <RotateCw className="h-3.5 w-3.5" />, cls: "text-amber-400", verb: "Retrying" },
  fallback: { icon: <Shuffle className="h-3.5 w-3.5" />, cls: "text-sky-400", verb: "Switched model" },
  pacing: { icon: <Timer className="h-3.5 w-3.5" />, cls: "text-slate-400", verb: "Pacing" },
  refused: { icon: <ShieldAlert className="h-3.5 w-3.5" />, cls: "text-rose-400", verb: "Content refused" },
  unavailable: { icon: <CloudOff className="h-3.5 w-3.5" />, cls: "text-rose-400", verb: "Model unavailable" },
  recovered: { icon: <CheckCircle2 className="h-3.5 w-3.5" />, cls: "text-emerald-400", verb: "Recovered" },
  skipped: { icon: <Shuffle className="h-3.5 w-3.5" />, cls: "text-slate-400", verb: "Skipping out-of-quota model" },
  exhausted: { icon: <Gauge className="h-3.5 w-3.5" />, cls: "text-amber-400", verb: "Daily quota used up" },
  rate_limited: { icon: <Timer className="h-3.5 w-3.5" />, cls: "text-amber-400", verb: "Per-minute limit hit" },
};

function waitLabel(seconds: number): string {
  if (seconds >= 3600) return `back in ${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
  if (seconds >= 120) return `back in ${Math.round(seconds / 60)}m`;
  return `wait ${seconds}s`;
}

function clock(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ""
    : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
}

export function EventRow({ ev }: { ev: ProductionEvent }) {
  const st = EVENT_STYLE[ev.kind] ?? EVENT_STYLE.pacing;
  return (
    <li className="flex gap-2 animate-slide-in">
      <span className={`mt-0.5 shrink-0 ${st.cls}`}>{st.icon}</span>
      <div className="min-w-0 text-[11px] leading-snug">
        <div className="text-slate-200">
          <span className={`font-semibold ${st.cls}`}>{st.verb}</span> {ev.label}
          {ev.delay_seconds ? <span className="text-slate-500"> · {waitLabel(ev.delay_seconds)}</span> : null}
        </div>
        <div className="text-slate-500 truncate" title={ev.detail}>
          <span className="font-mono">{ev.model}</span> · {ev.detail}
        </div>
      </div>
      <span className="ml-auto shrink-0 font-mono text-[9.5px] text-slate-600">{clock(ev.at)}</span>
    </li>
  );
}

export function StagesPanel({
  status,
  shots,
}: {
  status: AutopilotStatusResponse | null;
  shots: AutopilotSceneProgress[];
}) {
  const running = status?.status === "running" || status?.status === "queued";
  const awaiting = status?.status === "awaiting_review";
  const completed = new Set(status?.completed_steps ?? []);
  const failedRun = status?.status === "failed";
  const stoppedRun = status?.status === "stopped";
  const ready = shots.filter((s) => s.stage === "ready").length;
  return (
    <ol className="space-y-1" aria-label="Pipeline stages">
      {PIPELINE_STEPS.map((step) => {
        const reviewHere = awaiting && step.id === "storyboard";
        const done = completed.has(step.id) && !reviewHere;
        const current = status?.current_step === step.id && (running || failedRun || stoppedRun);
        const stoppedHere = current && stoppedRun;
        const failedHere = current && failedRun;
        return (
          <li
            key={step.id}
            className={`relative overflow-hidden rounded-lg px-2.5 py-2 transition-colors ${
              current ? (failedHere ? "bg-rose-500/10" : stoppedHere ? "bg-white/[0.04]" : "bg-[#fe6e58]/10") : ""
            }`}
          >
            <div className="flex items-center gap-2">
              {reviewHere ? (
                <Hand className="h-4 w-4 text-amber-300 animate-pulse" />
              ) : done ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400 animate-pop-in" />
              ) : stoppedHere ? (
                <OctagonX className="h-4 w-4 text-slate-300" />
              ) : failedHere ? (
                <XCircle className="h-4 w-4 text-rose-400" />
              ) : current ? (
                <Loader2 className="h-4 w-4 animate-spin text-[#fe6e58]" />
              ) : (
                <Circle className="h-4 w-4 text-slate-600" />
              )}
              <span className={`text-xs ${reviewHere ? "text-amber-200 font-semibold" : current ? "text-white font-semibold" : done ? "text-slate-300" : "text-slate-500"}`}>
                {step.label}
                {reviewHere ? " · waiting for you" : ""}
              </span>
              {step.id === "visual_assets" && shots.length > 0 && (current || done) ? (
                <span className="ml-auto font-mono text-[10px] text-slate-400 tabular-nums">
                  {ready}/{shots.length}
                </span>
              ) : null}
            </div>
            {stoppedHere ? (
              <p className="mt-1 pl-6 text-[10.5px] text-slate-400">Stopped here by you. Resume continues from this step.</p>
            ) : null}
            {current && !failedHere && !stoppedHere ? (
              <>
                <p className="mt-1 pl-6 text-[10.5px] text-slate-400 line-clamp-2">{status?.detail || step.hint}</p>
                <div className="mt-1.5 ml-6 h-1 rounded-full bg-white/10 overflow-hidden">
                  {step.id === "visual_assets" && shots.length > 0 ? (
                    <div className="h-full bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] transition-all duration-700" style={{ width: `${(ready / shots.length) * 100}%` }} />
                  ) : (
                    <div className="h-full w-full bg-working-stripes" />
                  )}
                </div>
              </>
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}

type FeedTab = "all" | "issues" | "log";

export function ActivityPanel({ status }: { status: AutopilotStatusResponse | null }) {
  const [tab, setTab] = useState<FeedTab>("all");
  const logRef = useRef<HTMLDivElement | null>(null);
  const events = [...(status?.events ?? [])].reverse();
  const issues = events.filter((e) => e.kind !== "pacing" && e.kind !== "recovered");
  const logs = useMemo(() => status?.recent_logs ?? [], [status?.recent_logs]);
  const warnings = status?.warnings ?? [];

  useEffect(() => {
    const el = logRef.current;
    if (el && tab === "log") el.scrollTop = el.scrollHeight;
  }, [logs, tab]);

  const tabBtn = (id: FeedTab, label: string, count?: number) => (
    <button
      type="button"
      role="tab"
      aria-selected={tab === id}
      onClick={() => setTab(id)}
      className={`h-7 rounded-md px-2 text-[11px] transition ${tab === id ? "bg-white/10 text-white font-semibold" : "text-slate-400 hover:text-white"}`}
    >
      {label}
      {count ? <span className="ml-1 rounded bg-white/10 px-1 tabular-nums">{count}</span> : null}
    </button>
  );

  return (
    <div className="flex flex-col min-h-0 h-full">
      <div className="flex items-center gap-1" role="tablist" aria-label="Activity">
        {tabBtn("all", "Activity")}
        {tabBtn("issues", "Retries & fallbacks", issues.length)}
        {tabBtn("log", "Log")}
      </div>
      {warnings.length > 0 ? (
        <ul className="mt-2 space-y-1 text-[11px] text-amber-300">
          {warnings.map((w) => (
            <li key={w} className="flex gap-1.5">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-px" />
              {w}
            </li>
          ))}
        </ul>
      ) : null}
      <div ref={logRef} className="mt-2 flex-1 min-h-0 overflow-y-auto scrollbar-thin pr-1" aria-live="polite">
        {tab === "log" ? (
          logs.length === 0 ? (
            <p className="text-[11px] text-slate-500">Nothing yet.</p>
          ) : (
            <div className="space-y-0.5 font-mono text-[10.5px] text-slate-400">
              {logs.map((l, i) => (
                <p key={`${i}-${l}`}>{l}</p>
              ))}
            </div>
          )
        ) : tab === "issues" ? (
          issues.length === 0 ? (
            <p className="text-[11px] text-slate-500">No retries or fallbacks. Every call succeeded first time.</p>
          ) : (
            <ul className="space-y-2">
              {issues.map((ev, i) => (
                <EventRow key={`${ev.at}-${i}`} ev={ev} />
              ))}
            </ul>
          )
        ) : events.length === 0 && logs.length === 0 ? (
          <p className="text-[11px] text-slate-500">Activity appears here once production starts.</p>
        ) : (
          <ul className="space-y-2">
            {events.slice(0, 40).map((ev, i) => (
              <EventRow key={`${ev.at}-${i}`} ev={ev} />
            ))}
            {[...logs].reverse().slice(0, 30).map((l, i) => (
              <li key={`log-${i}-${l}`} className="text-[11px] text-slate-400 flex gap-2 animate-slide-in">
                <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-600" />
                <span className="min-w-0">{l}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
