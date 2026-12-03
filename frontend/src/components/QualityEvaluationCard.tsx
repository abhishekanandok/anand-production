"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { QualityEvaluation } from "@/types/studio";

export function QualityEvaluationCard({ projectId }: { projectId: string }) {
  const [evals, setEvals] = useState<QualityEvaluation[]>([]);
  const [approveRegen, setApproveRegen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const items = await studioApi.listProjectQualityEvaluations(projectId);
      setEvals(items);
    } catch {
      // ignore if none exist yet
    }
  }, [projectId]);

  useEffect(() => {
    void load();
  }, [load]);

  const latest = evals[0] ?? null;

  const handleEvaluate = async () => {
    setBusy("evaluate");
    setError(null);
    try {
      const res = await studioApi.evaluateProjectQuality(projectId);
      setEvals((prev) => [res, ...prev]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Quality evaluation failed.");
    } finally {
      setBusy(null);
    }
  };

  const handleRegenerate = async () => {
    if (!latest) return;
    setBusy("regen");
    setError(null);
    try {
      const updated = await studioApi.regenerateFlaggedScenes(latest.id, {
        approve_expensive_regeneration: approveRegen,
      });
      setEvals((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Regeneration blocked or failed.");
    } finally {
      setBusy(null);
    }
  };

  const handleApplyFeedback = async () => {
    if (!latest) return;
    setBusy("feedback");
    setError(null);
    try {
      const updated = await studioApi.applyQualityFeedbackToSkills(latest.id);
      setEvals((prev) => prev.map((e) => (e.id === updated.id ? updated : e)));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save skill feedback.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="glass-surface p-5 space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-bricolage text-sm font-bold text-foreground flex items-center gap-2">
            <Award className="h-4 w-4 text-primary" />
            AI Quality Evaluation &amp; Bounded Correction
          </h3>
          <p className="text-[11px] text-muted-foreground">
            Checks visual/character consistency, black frames, subtitles, and sync against
            Creative Direction.
          </p>
        </div>
        <button
          type="button"
          disabled={busy === "evaluate"}
          onClick={() => void handleEvaluate()}
          className="inline-flex items-center gap-1.5 rounded-full bg-primary hover:opacity-95 px-4 py-1.5 font-semibold text-primary-foreground transition disabled:opacity-50"
        >
          {busy === "evaluate" ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Sparkles className="h-3.5 w-3.5" />
          )}
          Run Quality Evaluation
        </button>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-rose-500 dark:text-rose-200">
          {error}
        </div>
      ) : null}

      {latest ? (
        <div className="space-y-3">
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-2">
            {(
              [
                ["Overall", latest.overall_score],
                ["Visual", latest.visual_consistency_score],
                ["Character", latest.character_consistency_score],
                ["Continuity", latest.continuity_score],
                ["Audio Sync", latest.narration_sync_score],
                ["Pacing", latest.pacing_score],
              ] as const
            ).map(([label, score]) => (
              <div key={label} className="glass-subtle p-2.5 text-center">
                <div className="text-[10px] text-muted-foreground">{label}</div>
                <div className="font-bricolage text-sm font-bold text-foreground">
                  {Math.round(score * 100)}%
                </div>
              </div>
            ))}
          </div>

          <div className="text-muted-foreground">
            {latest.passed ? (
              <span className="inline-flex items-center gap-1 text-emerald-500 font-semibold mr-2">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Passed
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-amber-500 font-semibold mr-2">
                <AlertTriangle className="h-3.5 w-3.5" />
                Needs Attention
              </span>
            )}
            {latest.summary}
          </div>

          {latest.flagged_scenes.length > 0 ? (
            <div className="glass-subtle p-3 space-y-2 border-amber-500/35">
              <div className="font-semibold text-amber-500">
                Flagged Scenes ({latest.flagged_scenes.length}) · Retries{" "}
                {latest.regeneration_attempts}/{latest.max_regeneration_attempts}
              </div>
              {latest.flagged_scenes.map((f, i) => (
                <div key={`${f.scene_index}-${i}`} className="text-[11px] text-muted-foreground">
                  Scene #{f.scene_index} [{f.issue_type}]: {f.explanation} →{" "}
                  <span className="text-foreground">{f.recommended_action}</span>
                </div>
              ))}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <label className="inline-flex items-center gap-1.5 text-[11px] text-foreground cursor-pointer">
                  <input
                    type="checkbox"
                    checked={approveRegen}
                    onChange={(e) => setApproveRegen(e.target.checked)}
                  />
                  Approve regeneration budget &amp; retry
                </label>
                <button
                  type="button"
                  disabled={busy === "regen"}
                  onClick={() => void handleRegenerate()}
                  className="inline-flex items-center gap-1 rounded-full bg-amber-500 hover:bg-amber-400 px-3 py-1 font-semibold text-white"
                >
                  <RefreshCw className="h-3 w-3" />
                  Regenerate Flagged Scenes
                </button>
              </div>
            </div>
          ) : null}

          {latest.director_plan_id ? (
            <div className="flex items-center justify-between pt-2 border-t border-black/5 dark:border-white/10">
              <div className="text-[11px] text-muted-foreground">
                {latest.feedback_applied_skill_versions.length > 0
                  ? `Saved to skill version(s): ${latest.feedback_applied_skill_versions
                      .map((v) => `${v.skill_name} v${v.new_version}`)
                      .join(", ")}`
                  : "Record verified learnings into a new immutable skill version."}
              </div>
              <button
                type="button"
                disabled={busy === "feedback"}
                onClick={() => void handleApplyFeedback()}
                className="rounded-full border border-primary/40 bg-primary/10 px-3 py-1 text-[11px] font-semibold text-primary hover:bg-primary hover:text-primary-foreground transition"
              >
                Save Learnings to New Skill Version
              </button>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
