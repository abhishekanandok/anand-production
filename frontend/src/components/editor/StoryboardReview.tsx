"use client";

import { useState } from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  Film,
  Loader2,
  MessageSquareWarning,
  Mic2,
  RefreshCw,
  ScrollText,
} from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { AutopilotStatusResponse, SceneItem } from "@/types/studio";
import { timecode } from "./editorUtils";

/**
 * Shown while autopilot waits at the storyboard: the creator checks the facts, spoken lines
 * and shots before anything expensive is generated, then approves or sends feedback.
 */
export function StoryboardReview({
  projectId,
  scenes,
  notes,
  onStatus,
}: {
  projectId: string;
  scenes: SceneItem[];
  notes: string[];
  onStatus: (s: AutopilotStatusResponse) => void;
}) {
  const [feedback, setFeedback] = useState("");
  const [scope, setScope] = useState<"shots" | "facts">("shots");
  const [busy, setBusy] = useState<"approve" | "revise" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const total = scenes.reduce((a, s) => a + (s.duration_seconds || 0), 0);
  const lineCount = scenes.reduce((a, s) => a + (s.spoken_lines?.length ?? 0), 0);

  const send = async (action: "approve" | "revise") => {
    setBusy(action);
    setError(null);
    try {
      const next = await studioApi.reviewStoryboard(projectId, {
        action,
        scope,
        feedback: feedback.trim(),
      });
      setFeedback("");
      onStatus(next);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not send your review.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <section
      aria-label="Review the shot plan"
      className="rounded-2xl border border-amber-400/40 bg-[#14110a] text-slate-300 overflow-hidden animate-fade-in-up"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-amber-400/20 bg-amber-400/[0.06] px-4 py-3">
        <div className="flex gap-3">
          <span className="mt-0.5 h-9 w-9 shrink-0 rounded-xl bg-amber-400/15 text-amber-300 flex items-center justify-center">
            <ClipboardCheck className="h-5 w-5" />
          </span>
          <div>
            <h2 className="font-bricolage text-base font-semibold text-white">Review the shot plan</h2>
            <p className="text-xs text-slate-400 max-w-2xl">
              Production is paused before anything expensive is generated. Check that the facts and
              spoken lines are right and the shots make sense, then approve or tell the studio what to
              change.
            </p>
          </div>
        </div>
        <div className="text-right text-[11px] text-slate-400">
          <div className="text-white font-semibold">{scenes.length} shots · {timecode(total, false)}</div>
          <div>{lineCount} spoken lines</div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_360px]">
        {/* Shot list */}
        <ol className="max-h-[420px] overflow-y-auto scrollbar-thin divide-y divide-white/[0.05]" aria-label="Planned shots">
          {scenes.length === 0 ? (
            <li className="px-4 py-8 text-center text-xs text-slate-500">Loading the shot plan…</li>
          ) : (
            scenes.map((sc, i) => (
              <li key={sc.id} className="px-4 py-3">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="text-sm font-semibold text-white">
                    <span className="mr-2 font-mono text-[11px] text-amber-300">{String(i + 1).padStart(2, "0")}</span>
                    {sc.title}
                  </span>
                  <span className="shrink-0 font-mono text-[10.5px] text-slate-500">
                    {timecode(sc.start_seconds ?? 0, false)} · {sc.duration_seconds.toFixed(1)}s
                  </span>
                </div>
                {sc.spoken_lines && sc.spoken_lines.length > 0 ? (
                  <ul className="mt-1.5 space-y-1">
                    {sc.spoken_lines.map((l) => (
                      <li key={`${sc.id}-${l.dialogue_id}`} className="flex gap-2 text-[12.5px] leading-snug">
                        <Mic2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-300" />
                        <span>
                          <span className="font-semibold text-sky-200">{l.speaker_name}</span>
                          <span className="text-slate-500">{l.on_camera ? " (on camera)" : " (voice-over)"}</span>
                          <span className="text-slate-200">: {l.text}</span>
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-[11.5px] italic text-slate-500">No dialogue: visual beat.</p>
                )}
                {sc.visual_description ? (
                  <p className="mt-1.5 flex gap-2 text-[11.5px] text-slate-400">
                    <Film className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                    <span className="line-clamp-2">{sc.visual_description}</span>
                  </p>
                ) : null}
              </li>
            ))
          )}
        </ol>

        {/* Decision */}
        <div className="border-t xl:border-t-0 xl:border-l border-white/[0.06] p-4 space-y-3">
          <button
            type="button"
            onClick={() => void send("approve")}
            disabled={busy !== null || scenes.length === 0}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-emerald-500 to-emerald-400 h-10 text-sm font-semibold text-black hover:brightness-110 disabled:opacity-50"
          >
            {busy === "approve" ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />}
            Approve &amp; animate
          </button>

          <div className="relative py-1 text-center text-[10.5px] uppercase tracking-[0.16em] text-slate-500">
            <span className="relative z-10 bg-[#14110a] px-2">or request changes</span>
            <span className="absolute inset-x-0 top-1/2 h-px bg-white/[0.07]" />
          </div>

          <label htmlFor="review-feedback" className="sr-only">Feedback</label>
          <textarea
            id="review-feedback"
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
            rows={4}
            placeholder="e.g. The launch year is 2019, not 2017. Open on the product, not the city. Make shot 4 a close-up."
            className="w-full rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-amber-400/60 focus:outline-none resize-y"
          />
          <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="What should change">
            {[
              { v: "shots" as const, label: "Shots only", hint: "Re-plan visuals; keep the words", icon: <Film className="h-4 w-4" /> },
              { v: "facts" as const, label: "Facts & script", hint: "Re-research, rewrite, re-record", icon: <ScrollText className="h-4 w-4" /> },
            ].map((o) => (
              <button
                key={o.v}
                type="button"
                role="radio"
                aria-checked={scope === o.v}
                onClick={() => setScope(o.v)}
                className={`rounded-lg border p-2 text-left transition ${
                  scope === o.v ? "border-amber-400/70 bg-amber-400/10" : "border-white/10 hover:border-white/25"
                }`}
              >
                <span className={scope === o.v ? "text-amber-300" : "text-slate-500"}>{o.icon}</span>
                <span className="mt-1 block text-xs font-semibold text-white">{o.label}</span>
                <span className="block text-[10px] text-slate-500">{o.hint}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => void send("revise")}
            disabled={busy !== null || feedback.trim().length < 3}
            className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-amber-400/50 h-10 text-sm font-semibold text-amber-200 hover:bg-amber-400/10 disabled:opacity-40"
          >
            {busy === "revise" ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            Revise with my feedback
          </button>

          {error ? (
            <p role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-300">{error}</p>
          ) : null}

          {notes.length > 0 ? (
            <div>
              <h3 className="mb-1 flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                <MessageSquareWarning className="h-3 w-3" /> Your earlier feedback (kept)
              </h3>
              <ul className="space-y-1 text-[11.5px] text-slate-400">
                {notes.map((n, i) => (
                  <li key={`${i}-${n}`} className="flex gap-1.5">
                    <span className="font-mono text-slate-600">{i + 1}.</span>
                    {n}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
