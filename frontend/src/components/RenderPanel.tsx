"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Film,
  Play,
  RotateCcw,
  Square,
  XCircle,
} from "lucide-react";
import {
  ApiClientError,
  formatDuration,
  resolveBackendUrl,
  studioApi,
} from "@/lib/api";
import { CreativeFeedbackCard } from "@/components/CreativeFeedbackCard";
import { QualityEvaluationCard } from "@/components/QualityEvaluationCard";
import type { ExportItem, RenderJobItem } from "@/types/studio";

export function RenderPanel({ projectId }: { projectId: string }) {
  const [jobs, setJobs] = useState<RenderJobItem[]>([]);
  const [exportsList, setExportsList] = useState<ExportItem[]>([]);
  const [quality, setQuality] = useState<"draft" | "standard" | "high">("standard");
  const [subtitleFormat, setSubtitleFormat] = useState<"ass" | "srt">("ass");
  const [subtitlePos, setSubtitlePos] = useState<"bottom" | "top" | "center">("bottom");
  const [showSpeakerLabels, setShowSpeakerLabels] = useState(true);
  const [normalizeAudio, setNormalizeAudio] = useState(true);
  const [duckMusic, setDuckMusic] = useState(true);
  const [enableTransitions, setEnableTransitions] = useState(true);

  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(
    null
  );
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .listProjectRenders(projectId)
      .then((res) => {
        if (!active) return;
        setJobs(res.jobs);
        setExportsList(res.exports);
      })
      .catch((err) => {
        if (!active) return;
        setError({
          message: err instanceof Error ? err.message : "Failed to load render history.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  // Poll active running/pending job only while active
  const activeJob = jobs.find((j) => j.status === "running" || j.status === "pending");
  useEffect(() => {
    if (!activeJob) return;
    const timer = setInterval(() => {
      studioApi
        .listProjectRenders(projectId)
        .then((res) => {
          setJobs(res.jobs);
          setExportsList(res.exports);
        })
        .catch(() => {});
    }, 5000);
    return () => clearInterval(timer);
  }, [activeJob, projectId]);

  const handleStartRender = async (previewOnly = false) => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const job = await studioApi.startRender(projectId, {
        quality: previewOnly ? "draft" : quality,
        preview_only: previewOnly,
        enable_transitions: enableTransitions,
        normalize_audio: normalizeAudio,
        duck_background_music: duckMusic,
        subtitle_config: {
          enabled: true,
          format: subtitleFormat,
          position: subtitlePos,
          show_speaker_labels: showSpeakerLabels,
          use_speaker_colors: true,
        },
      });
      setJobs((prev) => [job, ...prev]);
      setNotice(
        previewOnly
          ? "Fast 720p draft preview render started."
          : "Full final render job started."
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleCancel = async (jobId: string) => {
    try {
      const updated = await studioApi.cancelRenderJob(jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    }
  };

  const handleResume = async (jobId: string) => {
    setWorking(true);
    setError(null);
    try {
      const updated = await studioApi.resumeRenderJob(jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
      setNotice("Resuming render from saved intermediate scenes.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setWorking(false);
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {/* Render Controls */}
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Film className="h-4 w-4 text-indigo-400" />
              FFmpeg Video Composition &amp; QA
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Compose scene clips, multi-speaker audio, speaker-colored subtitles, and
              automated QA checks.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={working || Boolean(activeJob)}
              onClick={() => void handleStartRender(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 hover:bg-cyan-500/20 disabled:opacity-50 px-3 py-2 text-xs font-medium text-cyan-200"
            >
              <Play className="h-3.5 w-3.5" />
              Draft Preview
            </button>
            <button
              type="button"
              disabled={working || Boolean(activeJob)}
              onClick={() => void handleStartRender(false)}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-xs font-medium text-white"
            >
              <Play className="h-3.5 w-3.5" />
              {activeJob ? "Rendering in Progress..." : "Render Full Video"}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Quality</label>
            <select
              value={quality}
              onChange={(e) =>
                setQuality(e.target.value as "draft" | "standard" | "high")
              }
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-white"
            >
              <option value="draft">Draft (Fast)</option>
              <option value="standard">Standard (YouTube 1080p)</option>
              <option value="high">High Bitrate</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] text-slate-400 mb-1">
              Subtitle Format
            </label>
            <select
              value={subtitleFormat}
              onChange={(e) => setSubtitleFormat(e.target.value as "ass" | "srt")}
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-white"
            >
              <option value="ass">ASS (Speaker Colors)</option>
              <option value="srt">SRT (Standard)</option>
            </select>
          </div>

          <div>
            <label className="block text-[11px] text-slate-400 mb-1">
              Subtitle Position
            </label>
            <select
              value={subtitlePos}
              onChange={(e) =>
                setSubtitlePos(e.target.value as "bottom" | "top" | "center")
              }
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-white"
            >
              <option value="bottom">Bottom</option>
              <option value="center">Center</option>
              <option value="top">Top</option>
            </select>
          </div>

          <div className="flex flex-col justify-end gap-1.5 text-slate-300">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={showSpeakerLabels}
                onChange={(e) => setShowSpeakerLabels(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900"
              />
              Speaker labels
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={normalizeAudio}
                onChange={(e) => setNormalizeAudio(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900"
              />
              Audio loudnorm
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={duckMusic}
                onChange={(e) => setDuckMusic(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900"
              />
              Duck music
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={enableTransitions}
                onChange={(e) => setEnableTransitions(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900"
              />
              Scene xfade transitions
            </label>
          </div>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 flex items-start gap-3 text-sm text-rose-200"
        >
          <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
          <div>
            <div className="font-medium">{error.message}</div>
            {error.hint ? (
              <div className="text-xs text-rose-300/80 mt-0.5">{error.hint}</div>
            ) : null}
          </div>
        </div>
      ) : null}

      {notice ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">
          {notice}
        </div>
      ) : null}

      {/* Render Jobs */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-white">
          Render Jobs ({jobs.length})
        </h3>
        {jobs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-700 bg-[#0d121d]/50 p-8 text-center text-xs text-slate-400">
            No renders started yet. Click <strong>Render Full Video</strong> above.
          </div>
        ) : (
          <div className="space-y-3">
            {jobs.map((job) => (
              <div
                key={job.id}
                className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-3">
                    <span className="font-semibold text-white uppercase">
                      {job.status}
                    </span>
                    <span className="text-slate-400">
                      Stage: <strong className="text-slate-200">{job.current_stage}</strong>
                    </span>
                    <span className="text-slate-400">
                      {job.resolution} · {job.fps}fps · {job.quality}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {(job.status === "running" || job.status === "pending") ? (
                      <button
                        type="button"
                        onClick={() => void handleCancel(job.id)}
                        className="inline-flex items-center gap-1 rounded border border-rose-500/40 px-2.5 py-1 text-rose-200 hover:bg-rose-500/15"
                      >
                        <Square className="h-3 w-3" />
                        Cancel
                      </button>
                    ) : null}
                    {(job.status === "failed" || job.status === "cancelled") ? (
                      <button
                        type="button"
                        onClick={() => void handleResume(job.id)}
                        className="inline-flex items-center gap-1 rounded border border-indigo-500/40 bg-indigo-500/15 px-2.5 py-1 text-indigo-200 hover:bg-indigo-500/25"
                      >
                        <RotateCcw className="h-3 w-3" />
                        Resume
                      </button>
                    ) : null}
                  </div>
                </div>

                {/* Progress Bar */}
                <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-indigo-500 transition-all"
                    style={{ width: `${job.progress}%` }}
                  />
                </div>

                {job.error_message ? (
                  <div className="text-rose-300 bg-rose-950/30 border border-rose-500/30 rounded px-3 py-1.5">
                    {job.error_message}
                  </div>
                ) : null}

                {job.logs.length > 0 ? (
                  <div className="rounded bg-[#07090f] p-2.5 font-mono text-[11px] text-slate-400 max-h-28 overflow-y-auto space-y-0.5">
                    {job.logs.map((line, i) => (
                      <div key={i}>{line}</div>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Completed Exports & QA */}
      {exportsList.length > 0 ? (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-white">
            Rendered Exports ({exportsList.length})
          </h3>
          {exportsList.map((exp) => (
            <div
              key={exp.id}
              className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-3">
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-medium ${
                      exp.qa_passed
                        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                        : "border-rose-500/30 bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    {exp.qa_passed ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5" />
                    )}
                    {exp.qa_passed ? "QA Passed" : "QA Failed"}
                  </span>
                  <span className="text-slate-300">
                    {exp.is_preview || exp.export_type === "preview_draft" ? (
                      <span className="mr-2 rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 text-[10px] font-medium text-cyan-200">
                        Draft Preview
                      </span>
                    ) : null}
                    {exp.resolution} ({exp.aspect_ratio}) ·{" "}
                    {formatDuration(Math.round(exp.duration_seconds))}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={resolveBackendUrl(exp.file_url)}
                    className="inline-flex items-center gap-1 rounded bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-white font-medium"
                  >
                    <Download className="h-3.5 w-3.5" />
                    MP4
                  </a>
                  {exp.subtitle_srt_url ? (
                    <a
                      href={resolveBackendUrl(exp.subtitle_srt_url)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1.5 text-slate-200 hover:bg-slate-800"
                    >
                      SRT
                    </a>
                  ) : null}
                  {exp.subtitle_ass_url ? (
                    <a
                      href={resolveBackendUrl(exp.subtitle_ass_url)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1.5 text-slate-200 hover:bg-slate-800"
                    >
                      ASS
                    </a>
                  ) : null}
                </div>
              </div>

              <video
                controls
                src={resolveBackendUrl(exp.file_url)}
                className="w-full max-h-80 rounded-lg bg-black"
              />

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 text-[11px]">
                {exp.qa_checks.map((chk) => (
                  <div
                    key={chk.name}
                    className={`rounded-lg border px-2.5 py-1.5 ${
                      chk.passed
                        ? "border-emerald-500/20 bg-emerald-950/15 text-emerald-300"
                        : "border-rose-500/30 bg-rose-950/25 text-rose-300"
                    }`}
                  >
                    <div className="font-semibold">{chk.name}</div>
                    <div className="opacity-80 truncate">{chk.detail}</div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : null}

      <QualityEvaluationCard projectId={projectId} />
      {exportsList.length > 0 ? <CreativeFeedbackCard projectId={projectId} /> : null}
    </div>
  );
}
