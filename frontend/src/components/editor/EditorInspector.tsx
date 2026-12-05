"use client";
/* eslint-disable @next/next/no-img-element */

import {
  AlertTriangle,
  Globe2,
  CheckCircle2,
  Clapperboard,
  Clock,
  Cpu,
  Film,
  Loader2,
  Music2,
  RefreshCw,
  Sparkles,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { formatUsd, resolveBackendUrl } from "@/lib/api";
import type {
  AutopilotCastMember,
  AutopilotSceneProgress,
  ProductionEvent,
  ProjectContext,
  ProjectCostSummary,
  ProjectDetail,
  SceneItem,
  WebKnowledge,
} from "@/types/studio";
import { EventRow } from "./EditorActivity";
import { LiveWebPanel } from "./LiveWebPanel";
import { humanDuration, secondsBetween, timecode } from "./editorUtils";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1 text-[11.5px]">
      <span className="text-slate-500 shrink-0">{label}</span>
      <span className="text-slate-200 text-right min-w-0 break-words">{children}</span>
    </div>
  );
}

function Section({ title, icon, children }: { title: string; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="border-t border-white/[0.06] pt-3">
      <h3 className="mb-1.5 flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">
        {icon}
        {title}
      </h3>
      {children}
    </section>
  );
}

const STAGE_TEXT: Record<string, { label: string; cls: string }> = {
  queued: { label: "Queued", cls: "text-slate-400" },
  keyframe: { label: "Drawing keyframe", cls: "text-[#fe6e58]" },
  animating: { label: "Animating clip", cls: "text-[#fe6e58]" },
  ready: { label: "Ready", cls: "text-emerald-400" },
  failed: { label: "Failed", cls: "text-rose-400" },
};

export function ShotInspector({
  shot,
  scene,
  events,
  now,
  busy,
  regenerating,
  onRegenerate,
  onClose,
}: {
  shot: AutopilotSceneProgress;
  scene: SceneItem | undefined;
  events: ProductionEvent[];
  now: number;
  busy: boolean;
  regenerating: boolean;
  onRegenerate: () => void;
  onClose: () => void;
}) {
  const st = STAGE_TEXT[shot.stage] ?? STAGE_TEXT.queued;
  const took = secondsBetween(shot.started_at, shot.finished_at ?? (shot.started_at ? now : null));
  const engine =
    shot.engine === "motion_graphics"
      ? "Motion graphics (Remotion)"
      : shot.fallback
        ? "Camera motion on keyframe"
        : "AI video";
  return (
    <div className="space-y-3 animate-slide-in">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-[#fe6e58]">Shot {shot.index}</p>
          <h2 className="text-sm font-semibold text-white leading-snug">{shot.title}</h2>
        </div>
        <button type="button" onClick={onClose} aria-label="Close shot inspector" className="h-7 w-7 shrink-0 rounded-md hover:bg-white/10 flex items-center justify-center text-slate-400">
          <X className="h-4 w-4" />
        </button>
      </div>
      {shot.image_url ? (
        <img src={resolveBackendUrl(shot.image_url)} alt={`Keyframe for ${shot.title}`} className="w-full rounded-lg border border-white/10 object-cover max-h-40" />
      ) : null}
      <div>
        <Row label="Status">
          <span className={`inline-flex items-center gap-1 font-semibold ${st.cls}`}>
            {shot.stage === "keyframe" || shot.stage === "animating" ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
            {st.label}
          </span>
        </Row>
        <Row label="Engine">{engine}</Row>
        {shot.model ? <Row label="Model"><span className="font-mono text-[10.5px]">{shot.model}</span></Row> : null}
        <Row label="In / out">
          <span className="font-mono">{timecode(shot.start)} → {timecode(shot.start + shot.duration)}</span>
        </Row>
        <Row label="Shot length">{shot.duration.toFixed(1)}s</Row>
        {shot.clip_seconds ? <Row label="Generated clip">{Number(shot.clip_seconds).toFixed(1)}s (trimmed to fit)</Row> : null}
        {took !== null ? <Row label={shot.finished_at ? "Production time" : "Working for"}>{humanDuration(took)}</Row> : null}
        {scene?.camera_movement ? <Row label="Camera">{scene.camera_movement}</Row> : null}
        {scene?.source_card ? (
          <Row label="Source card">
            {scene.source_url ? (
              <a href={scene.source_url} target="_blank" rel="noopener noreferrer" className="hover:underline">
                {scene.source_card}
              </a>
            ) : (
              scene.source_card
            )}
          </Row>
        ) : null}
      </div>
      {shot.error ? (
        <div className={`rounded-lg border p-2 text-[11px] flex gap-2 ${shot.stage === "failed" ? "border-rose-500/40 bg-rose-500/10 text-rose-200" : "border-amber-500/40 bg-amber-500/10 text-amber-200"}`}>
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-px" />
          <span className="break-words">{shot.error}</span>
        </div>
      ) : null}
      {shot.spoken ? (
        <Section title="Spoken in this shot" icon={<Users className="h-3 w-3" />}>
          {scene?.spoken_lines && scene.spoken_lines.length > 0 ? (
            <ul className="space-y-1.5">
              {scene.spoken_lines.map((l) => (
                <li key={l.dialogue_id} className="text-[11.5px] text-slate-300">
                  <span className="font-semibold text-white">{l.speaker_name}:</span> {l.text}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[11.5px] italic text-slate-300">&ldquo;{shot.spoken}&rdquo;</p>
          )}
        </Section>
      ) : null}
      {scene?.visual_description ? (
        <Section title="Direction" icon={<Clapperboard className="h-3 w-3" />}>
          <p className="text-[11.5px] text-slate-400 leading-relaxed line-clamp-6">{scene.visual_description}</p>
        </Section>
      ) : null}
      <Section title={`Retries & fallbacks (${events.length})`} icon={<RefreshCw className="h-3 w-3" />}>
        {events.length === 0 ? (
          <p className="text-[11px] text-slate-500">None for this shot.</p>
        ) : (
          <ul className="space-y-2">
            {[...events].reverse().map((ev, i) => (
              <EventRow key={`${ev.at}-${i}`} ev={ev} />
            ))}
          </ul>
        )}
      </Section>
      {shot.engine !== "motion_graphics" ? (
        <button
          type="button"
          onClick={onRegenerate}
          disabled={busy || regenerating || !shot.image_url}
          className="w-full h-9 rounded-lg border border-white/15 text-xs font-semibold text-white hover:border-[#fe6e58]/60 hover:bg-[#fe6e58]/10 disabled:opacity-40 disabled:pointer-events-none inline-flex items-center justify-center gap-1.5"
        >
          {regenerating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          {regenerating ? "Regenerating clip…" : "Regenerate this clip"}
        </button>
      ) : null}
    </div>
  );
}

export function ProjectInspector({
  project,
  templateName,
  shots,
  voiceSeconds,
  lineCount,
  failedLines,
  costs,
  cast,
  musicUrl,
  elapsed,
  eta,
  finalDuration,
  captionCount = 0,
  sfxCount = 0,
  captionsOn = true,
  sfxOn = true,
  creatorContext = null,
  webKnowledge = null,
  onRefreshWeb,
}: {
  project: ProjectDetail | null;
  templateName: string | null;
  shots: AutopilotSceneProgress[];
  voiceSeconds: number;
  lineCount: number;
  failedLines: number;
  costs: ProjectCostSummary | null;
  cast: AutopilotCastMember[];
  musicUrl: string | null;
  elapsed: number | null;
  eta: number | null;
  finalDuration: number | null;
  captionCount?: number;
  sfxCount?: number;
  captionsOn?: boolean;
  sfxOn?: boolean;
  creatorContext?: ProjectContext | null;
  webKnowledge?: WebKnowledge | null;
  onRefreshWeb?: () => Promise<void>;
}) {
  const videoSeconds = shots.reduce((a, s) => a + (s.duration || 0), 0);
  const ai = shots.filter((s) => s.engine !== "motion_graphics" && !s.fallback && s.stage === "ready").length;
  const mg = shots.filter((s) => s.engine === "motion_graphics" && s.stage === "ready").length;
  const stills = shots.filter((s) => s.fallback).length;
  const failed = shots.filter((s) => s.stage === "failed").length;
  const cost = costs ? Math.max(costs.actual_total_usd, costs.estimated_total_usd) : project?.estimated_cost_usd ?? 0;
  const models = costs ? Object.entries(costs.by_model).sort((a, b) => b[1] - a[1]).slice(0, 6) : [];
  return (
    <div className="space-y-3 animate-slide-in">
      <div>
        <p className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-[#fe6e58]">Project</p>
        <h2 className="text-sm font-semibold text-white leading-snug">{project?.title ?? "…"}</h2>
        {project?.additional_instructions ? (
          <p className="mt-1 text-[11px] text-slate-400 line-clamp-3">{project.additional_instructions}</p>
        ) : null}
      </div>
      <div>
        <Row label="Template">{templateName ?? "AI decides"}</Row>
        <Row label="Format">{project?.output_format ?? "—"}</Row>
        <Row label="Language">{project?.language ?? "—"}</Row>
        <Row label="Target length">{project ? humanDuration(project.target_duration_seconds) : "—"}</Row>
      </div>

      {creatorContext && (creatorContext.images.length || creatorContext.reference_urls.length) ? (
        <Section title="Creator context" icon={<Globe2 className="h-3 w-3" />}>
          {creatorContext.images.length ? (
            <ul className="mb-2 grid grid-cols-3 gap-1.5" aria-label="Reference images">
              {creatorContext.images.map((img) => (
                <li key={img.id} className="relative overflow-hidden rounded-md border border-white/10" title={img.description || img.filename}>
                  <img src={resolveBackendUrl(img.file_url)} alt={img.filename} className="aspect-square w-full object-cover" />
                  <span className="absolute bottom-0 inset-x-0 bg-black/70 px-1 text-[9px] capitalize text-white">{img.role}</span>
                </li>
              ))}
            </ul>
          ) : null}
          {creatorContext.reference_urls.map((url) => {
            const src = creatorContext.sources.find((s) => s.kind === "website" && s.ref.replace(/\/$/, "") === url.replace(/\/$/, ""))
              ?? creatorContext.sources.find((s) => s.kind === "website" && url.includes(s.ref.replace(/^https?:\/\//, "")));
            return (
              <div key={url} className="flex items-start gap-1.5 py-0.5 text-[11px]">
                {src ? (
                  src.ok ? <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-400" /> : <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-amber-400" />
                ) : (
                  <Loader2 className="mt-0.5 h-3 w-3 shrink-0 text-slate-500" />
                )}
                <span className="min-w-0">
                  <span className="block truncate text-slate-200">{src?.title || url.replace(/^https?:\/\//, "")}</span>
                  <span className="block text-slate-500 truncate">{src ? src.detail : "Read when production starts"}</span>
                </span>
              </div>
            );
          })}
          {creatorContext.brief ? (
            <details className="mt-1.5 text-[11px] text-slate-400">
              <summary className="cursor-pointer text-slate-300">Brief the studio is following</summary>
              <p className="mt-1 whitespace-pre-wrap leading-relaxed">{creatorContext.brief}</p>
            </details>
          ) : null}
        </Section>
      ) : null}

      {webKnowledge && onRefreshWeb && (webKnowledge.wanted || webKnowledge.items.length || webKnowledge.mode !== "off") ? (
        <LiveWebPanel knowledge={webKnowledge} onRefresh={onRefreshWeb} />
      ) : null}

      <Section title="Timing" icon={<Clock className="h-3 w-3" />}>
        <Row label="Elapsed">{elapsed !== null ? humanDuration(elapsed) : "—"}</Row>
        <Row label="Estimated remaining">{eta !== null ? `~${humanDuration(eta)}` : "—"}</Row>
        <Row label="Picture (shots)">{videoSeconds ? `${videoSeconds.toFixed(1)}s` : "—"}</Row>
        <Row label="Voice">{voiceSeconds ? `${voiceSeconds.toFixed(1)}s · ${lineCount} lines` : "—"}</Row>
        {failedLines ? <Row label="Failed lines"><span className="text-rose-400">{failedLines}</span></Row> : null}
        {finalDuration ? <Row label="Final cut">{finalDuration.toFixed(1)}s</Row> : null}
      </Section>

      <Section title="Post-production" icon={<Sparkles className="h-3 w-3" />}>
        <Row label="Captions (S1)">
          {captionCount ? `${captionCount} chunks · ${captionsOn ? "burned in, yellow word" : "off"}` : "—"}
        </Row>
        <Row label="Sound effects (A3)">
          {sfxCount ? `${sfxCount} cues · ${sfxOn ? "mixed in" : "muted"}` : "—"}
        </Row>
        <Row label="Lip-sync">Word-timed from the voice track</Row>
      </Section>

      <Section title="Shots" icon={<Film className="h-3 w-3" />}>
        <div className="grid grid-cols-4 gap-1.5 text-center">
          {[
            { n: ai, l: "AI video", c: "text-emerald-400" },
            { n: mg, l: "Graphics", c: "text-violet-300" },
            { n: stills, l: "Stills", c: "text-amber-300" },
            { n: failed, l: "Failed", c: "text-rose-400" },
          ].map((x) => (
            <div key={x.l} className="rounded-lg bg-white/[0.04] py-1.5">
              <div className={`font-bricolage text-base font-bold tabular-nums ${x.c}`}>{x.n}</div>
              <div className="text-[9.5px] text-slate-500">{x.l}</div>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Cost" icon={<Wallet className="h-3 w-3" />}>
        <Row label="Total so far"><span className="font-semibold">{formatUsd(cost)}</span></Row>
        {models.map(([m, v]) => (
          <Row key={m} label={m}><span className="font-mono text-[10.5px]">{formatUsd(v)}</span></Row>
        ))}
      </Section>

      <Section title={`Cast (${cast.length})`} icon={<Users className="h-3 w-3" />}>
        {cast.length === 0 ? (
          <p className="text-[11px] text-slate-500">Characters are invented for each video.</p>
        ) : (
          <ul className="space-y-1.5">
            {cast.map((c) => (
              <li key={c.id} className="flex items-center gap-2 animate-slide-in">
                {c.image_url ? (
                  <img src={resolveBackendUrl(c.image_url)} alt={c.name} className="h-8 w-8 rounded-md object-cover" />
                ) : (
                  <span className="h-8 w-8 rounded-md bg-[#fe6e58]/15 text-[#fe6e58] flex items-center justify-center text-xs font-bold">
                    {c.name.slice(0, 1)}
                  </span>
                )}
                <div className="min-w-0 text-[11px]">
                  <div className="font-semibold text-white truncate">{c.name}</div>
                  <div className="text-slate-500 truncate">
                    {c.on_camera ? c.role : `${c.role} (voice only)`} · {c.voice_id ?? "—"}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Score" icon={<Music2 className="h-3 w-3" />}>
        {musicUrl ? (
          <audio controls src={resolveBackendUrl(musicUrl)} className="w-full h-8" />
        ) : (
          <p className="text-[11px] text-slate-500">The Lyria score is composed while shots animate.</p>
        )}
      </Section>

      <Section title="Engines" icon={<Cpu className="h-3 w-3" />}>
        <p className="text-[11px] text-slate-500 leading-relaxed">
          <Sparkles className="inline h-3 w-3 mr-1" />
          Gemini writes and directs, Gemini TTS voices, Nano Banana draws keyframes, Omni animates,
          Lyria scores, Remotion renders graphics and FFmpeg cuts the final edit.
        </p>
      </Section>
      {shots.length > 0 && failed === 0 && shots.every((s) => s.stage === "ready") ? (
        <p className="flex items-center gap-1.5 text-[11px] text-emerald-400">
          <CheckCircle2 className="h-3.5 w-3.5" /> Every shot is ready.
        </p>
      ) : null}
    </div>
  );
}
