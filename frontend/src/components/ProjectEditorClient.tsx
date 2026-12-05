"use client";
/* eslint-disable @next/next/no-img-element */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Circle,
  Clapperboard,
  Download,
  Film,
  Loader2,
  Music2,
  Pause,
  Play,
  RefreshCw,
  Sparkles,
  Users,
  XCircle,
} from "lucide-react";
import { ApiClientError, resolveBackendUrl, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import { CreativeFeedbackCard } from "@/components/CreativeFeedbackCard";
import type {
  AssetDetail,
  AutopilotSceneProgress,
  AutopilotStatusResponse,
  CharacterItem,
  DialogueItem,
  ExportItem,
  ProjectDetail,
  SceneItem,
  ShotStage,
} from "@/types/studio";

const PIPELINE_STEPS: { id: string; label: string }[] = [
  { id: "youtube_trend_strategy", label: "Hook & angle" },
  { id: "research", label: "Research" },
  { id: "script", label: "Script" },
  { id: "voice_and_alignment", label: "Cast & voices" },
  { id: "storyboard", label: "Shot plan" },
  { id: "visual_assets", label: "Animate shots" },
  { id: "rendering", label: "Final edit" },
  { id: "metadata", label: "Title & SEO" },
];

const SPEAKER_COLORS = [
  "bg-sky-500/80",
  "bg-pink-500/80",
  "bg-amber-500/80",
  "bg-emerald-500/80",
  "bg-violet-500/80",
  "bg-orange-500/80",
];

const STAGE_LABEL: Record<ShotStage, string> = {
  queued: "Queued",
  keyframe: "Drawing frame",
  animating: "Animating",
  ready: "Ready",
  failed: "Failed",
};

function fmtTime(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Shot list: live autopilot progress first, otherwise rebuilt from storyboard + assets. */
function buildShots(
  status: AutopilotStatusResponse | null,
  scenes: SceneItem[],
  assets: AssetDetail[]
): AutopilotSceneProgress[] {
  if (status?.scenes && status.scenes.length > 0) return status.scenes;
  let cursor = 0;
  return scenes.map((sc, i) => {
    const mine = assets.filter((a) => a.scene_id === sc.id);
    const clip = mine.find((a) => a.mime_type.startsWith("video/"));
    const img = mine.find((a) => a.mime_type.startsWith("image/"));
    const start = sc.start_seconds ?? cursor;
    cursor = start + sc.duration_seconds;
    return {
      scene_id: sc.id,
      index: i + 1,
      title: sc.title,
      duration: sc.duration_seconds,
      start,
      spoken: (sc.spoken_lines ?? []).map((l) => l.text).join(" "),
      stage: clip ? "ready" : img ? "animating" : "queued",
      image_url: img?.file_url ?? null,
      clip_url: clip?.file_url ?? null,
      error: null,
    };
  });
}

export function ProjectEditorClient({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [status, setStatus] = useState<AutopilotStatusResponse | null>(null);
  const [scenes, setScenes] = useState<SceneItem[]>([]);
  const [dialogues, setDialogues] = useState<DialogueItem[]>([]);
  const [characters, setCharacters] = useState<CharacterItem[]>([]);
  const [assets, setAssets] = useState<AssetDetail[]>([]);
  const [exports, setExports] = useState<ExportItem[]>([]);
  const [selectedShot, setSelectedShot] = useState<string | null>(null);
  const [templateName, setTemplateName] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const logRef = useRef<HTMLDivElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playingLine, setPlayingLine] = useState<string | null>(null);

  const toggleLine = (d: DialogueItem) => {
    if (!d.audio_url) return;
    const current = audioRef.current;
    if (current) {
      current.pause();
      audioRef.current = null;
    }
    if (playingLine === d.id) {
      setPlayingLine(null);
      return;
    }
    const audio = new Audio(resolveBackendUrl(d.audio_url));
    audio.onended = () => setPlayingLine((cur) => (cur === d.id ? null : cur));
    audioRef.current = audio;
    setPlayingLine(d.id);
    void audio.play().catch(() => setPlayingLine(null));
  };

  useEffect(() => () => audioRef.current?.pause(), []);

  const fetchMedia = useCallback(
    () =>
      Promise.allSettled([
        studioApi.getStoryboard(projectId),
        studioApi.listDialogues(projectId),
        studioApi.listProjectCharacters(projectId),
        studioApi.listProjectAssets(projectId),
        studioApi.listProjectRenders(projectId),
      ]),
    [projectId]
  );

  const applyMedia = useCallback(
    (results: Awaited<ReturnType<typeof fetchMedia>>) => {
      const [sb, dl, ch, as, rd] = results;
      if (sb.status === "fulfilled") setScenes(sb.value.scenes);
      if (dl.status === "fulfilled") setDialogues(dl.value.items);
      if (ch.status === "fulfilled") setCharacters(ch.value.items);
      if (as.status === "fulfilled") setAssets(as.value.items);
      if (rd.status === "fulfilled") setExports(rd.value.exports);
    },
    []
  );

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
        if (active) {
          setError(err instanceof ApiClientError ? err.message : "Could not load this video.");
        }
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
  const lastStep = useRef<string | null>(null);

  const onStatus = useCallback(
    (next: AutopilotStatusResponse) => {
      setStatus(next);
      // Pull fresh storyboard/voices/cast whenever the pipeline moves to a new stage.
      if (next.current_step !== lastStep.current || next.status !== "running") {
        lastStep.current = next.current_step;
        void fetchMedia().then(applyMedia);
      }
    },
    [fetchMedia, applyMedia]
  );
  useAutopilotWorker({ projectId, enabled: isRunning, onStatus });

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [status?.recent_logs]);

  const startProduction = async () => {
    setStarting(true);
    setError(null);
    try {
      const s = await studioApi.startProjectAutopilot(projectId, {
        youtube_trend_strategy: true,
        override_budget: true,
      });
      setStatus(s);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not start production.");
    } finally {
      setStarting(false);
    }
  };

  const shots = useMemo(() => buildShots(status, scenes, assets), [status, scenes, assets]);
  const totalSeconds = useMemo(
    () => Math.max(1, shots.reduce((sum, s) => sum + (s.duration || 0), 0)),
    [shots]
  );
  const finalExport = exports.find((e) => !e.is_preview) ?? exports[0] ?? null;
  const selected = shots.find((s) => s.scene_id === selectedShot) ?? null;
  const vertical = (project?.output_format ?? "").includes("9:16");
  const musicUrl =
    status?.music_url ?? assets.find((a) => a.asset_type === "audio")?.file_url ?? null;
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
  const speakerColor = useMemo(() => {
    const map = new Map<string, string>();
    dialogues.forEach((d) => {
      if (!map.has(d.speaker_key)) {
        map.set(d.speaker_key, SPEAKER_COLORS[map.size % SPEAKER_COLORS.length]);
      }
    });
    return map;
  }, [dialogues]);
  const completed = new Set(status?.completed_steps ?? []);
  const hasRun = !!status && status.status !== "idle";

  return (
    <div className="space-y-4 animate-fade-in-up">
      {/* Top bar */}
      <header className="glass-surface px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <Link
            href="/projects"
            className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> My Videos
          </Link>
          <h1 className="font-bricolage text-xl font-bold text-foreground truncate">
            {project?.title ?? "Loading..."}
          </h1>
          <p className="text-xs text-muted-foreground">
            {project
              ? `${templateName ? `${templateName} · ` : ""}${project.output_format} · ${project.language} · ${project.target_duration_seconds}s target`
              : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {status ? (
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${
                status.status === "completed"
                  ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                  : status.status === "failed"
                    ? "bg-rose-500/15 text-rose-500"
                    : isRunning
                      ? "bg-primary/15 text-primary"
                      : "bg-black/5 dark:bg-white/10 text-muted-foreground"
              }`}
            >
              {isRunning ? `${status.stage_label ?? "Working"} · ${status.progress_pct ?? 0}%` : status.status}
            </span>
          ) : null}
          {finalExport ? (
            <a
              href={resolveBackendUrl(finalExport.file_url)}
              download
              className="inline-flex items-center gap-1.5 rounded-full border border-white/50 dark:border-white/15 px-3.5 py-1.5 text-xs font-semibold text-foreground hover:bg-white/10"
            >
              <Download className="h-3.5 w-3.5" /> Download MP4
            </a>
          ) : null}
          <button
            type="button"
            disabled={isRunning || starting}
            onClick={() => void startProduction()}
            className="inline-flex items-center gap-1.5 rounded-full bg-primary px-4 py-1.5 text-xs font-semibold text-primary-foreground disabled:opacity-50"
          >
            {isRunning || starting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : hasRun ? (
              <RefreshCw className="h-3.5 w-3.5" />
            ) : (
              <Sparkles className="h-3.5 w-3.5" />
            )}
            {isRunning ? "Producing..." : hasRun ? "Produce again" : "Produce video"}
          </button>
        </div>
      </header>

      {error || status?.error_message ? (
        <div
          role="alert"
          className="glass-surface border-rose-500/45 bg-rose-500/10 p-3 text-sm text-rose-500 dark:text-rose-200"
        >
          {error ?? status?.error_message}
        </div>
      ) : null}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Preview */}
        <section className="xl:col-span-7 rounded-2xl bg-[#0b0d12] border border-black/20 p-3 flex flex-col">
          <div className="flex items-center justify-between px-1 pb-2 text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1.5">
              <Clapperboard className="h-3.5 w-3.5" />
              {selected
                ? `Shot ${selected.index} · ${selected.title}`
                : finalExport
                  ? "Final cut"
                  : "Preview"}
            </span>
            {selected ? (
              <button
                type="button"
                onClick={() => setSelectedShot(null)}
                className="hover:text-white"
              >
                {finalExport ? "Back to final cut" : "Clear"}
              </button>
            ) : null}
          </div>
          <div className="flex-1 flex items-center justify-center min-h-[320px]">
            <div
              className={`relative overflow-hidden rounded-xl bg-black ${
                vertical ? "aspect-[9/16] h-[min(62vh,620px)]" : "aspect-video w-full"
              }`}
            >
              {selected?.clip_url ? (
                <video
                  key={selected.clip_url}
                  src={resolveBackendUrl(selected.clip_url)}
                  autoPlay
                  loop
                  muted
                  playsInline
                  className="h-full w-full object-cover"
                />
              ) : selected?.image_url ? (
                <img
                  src={resolveBackendUrl(selected.image_url)}
                  alt={selected.title}
                  className="h-full w-full object-cover"
                />
              ) : !selected && finalExport && !isRunning ? (
                <video
                  key={finalExport.file_url}
                  src={resolveBackendUrl(finalExport.file_url)}
                  controls
                  className="h-full w-full object-contain"
                />
              ) : (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-slate-500 text-xs">
                  {isRunning ? (
                    <>
                      <Loader2 className="h-6 w-6 animate-spin text-slate-400" />
                      <span>{status?.detail || "Working..."}</span>
                    </>
                  ) : (
                    <>
                      <Film className="h-6 w-6" />
                      <span>Press “Produce video” to create everything automatically.</span>
                    </>
                  )}
                </div>
              )}
              {selected && selected.stage !== "ready" ? (
                <span className="absolute top-2 left-2 rounded-full bg-black/70 px-2 py-0.5 text-[10px] text-white">
                  {STAGE_LABEL[selected.stage]}
                </span>
              ) : null}
            </div>
          </div>
          {selected?.spoken ? (
            <p className="px-1 pt-2 text-xs text-slate-300 italic">&ldquo;{selected.spoken}&rdquo;</p>
          ) : null}
        </section>

        {/* Live production panel */}
        <aside className="xl:col-span-5 space-y-3">
          <div className="glass-surface p-4 space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-foreground">Production</span>
              <span className="text-primary font-semibold">{status?.progress_pct ?? 0}%</span>
            </div>
            <div className="h-1.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-primary to-amber-400 transition-all"
                style={{ width: `${status?.progress_pct ?? 0}%` }}
              />
            </div>
            <ol className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px]" aria-label="Pipeline stages">
              {PIPELINE_STEPS.map((step) => {
                const done = completed.has(step.id);
                const current = isRunning && status?.current_step === step.id;
                return (
                  <li key={step.id} className="flex items-center gap-1.5">
                    {done ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                    ) : current ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
                    ) : (
                      <Circle className="h-3.5 w-3.5 text-muted-foreground/50" />
                    )}
                    <span className={current ? "text-foreground font-semibold" : "text-muted-foreground"}>
                      {step.label}
                    </span>
                  </li>
                );
              })}
            </ol>
            {status?.detail ? <p className="text-[11px] text-muted-foreground">{status.detail}</p> : null}
          </div>

          <div className="glass-surface p-4 space-y-2">
            <h2 className="text-xs font-semibold text-foreground flex items-center gap-1.5">
              <Users className="h-3.5 w-3.5 text-primary" /> Cast ({cast.length})
            </h2>
            {cast.length === 0 ? (
              <p className="text-[11px] text-muted-foreground">Characters are invented for each video.</p>
            ) : (
              <ul className="grid grid-cols-2 gap-2">
                {cast.map((c) => (
                  <li key={c.id} className="flex items-center gap-2 rounded-xl bg-black/5 dark:bg-white/5 p-2">
                    {c.image_url ? (
                      <img
                        src={resolveBackendUrl(c.image_url)}
                        alt={c.name}
                        className="h-9 w-9 rounded-lg object-cover"
                      />
                    ) : (
                      <span className="h-9 w-9 rounded-lg bg-primary/15 text-primary flex items-center justify-center text-xs font-bold">
                        {c.name.slice(0, 1)}
                      </span>
                    )}
                    <div className="min-w-0 text-[11px]">
                      <div className="font-semibold text-foreground truncate">{c.name}</div>
                      <div className="text-muted-foreground truncate">
                        {c.on_camera ? c.role : `${c.role} (voice only)`} · {c.voice_id ?? "—"}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {musicUrl ? (
              <div className="pt-1">
                <div className="text-[11px] font-semibold text-foreground flex items-center gap-1.5 mb-1">
                  <Music2 className="h-3.5 w-3.5 text-primary" /> Score
                </div>
                <audio controls src={resolveBackendUrl(musicUrl)} className="w-full h-8" />
              </div>
            ) : null}
          </div>

          <div className="glass-surface p-4">
            <h2 className="text-xs font-semibold text-foreground mb-2">Live activity</h2>
            <div
              ref={logRef}
              className="max-h-44 overflow-y-auto space-y-1 font-mono text-[10.5px] text-muted-foreground"
              aria-live="polite"
            >
              {(status?.recent_logs ?? []).length === 0 ? (
                <p>Nothing yet.</p>
              ) : (
                status?.recent_logs?.map((l, i) => <p key={`${i}-${l}`}>{l}</p>)
              )}
            </div>
            {(status?.warnings ?? []).length > 0 ? (
              <ul className="mt-2 space-y-1 text-[11px] text-amber-600 dark:text-amber-300">
                {status?.warnings.map((w) => (
                  <li key={w} className="flex gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    {w}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        </aside>
      </div>

      {/* Timeline */}
      <section className="rounded-2xl bg-[#0b0d12] border border-black/20 p-3 space-y-2" aria-label="Timeline">
        <div className="flex items-center justify-between text-[11px] text-slate-400 px-1">
          <span>Timeline · {shots.length} shots</span>
          <span>{fmtTime(totalSeconds)}</span>
        </div>
        {shots.length === 0 ? (
          <p className="px-1 py-6 text-center text-xs text-slate-500">
            Shots appear here as soon as the shot plan is ready.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <div className="min-w-[720px] space-y-1.5">
              {/* Video track */}
              <div className="flex gap-0.5 h-20">
                {shots.map((s) => (
                  <button
                    key={s.scene_id}
                    type="button"
                    title={`${s.index}. ${s.title} (${s.duration.toFixed(1)}s)${s.error ? ` — ${s.error}` : ""}`}
                    onClick={() => setSelectedShot(s.scene_id)}
                    style={{ flexGrow: Math.max(0.5, s.duration), flexBasis: 0 }}
                    className={`relative overflow-hidden rounded-md border text-left ${
                      selectedShot === s.scene_id ? "border-primary ring-2 ring-primary/60" : "border-white/10"
                    } bg-slate-800`}
                  >
                    {s.image_url ? (
                      <img
                        src={resolveBackendUrl(s.image_url)}
                        alt=""
                        className={`absolute inset-0 h-full w-full object-cover ${
                          s.stage === "ready" ? "" : "opacity-50"
                        }`}
                      />
                    ) : null}
                    {s.engine === "motion_graphics" ? (
                      <span className="absolute top-1 left-1 rounded bg-violet-500/90 px-1 text-[8px] font-semibold text-white">
                        MG
                      </span>
                    ) : null}
                    <span className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/80 to-transparent px-1 pt-3 pb-0.5 text-[9px] text-white truncate">
                      {s.index}. {s.title}
                    </span>
                    <span className="absolute top-1 right-1">
                      {s.stage === "ready" && s.fallback ? (
                        <span className="rounded bg-amber-500/90 px-1 text-[8px] font-semibold text-black">
                          still
                        </span>
                      ) : s.stage === "ready" ? (
                        <Play className="h-3 w-3 text-emerald-400 fill-emerald-400" />
                      ) : s.stage === "failed" ? (
                        <XCircle className="h-3 w-3 text-rose-400" />
                      ) : s.stage === "queued" ? null : (
                        <Loader2 className="h-3 w-3 animate-spin text-white" />
                      )}
                    </span>
                  </button>
                ))}
              </div>
              {/* Voice track */}
              <div className="flex gap-0.5 h-6" aria-label="Voice track">
                {dialogues.length === 0 ? (
                  <div className="flex-1 rounded bg-white/5 text-[9px] text-slate-500 px-1 flex items-center">Voices</div>
                ) : (
                  dialogues.map((d) => {
                    const failed = d.audio_status === "failed" || (!d.audio_url && !isRunning);
                    const playing = playingLine === d.id;
                    return (
                      <button
                        key={d.id}
                        type="button"
                        aria-label={`Play line: ${d.speaker_name}`}
                        disabled={!d.audio_url}
                        title={`${d.speaker_name}: ${d.text}${d.last_error ? ` (${d.last_error})` : ""}`}
                        onClick={() => toggleLine(d)}
                        style={{
                          flexGrow: Math.max(0.3, (d.duration_seconds ?? 1) + d.pause_after_ms / 1000),
                          flexBasis: 0,
                        }}
                        className={`rounded px-1 text-[9px] text-white truncate flex items-center gap-0.5 ${
                          failed ? "bg-rose-600/80" : (speakerColor.get(d.speaker_key) ?? "bg-slate-600")
                        } ${playing ? "ring-2 ring-white" : ""} disabled:cursor-not-allowed`}
                      >
                        {d.audio_url ? (
                          playing ? <Pause className="h-2.5 w-2.5 shrink-0" /> : <Play className="h-2.5 w-2.5 shrink-0" />
                        ) : null}
                        {d.speaker_name}
                      </button>
                    );
                  })
                )}
              </div>
              {/* Music track */}
              <div
                className={`h-4 rounded text-[9px] px-1 flex items-center ${
                  musicUrl ? "bg-indigo-500/60 text-white" : "bg-white/5 text-slate-500"
                }`}
              >
                {musicUrl ? "Music · Lyria score (ducked under voices)" : "Music"}
              </div>
            </div>
          </div>
        )}
      </section>

      {status?.status === "completed" ? <CreativeFeedbackCard projectId={projectId} /> : null}
    </div>
  );
}
