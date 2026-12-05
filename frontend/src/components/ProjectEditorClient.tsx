"use client";
/* eslint-disable @next/next/no-img-element */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  Clock,
  Download,
  Film,
  Hourglass,
  Loader2,
  RefreshCw,
  Scissors,
  Sparkles,
  Square,
  Wallet,
} from "lucide-react";
import { ApiClientError, formatUsd, resolveBackendUrl, soundEffectUrl, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import { CreativeFeedbackCard } from "@/components/CreativeFeedbackCard";
import { ActivityPanel, StagesPanel } from "@/components/editor/EditorActivity";
import { ProjectInspector, ShotInspector } from "@/components/editor/EditorInspector";
import { DEFAULT_TRACKS, EditorTimeline, type TrackStates } from "@/components/editor/EditorTimeline";
import { PublishKit } from "@/components/editor/PublishKit";
import { StoryboardReview } from "@/components/editor/StoryboardReview";
import {
  buildShots,
  estimateRemaining,
  eventsForShot,
  humanDuration,
  placeLines,
  secondsBetween,
  timecode,
} from "@/components/editor/editorUtils";
import type {
  AssetDetail,
  AutopilotSceneProgress,
  AutopilotStatusResponse,
  CaptionChunk,
  CharacterItem,
  DialogueItem,
  ExportItem,
  ProjectContext,
  WebKnowledge,
  ProjectCostSummary,
  ProjectDetail,
  RenderJobItem,
  SceneItem,
  SoundEffectCue,
} from "@/types/studio";

function Stat({ icon, label, value, accent = false }: { icon: React.ReactNode; label: string; value: string; accent?: boolean }) {
  return (
    <div className="hidden lg:flex items-center gap-2 rounded-lg bg-white/[0.04] border border-white/[0.06] px-2.5 h-9">
      <span className="text-slate-500">{icon}</span>
      <span className="leading-none">
        <span className="block text-[9px] uppercase tracking-[0.14em] text-slate-500">{label}</span>
        <span className={`block mt-0.5 text-xs font-semibold tabular-nums ${accent ? "text-[#fe6e58]" : "text-white"}`}>{value}</span>
      </span>
    </div>
  );
}

/** Shown in the monitor while nothing is playable yet: an "editor at work" animation. */
function EditingOverlay({ label, detail }: { label: string; detail?: string }) {
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-5 bg-[radial-gradient(circle_at_50%_40%,rgba(254,110,88,0.12),transparent_60%)]">
      <div className="relative w-[min(78%,420px)] space-y-1.5" aria-hidden="true">
        {[0, 1, 2].map((row) => (
          <div key={row} className="flex gap-1 h-5">
            {[3, 5, 2, 4, 6, 3].map((w, i) => (
              <span
                key={i}
                className={`rounded-sm ${row === 0 ? "bg-[#fe6e58]/35" : row === 1 ? "bg-sky-500/30" : "bg-indigo-500/30"} animate-pulse`}
                style={{ flexGrow: ((w + row * 2 + i) % 6) + 1, animationDelay: `${(i + row) * 160}ms` }}
              />
            ))}
          </div>
        ))}
        <span className="absolute -top-2 -bottom-2 w-px bg-[#fe6e58] shadow-[0_0_10px_rgba(254,110,88,0.9)] animate-[render-sweep_2.6s_ease-in-out_infinite_alternate] left-1/2" />
      </div>
      <div className="text-center px-6">
        <p className="inline-flex items-center gap-2 text-sm font-semibold text-white">
          <Loader2 className="h-4 w-4 animate-spin text-[#fe6e58]" />
          {label}
        </p>
        {detail ? <p className="mt-1 text-xs text-slate-400 max-w-md line-clamp-2">{detail}</p> : null}
      </div>
    </div>
  );
}

export function ProjectEditorClient({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [status, setStatus] = useState<AutopilotStatusResponse | null>(null);
  const [scenes, setScenes] = useState<SceneItem[]>([]);
  const [dialogues, setDialogues] = useState<DialogueItem[]>([]);
  const [characters, setCharacters] = useState<CharacterItem[]>([]);
  const [assets, setAssets] = useState<AssetDetail[]>([]);
  const [exports, setExports] = useState<ExportItem[]>([]);
  const [costs, setCosts] = useState<ProjectCostSummary | null>(null);
  const [templateName, setTemplateName] = useState<string | null>(null);
  const [selectedShot, setSelectedShot] = useState<string | null>(null);
  const [monitorTab, setMonitorTab] = useState<"program" | "source">("program");
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [pps, setPps] = useState(28);
  const [tracks, setTracks] = useState<TrackStates>(DEFAULT_TRACKS);
  const [playingLine, setPlayingLine] = useState<string | null>(null);
  const [overrides, setOverrides] = useState<Record<string, Partial<AutopilotSceneProgress>>>({});
  const [regenerating, setRegenerating] = useState<string | null>(null);
  const [renderJob, setRenderJob] = useState<RenderJobItem | null>(null);
  const [needsRender, setNeedsRender] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [thumbUrl, setThumbUrl] = useState<string | null>(null);
  const [captions, setCaptions] = useState<CaptionChunk[]>([]);
  const [sfx, setSfx] = useState<SoundEffectCue[]>([]);
  const [creatorContext, setCreatorContext] = useState<ProjectContext | null>(null);
  const [webKnowledge, setWebKnowledge] = useState<WebKnowledge | null>(null);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const lastStep = useRef<string | null>(null);
  const lastReady = useRef(0);
  const timeRef = useRef(0);
  useEffect(() => {
    timeRef.current = time;
  }, [time]);

  // ---------- data ----------
  const fetchMedia = useCallback(
    () =>
      Promise.allSettled([
        studioApi.getStoryboard(projectId),
        studioApi.listDialogues(projectId),
        studioApi.listProjectCharacters(projectId),
        studioApi.listProjectAssets(projectId),
        studioApi.listProjectRenders(projectId),
        studioApi.getProjectCosts(projectId),
        studioApi.getProjectCaptions(projectId),
        studioApi.getProjectSoundEffects(projectId),
        studioApi.getProjectContext(projectId),
        studioApi.getWebKnowledge(projectId),
      ]),
    [projectId]
  );

  const applyMedia = useCallback((results: Awaited<ReturnType<typeof fetchMedia>>) => {
    const [sb, dl, ch, as, rd, co, cap, fx, cx, wk] = results;
    if (cx.status === "fulfilled") setCreatorContext(cx.value);
    if (wk.status === "fulfilled") setWebKnowledge(wk.value);
    if (cap.status === "fulfilled") setCaptions(cap.value.chunks);
    if (fx.status === "fulfilled") setSfx(fx.value.cues);
    if (sb.status === "fulfilled") setScenes(sb.value.scenes);
    if (dl.status === "fulfilled") setDialogues(dl.value.items);
    if (ch.status === "fulfilled") setCharacters(ch.value.items);
    if (as.status === "fulfilled") setAssets(as.value.items);
    if (rd.status === "fulfilled") setExports(rd.value.exports);
    if (co.status === "fulfilled") setCosts(co.value);
  }, []);

  const refresh = useCallback(() => fetchMedia().then(applyMedia), [fetchMedia, applyMedia]);

  useEffect(() => {
    let active = true;
    studioApi
      .getProject(projectId)
      .then((p) => {
        if (!active) return;
        setProject(p);
        if (p.template_id) {
          studioApi
            .getVideoTemplate(p.template_id)
            .then((t) => active && setTemplateName(t.name))
            .catch(() => {});
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof ApiClientError ? err.message : "Could not load this video.");
      });
    studioApi
      .getProjectAutopilotStatus(projectId)
      .then((s) => active && setStatus(s))
      .catch(() => {});
    fetchMedia().then((r) => {
      if (active) applyMedia(r);
    });
    return () => {
      active = false;
    };
  }, [projectId, fetchMedia, applyMedia]);

  const isRunning = status?.status === "running" || status?.status === "queued";
  const awaitingReview = status?.status === "awaiting_review";
  const stopped = status?.status === "stopped";
  const [stopping, setStopping] = useState(false);

  const onStatus = useCallback(
    (next: AutopilotStatusResponse) => {
      setStatus(next);
      const readyCount = (next.scenes ?? []).filter((s) => s.stage === "ready").length;
      // Pull fresh storyboard/voices/cast/cost when the pipeline moves on or a shot lands.
      if (
        next.current_step !== lastStep.current ||
        next.status !== "running" ||
        readyCount !== lastReady.current
      ) {
        lastStep.current = next.current_step;
        lastReady.current = readyCount;
        void refresh();
      }
    },
    [refresh]
  );
  useAutopilotWorker({ projectId, enabled: isRunning, onStatus });

  // Wall clock for elapsed / ETA / "working for".
  useEffect(() => {
    if (!isRunning && !renderJob) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [isRunning, renderJob]);

  // Manual re-render: poll the job until it finishes.
  useEffect(() => {
    if (!renderJob || renderJob.status === "completed" || renderJob.status === "failed") return;
    const id = window.setInterval(() => {
      studioApi
        .getRenderJob(renderJob.id)
        .then((job) => {
          setRenderJob(job);
          if (job.status === "completed") {
            setNeedsRender(false);
            void refresh();
          }
          if (job.status === "failed") setError(job.error_message ?? "Render failed.");
        })
        .catch(() => {});
    }, 2500);
    return () => window.clearInterval(id);
  }, [renderJob, refresh]);

  // ---------- derived ----------
  const shots = useMemo(
    () =>
      buildShots(status, scenes, assets).map((s) =>
        overrides[s.scene_id] ? { ...s, ...overrides[s.scene_id] } : s
      ),
    [status, scenes, assets, overrides]
  );
  const totalSeconds = useMemo(() => {
    const end = shots.reduce((m, s) => Math.max(m, s.start + s.duration), 0);
    return Math.max(1, end || project?.target_duration_seconds || 30);
  }, [shots, project?.target_duration_seconds]);
  const lines = useMemo(() => placeLines(dialogues, scenes, shots), [dialogues, scenes, shots]);
  const finalExport = useMemo(
    () =>
      [...exports]
        .filter((e) => !e.is_preview)
        .sort((a, b) => b.created_at.localeCompare(a.created_at))[0] ?? null,
    [exports]
  );
  const vertical = (project?.output_format ?? "").includes("9:16");
  const square = (project?.output_format ?? "").includes("1:1");
  const musicUrl = status?.music_url ?? assets.find((a) => a.asset_type === "audio" || a.asset_type === "music")?.file_url ?? null;
  const cast =
    status?.characters && status.characters.length > 0
      ? status.characters
      : characters.map((c) => ({
          id: c.id,
          name: c.name,
          role: c.role,
          voice_id: c.voice_id,
          on_camera: c.on_camera ?? true,
          image_url: c.visual_reference || null,
        }));
  const selected = shots.find((s) => s.scene_id === selectedShot) ?? null;
  const selectedScene = scenes.find((s) => s.id === selectedShot);
  const events = useMemo(() => status?.events ?? [], [status?.events]);
  const shotAtTime = shots.find((s) => time >= s.start && time < s.start + s.duration) ?? shots[shots.length - 1] ?? null;
  const elapsed = secondsBetween(status?.started_at, isRunning ? now : status?.updated_at ?? null);
  const eta = estimateRemaining(status, shots, now);
  const cost = costs ? Math.max(costs.actual_total_usd, costs.estimated_total_usd) : project?.estimated_cost_usd ?? 0;
  const voiceSeconds = dialogues.reduce((a, d) => a + (d.duration_seconds ?? 0), 0);
  const failedLines = dialogues.filter((d) => d.audio_status === "failed").length;
  const rendering =
    (isRunning && status?.current_step === "rendering") ||
    (!!renderJob && renderJob.status !== "completed" && renderJob.status !== "failed");
  const programIsFinal = !!finalExport && !isRunning && !rendering;
  const hasRun = !!status && status.status !== "idle";
  const coverUrl = thumbUrl ?? project?.cover_url ?? null;
  const progress = rendering && renderJob ? renderJob.progress : status?.progress_pct ?? 0;

  // ---------- playback ----------
  const stopLine = () => {
    audioRef.current?.pause();
    audioRef.current = null;
    setPlayingLine(null);
  };
  useEffect(() => () => audioRef.current?.pause(), []);

  const toggleLine = (d: DialogueItem) => {
    if (!d.audio_url || tracks.a1.muted) return;
    const wasPlaying = playingLine === d.id;
    stopLine();
    if (wasPlaying) return;
    const audio = new Audio(resolveBackendUrl(d.audio_url));
    audio.onended = () => setPlayingLine((cur) => (cur === d.id ? null : cur));
    audioRef.current = audio;
    setPlayingLine(d.id);
    void audio.play().catch(() => setPlayingLine(null));
  };

  const seek = useCallback(
    (t: number) => {
      setTime(t);
      if (programIsFinal && videoRef.current) videoRef.current.currentTime = t;
    },
    [programIsFinal]
  );

  const togglePlay = useCallback(() => {
    if (programIsFinal && videoRef.current) {
      const v = videoRef.current;
      if (v.paused) void v.play().catch(() => {});
      else v.pause();
      return;
    }
    setPlaying((p) => !p);
  }, [programIsFinal]);

  // Preview playback (no final cut yet): advance the playhead through the shots.
  useEffect(() => {
    if (!playing || programIsFinal) return;
    let raf = 0;
    let last = performance.now();
    const tick = (ts: number) => {
      const nt = timeRef.current + (ts - last) / 1000;
      last = ts;
      if (nt >= totalSeconds) {
        timeRef.current = totalSeconds;
        setTime(totalSeconds);
        setPlaying(false);
        return;
      }
      timeRef.current = nt;
      setTime(nt);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, programIsFinal, totalSeconds]);

  // Space = play/pause, arrows = step 1s (Shift: jump between shots).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable)) return;
      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      } else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        const dir = e.key === "ArrowRight" ? 1 : -1;
        if (e.shiftKey && shots.length) {
          const starts = shots.map((s) => s.start);
          const target =
            dir > 0 ? starts.find((s) => s > time + 0.05) ?? totalSeconds : [...starts].reverse().find((s) => s < time - 0.05) ?? 0;
          seek(target);
        } else {
          seek(Math.min(totalSeconds, Math.max(0, time + dir)));
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [togglePlay, seek, shots, time, totalSeconds]);

  // ---------- actions ----------
  const startProduction = async () => {
    setStarting(true);
    setError(null);
    try {
      const s = await studioApi.startProjectAutopilot(projectId, {
        youtube_trend_strategy: true,
        override_budget: true,
      });
      setStatus(s);
      setOverrides({});
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not start production.");
    } finally {
      setStarting(false);
    }
  };

  const stopProduction = async () => {
    if (
      !window.confirm(
        "Stop production now? Everything finished so far is kept, and you can resume later from the same step."
      )
    )
      return;
    setStopping(true);
    setError(null);
    try {
      if (renderJob && renderJob.status !== "completed" && renderJob.status !== "failed") {
        const cancelled = await studioApi.cancelRenderJob(renderJob.id).catch(() => null);
        if (cancelled) setRenderJob(cancelled);
      }
      setStatus(await studioApi.stopAutopilot(projectId));
      void refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not stop production.");
    } finally {
      setStopping(false);
    }
  };

  const regenerateShot = async (shot: AutopilotSceneProgress) => {
    const keyframe = [...assets]
      .filter((a) => a.scene_id === shot.scene_id && a.mime_type.startsWith("image/"))
      .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
    setRegenerating(shot.scene_id);
    setError(null);
    setOverrides((o) => ({ ...o, [shot.scene_id]: { stage: "animating", error: null } }));
    try {
      const clip = await studioApi.generateSceneVideo(shot.scene_id, {
        force_regenerate: true,
        confirm_expensive: true,
        reference_asset_id: keyframe?.id,
      });
      setOverrides((o) => ({
        ...o,
        [shot.scene_id]: {
          stage: "ready",
          clip_url: clip.file_url,
          model: clip.model,
          clip_seconds: clip.duration_seconds,
          fallback: false,
          error: null,
        },
      }));
      setNeedsRender(true);
      void refresh();
    } catch (err) {
      const message = err instanceof ApiClientError ? err.message : "Clip regeneration failed.";
      setOverrides((o) => ({ ...o, [shot.scene_id]: { stage: shot.stage, error: message } }));
      setError(message);
    } finally {
      setRegenerating(null);
    }
  };

  const rerender = async () => {
    setError(null);
    try {
      const job = await studioApi.startRender(projectId, {
        quality: "high",
        enable_transitions: true,
        normalize_audio: true,
        duck_background_music: true,
        // S1 visible = burn the word-highlight captions; A3 unmuted = mix sound effects.
        subtitle_config: {
          enabled: !tracks.s1.hidden,
          style: "karaoke",
          font_name: "Arial Black",
          show_speaker_labels: false,
        },
        sound_effects: !tracks.a3.muted,
      });
      setRenderJob(job);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not start the render.");
    }
  };

  const playSfx = (cue: SoundEffectCue) => {
    const a = new Audio(soundEffectUrl(cue.sound));
    void a.play().catch(() => {});
  };

  // Track toggles that change the render (captions on/off, SFX on/off) need a re-render.
  const setTracksAndFlag = (next: TrackStates) => {
    if (next.s1.hidden !== tracks.s1.hidden || next.a3.muted !== tracks.a3.muted) {
      if (finalExport) setNeedsRender(true);
    }
    setTracks(next);
  };

  const selectShot = (id: string) => {
    setSelectedShot(id);
    const s = shots.find((x) => x.scene_id === id);
    if (s) seek(s.start);
  };

  // ---------- monitor ----------
  const sourceShot = monitorTab === "source" ? selected : null;
  const liveCaption = tracks.s1.hidden
    ? null
    : captions.find((c) => time >= c.start && time < c.end) ?? null;
  const previewShot = sourceShot ?? shotAtTime;
  const statusLabel = rendering
    ? "Rendering final cut"
    : awaitingReview
      ? "Waiting for your review"
      : stopped
        ? "Stopped"
        : isRunning
      ? status?.stage_label ?? "Working"
      : status?.status === "completed"
        ? "Ready"
        : status?.status === "failed"
          ? "Stopped"
          : "Not started";

  return (
    <div data-fullbleed className="space-y-3 animate-fade-in-up">
      {/* ---------- Header ---------- */}
      <header className="relative overflow-hidden rounded-2xl border border-white/[0.08] bg-[#0c0d11] text-slate-300">
        <div className="flex flex-wrap items-center gap-3 px-4 py-3">
          <Link
            href="/projects"
            aria-label="Back to videos"
            className="h-9 w-9 shrink-0 rounded-lg border border-white/10 flex items-center justify-center text-slate-400 hover:text-white hover:border-white/25"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          {coverUrl ? (
            <img
              src={resolveBackendUrl(coverUrl)}
              alt=""
              className="hidden sm:block h-10 w-16 shrink-0 rounded-md border border-white/10 object-cover animate-pop-in"
            />
          ) : null}
          <div className="min-w-0 flex-1">
            <h1 className="font-bricolage text-lg font-bold text-white truncate">{project?.title ?? "Loading…"}</h1>
            <p className="text-[11px] text-slate-500 truncate">
              {project
                ? `${templateName ?? "AI-directed"} · ${project.faceless ? "Faceless narration" : "On-camera"} · ${project.output_format} · ${project.language} · ${humanDuration(project.target_duration_seconds)} target`
                : ""}
            </p>
          </div>

          <span
            className={`inline-flex items-center gap-2 rounded-full border px-3 h-8 text-xs font-semibold ${
              isRunning || rendering
                ? "border-[#fe6e58]/40 bg-[#fe6e58]/12 text-[#fe8a75]"
                : awaitingReview
                  ? "border-amber-400/50 bg-amber-400/10 text-amber-200"
                  : stopped
                  ? "border-slate-400/40 bg-slate-400/10 text-slate-200"
                  : status?.status === "completed"
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : status?.status === "failed"
                    ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
                    : "border-white/10 text-slate-400"
            }`}
          >
            {isRunning || rendering ? (
              <span className="relative flex h-2 w-2">
                <span className="absolute inset-0 rounded-full bg-[#fe6e58] animate-live-ping" />
                <span className="relative h-2 w-2 rounded-full bg-[#fe6e58]" />
              </span>
            ) : null}
            {statusLabel}
            {isRunning || rendering ? <span className="tabular-nums">· {progress}%</span> : null}
          </span>

          <Stat icon={<Clock className="h-3.5 w-3.5" />} label="Elapsed" value={elapsed !== null ? humanDuration(elapsed) : "—"} />
          <Stat icon={<Hourglass className="h-3.5 w-3.5" />} label="Remaining" value={eta !== null ? `~${humanDuration(eta)}` : isRunning ? "Estimating" : "—"} accent={isRunning} />
          <Stat icon={<Wallet className="h-3.5 w-3.5" />} label="Cost" value={formatUsd(cost)} />

          <div className="flex items-center gap-2">
            {isRunning || rendering || awaitingReview ? (
              <button
                type="button"
                onClick={() => void stopProduction()}
                disabled={stopping}
                aria-label="Stop production"
                className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/50 bg-rose-500/10 px-3 h-9 text-xs font-semibold text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
              >
                {stopping ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Square className="h-3 w-3 fill-current" />}
                {stopping ? "Stopping…" : "Stop"}
              </button>
            ) : null}
            {finalExport && !isRunning ? (
              <button
                type="button"
                onClick={() => void rerender()}
                disabled={rendering}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 h-9 text-xs font-semibold transition disabled:opacity-50 ${
                  needsRender ? "border-[#fe6e58] bg-[#fe6e58]/15 text-white" : "border-white/15 text-slate-200 hover:border-white/30"
                }`}
              >
                {rendering ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Scissors className="h-3.5 w-3.5" />}
                {needsRender ? "Re-render with changes" : "Re-render"}
              </button>
            ) : null}
            {finalExport ? (
              <a
                href={resolveBackendUrl(finalExport.file_url)}
                download
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 px-3 h-9 text-xs font-semibold text-slate-200 hover:border-white/30"
              >
                <Download className="h-3.5 w-3.5" /> Download MP4
              </a>
            ) : null}
            <button
              type="button"
              disabled={isRunning || starting || rendering || awaitingReview}
              onClick={() => void startProduction()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] px-4 h-9 text-xs font-semibold text-white shadow-[0_8px_20px_-10px_rgba(254,110,88,0.9)] hover:brightness-110 disabled:opacity-50"
            >
              {isRunning || starting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : hasRun ? (
                <RefreshCw className="h-3.5 w-3.5" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {awaitingReview ? "Waiting for your review" : isRunning ? "Producing…" : status?.status === "failed" || stopped ? "Resume production" : hasRun ? "Produce again" : "Produce video"}
            </button>
          </div>
        </div>
        {/* overall progress */}
        <div className="h-[3px] w-full bg-white/[0.05]">
          <div
            className="relative h-full overflow-hidden bg-gradient-to-r from-[#ff8a5b] to-[#e0426a] transition-all duration-700"
            style={{ width: `${isRunning || rendering ? progress : status?.status === "completed" ? 100 : 0}%` }}
          >
            {isRunning || rendering ? <span className="absolute inset-0 animate-shimmer" /> : null}
          </div>
        </div>
      </header>

      {error || status?.error_message ? (
        <div role="alert" className="rounded-xl border border-rose-500/45 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error ?? status?.error_message}
        </div>
      ) : null}

      {awaitingReview ? (
        <StoryboardReview
          projectId={projectId}
          scenes={scenes}
          notes={project?.review_notes ?? []}
          onStatus={(next) => {
            setStatus(next);
            void refresh();
            studioApi.getProject(projectId).then(setProject).catch(() => {});
          }}
        />
      ) : null}

      {/* ---------- Panels + monitor ---------- */}
      <div className="grid grid-cols-1 xl:grid-cols-[260px_minmax(0,1fr)_320px] gap-3 xl:h-[min(60vh,640px)]">
        {/* Left: pipeline + activity */}
        <aside className="order-2 xl:order-1 rounded-2xl border border-white/[0.08] bg-[#0c0d11] p-3 flex flex-col gap-3 min-h-0 max-h-[640px] xl:max-h-none">
          <StagesPanel status={status} shots={shots} />
          <div className="border-t border-white/[0.06] pt-3 flex-1 min-h-[180px]">
            <ActivityPanel status={status} />
          </div>
        </aside>

        {/* Center: monitor */}
        <section aria-label="Monitor" className="order-1 xl:order-2 rounded-2xl border border-white/[0.08] bg-[#08090c] p-3 flex flex-col min-h-[360px]">
          <div className="flex items-center justify-between pb-2">
            <div className="flex items-center gap-1" role="tablist" aria-label="Monitor">
              {(["program", "source"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  role="tab"
                  aria-selected={monitorTab === tab}
                  disabled={tab === "source" && !selected}
                  onClick={() => setMonitorTab(tab)}
                  className={`h-7 rounded-md px-2.5 text-[11px] capitalize transition disabled:opacity-35 ${
                    monitorTab === tab ? "bg-white/10 text-white font-semibold" : "text-slate-400 hover:text-white"
                  }`}
                >
                  {tab === "program" ? "Program" : selected ? `Source · Shot ${selected.index}` : "Source"}
                </button>
              ))}
            </div>
            <span className="text-[11px] text-slate-500">
              {programIsFinal && monitorTab === "program"
                ? `Final cut${finalExport ? ` · ${finalExport.resolution}` : ""}`
                : previewShot
                  ? `Shot ${previewShot.index} · ${previewShot.title}`
                  : "Preview"}
            </span>
          </div>

          <div className="flex-1 min-h-0 flex items-center justify-center">
            <div
              className={`relative overflow-hidden rounded-xl bg-black shadow-[0_20px_60px_-20px_rgba(0,0,0,0.9)] max-h-full [container-type:inline-size] ${
                vertical ? "aspect-[9/16] h-full max-h-[560px]" : square ? "aspect-square h-full max-h-[560px]" : "aspect-video w-full max-w-full"
              }`}
            >
              {programIsFinal && monitorTab === "program" ? (
                <video
                  ref={videoRef}
                  key={finalExport?.file_url}
                  src={resolveBackendUrl(finalExport!.file_url)}
                  poster={resolveBackendUrl(coverUrl)}
                  playsInline
                  muted={tracks.a1.muted && tracks.a2.muted}
                  onClick={togglePlay}
                  onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
                  onPlay={() => setPlaying(true)}
                  onPause={() => setPlaying(false)}
                  onEnded={() => setPlaying(false)}
                  className="h-full w-full object-contain cursor-pointer"
                />
              ) : previewShot?.clip_url && previewShot.stage === "ready" && !(previewShot.engine === "motion_graphics" ? tracks.v2.hidden : tracks.v1.hidden) ? (
                <video
                  key={previewShot.clip_url}
                  src={resolveBackendUrl(previewShot.clip_url)}
                  autoPlay
                  loop
                  muted
                  playsInline
                  className="h-full w-full object-cover animate-pop-in"
                />
              ) : previewShot?.image_url ? (
                <img
                  key={previewShot.image_url}
                  src={resolveBackendUrl(previewShot.image_url)}
                  alt={previewShot.title}
                  className={`h-full w-full object-cover animate-pop-in ${previewShot.stage === "ready" ? "" : "opacity-60"}`}
                />
              ) : null}

              {/* overlays */}
              {liveCaption && !(programIsFinal && monitorTab === "program") ? (
                <div
                  aria-label="Caption preview"
                  className={`pointer-events-none absolute flex justify-center ${vertical ? "bottom-[24%] left-[6%] right-[17%]" : "bottom-[9%] inset-x-[5%]"}`}
                >
                  <p className="max-w-[90%] text-center font-black leading-tight text-white [text-shadow:0_0_4px_#000,0_2px_0_#000,2px_0_0_#000,-2px_0_0_#000,0_-2px_0_#000] text-[clamp(14px,4.2cqw,30px)]">
                    {liveCaption.words.map((w, i) => {
                      const on = time >= w.start && (i + 1 >= liveCaption.words.length || time < liveCaption.words[i + 1].start);
                      return (
                        <span key={`${w.start}-${i}`}>
                          {i > 0 ? " " : null}
                          <span
                            className={`inline-block transition-transform duration-100 ${on ? "text-[#FFE600] scale-110" : ""}`}
                          >
                            {w.word}
                          </span>
                        </span>
                      );
                    })}
                  </p>
                </div>
              ) : null}
              {isRunning && !previewShot?.image_url ? (
                <EditingOverlay label={status?.stage_label ?? "Working"} detail={status?.detail} />
              ) : null}
              {previewShot && (previewShot.stage === "keyframe" || previewShot.stage === "animating") && !programIsFinal ? (
                <>
                  <span className="absolute inset-0 animate-shimmer pointer-events-none" />
                  <span className="absolute top-3 left-3 inline-flex items-center gap-1.5 rounded-full bg-black/70 px-2.5 py-1 text-[11px] text-white">
                    <Loader2 className="h-3 w-3 animate-spin text-[#fe6e58]" />
                    {previewShot.stage === "keyframe" ? "Drawing keyframe" : "Animating with Omni"}
                  </span>
                </>
              ) : null}
              {rendering ? (
                <div className="absolute inset-0 bg-black/55 backdrop-blur-[2px] flex flex-col items-center justify-center gap-3">
                  <Film className="h-7 w-7 text-[#fe6e58]" />
                  <p className="text-sm font-semibold text-white">Rendering the final cut… {progress}%</p>
                  <div className="relative h-1.5 w-56 overflow-hidden rounded-full bg-white/15">
                    <span className="absolute inset-y-0 w-1/2 bg-gradient-to-r from-transparent via-[#fe6e58] to-transparent animate-render-sweep" />
                  </div>
                  <p className="text-[11px] text-slate-400">Cutting shots, mixing voices and music, encoding</p>
                </div>
              ) : null}
              {!isRunning && !previewShot && !programIsFinal ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-slate-500 text-xs text-center px-6">
                  <Film className="h-7 w-7" />
                  <span>Press “Produce video” and watch the film being made here.</span>
                </div>
              ) : null}
              {isRunning ? (
                <span className="absolute top-3 right-3 inline-flex items-center gap-1.5 rounded bg-[#e0426a] px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-white">
                  <span className="h-1.5 w-1.5 rounded-full bg-white animate-pulse" /> LIVE
                </span>
              ) : null}
              <span className="absolute bottom-2 right-2 rounded bg-black/60 px-1.5 py-0.5 font-mono text-[10px] text-white tabular-nums">
                {timecode(time)}
              </span>
            </div>
          </div>
          {previewShot?.spoken && !(programIsFinal && monitorTab === "program") ? (
            <p className="pt-2 text-xs text-slate-300 italic line-clamp-2 text-center">&ldquo;{previewShot.spoken}&rdquo;</p>
          ) : null}
        </section>

        {/* Right: inspector */}
        <aside aria-label="Inspector" className="order-3 rounded-2xl border border-white/[0.08] bg-[#0c0d11] p-4 overflow-y-auto scrollbar-thin min-h-0 max-h-[640px] xl:max-h-none">
          {selected ? (
            <ShotInspector
              key={selected.scene_id}
              shot={selected}
              scene={selectedScene}
              events={eventsForShot(events, selected.title)}
              now={now}
              busy={isRunning || rendering}
              regenerating={regenerating === selected.scene_id}
              onRegenerate={() => void regenerateShot(selected)}
              onClose={() => {
                setSelectedShot(null);
                setMonitorTab("program");
              }}
            />
          ) : (
            <ProjectInspector
              project={project}
              templateName={templateName}
              shots={shots}
              voiceSeconds={voiceSeconds}
              lineCount={dialogues.length}
              failedLines={failedLines}
              costs={costs}
              cast={cast}
              musicUrl={musicUrl}
              elapsed={elapsed}
              eta={eta}
              finalDuration={finalExport?.duration_seconds ?? null}
              captionCount={captions.length}
              sfxCount={sfx.length}
              captionsOn={!tracks.s1.hidden}
              sfxOn={!tracks.a3.muted}
              creatorContext={creatorContext}
              webKnowledge={webKnowledge}
              onRefreshWeb={async () => setWebKnowledge(await studioApi.refreshWebKnowledge(projectId))}
            />
          )}
        </aside>
      </div>

      {/* ---------- Timeline ---------- */}
      <EditorTimeline
        shots={shots}
        lines={lines}
        totalSeconds={totalSeconds}
        time={time}
        playing={playing}
        pps={pps}
        onZoom={setPps}
        onSeek={seek}
        onTogglePlay={togglePlay}
        selectedShot={selectedShot}
        onSelectShot={selectShot}
        playingLine={playingLine}
        onToggleLine={toggleLine}
        musicUrl={musicUrl}
        musicWorking={isRunning && status?.current_step === "visual_assets"}
        voicesWorking={isRunning && status?.current_step === "voice_and_alignment"}
        tracks={tracks}
        onTracks={setTracksAndFlag}
        captions={captions}
        sfx={sfx}
        onPlaySfx={playSfx}
      />

      <PublishKit
        projectId={projectId}
        format={project?.output_format ?? ""}
        refreshKey={status?.status ?? "idle"}
        busy={isRunning}
        onThumbnail={setThumbUrl}
      />

      <p className="text-[10.5px] text-slate-500 px-1">
        Space: play/pause · ←/→: step 1s · Shift+←/→: previous/next shot · click a clip to inspect it
      </p>

      {status?.status === "completed" ? <CreativeFeedbackCard projectId={projectId} /> : null}
    </div>
  );
}
