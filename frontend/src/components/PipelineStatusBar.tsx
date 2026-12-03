"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  FileCode2,
  PlayCircle,
  RefreshCw,
} from "lucide-react";
import { formatUsd, studioApi } from "@/lib/api";
import type { ArtifactContent, PipelineStatusResponse } from "@/types/studio";

export function PipelineStatusBar({
  projectId,
  refreshTrigger = 0,
  onResumeAutopilot,
}: {
  projectId: string;
  refreshTrigger?: string | number;
  onResumeAutopilot?: () => void;
}) {
  const [pipeline, setPipeline] = useState<PipelineStatusResponse | null>(null);
  const [showArtifacts, setShowArtifacts] = useState(false);
  const [selectedArtifact, setSelectedArtifact] = useState<ArtifactContent | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    studioApi
      .getPipelineStatus(projectId)
      .then((res) => {
        if (active) setPipeline(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [projectId, refreshTrigger]);

  const handleRefresh = async () => {
    setBusy(true);
    try {
      const res = await studioApi.getPipelineStatus(projectId);
      setPipeline(res);
    } catch {
      // keep existing state on transient read failure
    } finally {
      setBusy(false);
    }
  };

  const handleResume = async () => {
    setBusy(true);
    try {
      const res = await studioApi.resumePipeline(projectId, {});
      setPipeline(res);
      onResumeAutopilot?.();
    } finally {
      setBusy(false);
    }
  };

  const handleInspectArtifact = async (name: string) => {
    try {
      const data = await studioApi.getArtifactContent(projectId, name);
      setSelectedArtifact(data);
    } catch {
      setSelectedArtifact(null);
    }
  };

  if (!pipeline) return null;

  return (
    <div className="glass-surface p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-bricolage font-semibold text-foreground">Pipeline</span>
          <span className="rounded-full border border-primary/35 bg-primary/12 px-2.5 py-0.5 text-[11px] font-medium text-primary">
            {pipeline.production_mode.replaceAll("_", " ")}
          </span>
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
              pipeline.overall_status === "failed"
                ? "border-rose-500/40 bg-rose-500/15 text-rose-600 dark:text-rose-300"
                : pipeline.overall_status === "completed"
                  ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                  : "border-border bg-muted/60 text-muted-foreground"
            }`}
          >
            {pipeline.overall_status} • next: {pipeline.current_stage}
          </span>
          {pipeline.max_budget_usd !== null ? (
            <span className="text-[11px] text-muted-foreground">
              Budget: {formatUsd(pipeline.spent_usd)} / {formatUsd(pipeline.max_budget_usd)}
            </span>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          {pipeline.failed_stage ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleResume()}
              className="inline-flex items-center gap-1 rounded-full bg-[#fe6e58] hover:bg-[#f45b43] px-3 py-1 text-[11px] font-semibold text-white shadow-sm transition"
            >
              <PlayCircle className="h-3.5 w-3.5" />
              Resume Pipeline
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => setShowArtifacts((v) => !v)}
            className="inline-flex items-center gap-1 rounded-full border border-border bg-card/70 px-2.5 py-1 text-[11px] text-foreground hover:border-primary/40 transition"
          >
            <FileCode2 className="h-3.5 w-3.5" />
            Artifacts ({pipeline.artifacts.length})
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleRefresh()}
            className="inline-flex items-center gap-1 rounded-full border border-border bg-card/70 px-2 py-1 text-[11px] text-foreground hover:border-primary/40 transition"
            aria-label="Refresh pipeline status"
          >
            <RefreshCw className="h-3 w-3" />
          </button>
        </div>
      </div>

      {/* Stage progress pills */}
      <div className="flex flex-wrap gap-1.5">
        {pipeline.stages_order.map((st) => {
          const rec = pipeline.stages[st];
          const status = rec?.status ?? "pending";
          const isCurrent = st === pipeline.current_stage;
          return (
            <span
              key={st}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] ${
                status === "completed"
                  ? "border-emerald-500/35 bg-emerald-500/12 text-emerald-700 dark:text-emerald-300"
                  : status === "failed"
                    ? "border-rose-500/40 bg-rose-500/15 text-rose-600 dark:text-rose-300"
                    : isCurrent
                      ? "border-primary/45 bg-primary/15 text-primary font-medium"
                      : "border-border bg-muted/40 text-muted-foreground"
              }`}
            >
              {status === "completed" ? (
                <CheckCircle2 className="h-3 w-3" />
              ) : status === "failed" ? (
                <AlertTriangle className="h-3 w-3" />
              ) : (
                <Circle className="h-2.5 w-2.5" />
              )}
              {st.replaceAll("_", " ")}
            </span>
          );
        })}
      </div>

      {showArtifacts ? (
        <div className="border-t border-border pt-3 space-y-2">
          <div className="flex flex-wrap gap-1.5">
            {pipeline.artifacts.map((art) => (
              <button
                key={art.name}
                type="button"
                onClick={() => void handleInspectArtifact(art.name)}
                className={`rounded-lg border px-2 py-1 text-[11px] font-mono transition ${
                  selectedArtifact?.name === art.name
                    ? "border-primary/50 bg-primary/12 text-primary"
                    : "border-border bg-muted/50 text-foreground hover:bg-muted"
                }`}
              >
                {art.name} ({art.size_bytes}B)
              </button>
            ))}
          </div>
          {selectedArtifact ? (
            <pre className="max-h-56 overflow-auto rounded-xl border border-border bg-muted/50 p-3 text-[11px] text-foreground font-mono">
              {selectedArtifact.content}
            </pre>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
