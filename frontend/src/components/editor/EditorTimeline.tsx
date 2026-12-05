"use client";
/* eslint-disable @next/next/no-img-element */

import { useEffect, useMemo, useRef } from "react";
import {
  AlertTriangle,
  AudioWaveform,
  Captions,
  Eye,
  EyeOff,
  Film,
  Lock,
  Maximize2,
  Mic2,
  Music2,
  Pause,
  Play,
  Sparkles,
  Unlock,
  Volume2,
  VolumeX,
  XCircle,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { resolveBackendUrl } from "@/lib/api";
import type { AutopilotSceneProgress, CaptionChunk, DialogueItem, SoundEffectCue } from "@/types/studio";
import { type PlacedLine, SPEAKER_COLORS, timecode } from "./editorUtils";

export type TrackId = "s1" | "v2" | "v1" | "a1" | "a2" | "a3";
export interface TrackState {
  hidden: boolean;
  muted: boolean;
  locked: boolean;
}
export type TrackStates = Record<TrackId, TrackState>;

export const DEFAULT_TRACKS: TrackStates = {
  s1: { hidden: false, muted: false, locked: false },
  a3: { hidden: false, muted: false, locked: false },
  v2: { hidden: false, muted: false, locked: false },
  v1: { hidden: false, muted: false, locked: false },
  a1: { hidden: false, muted: false, locked: false },
  a2: { hidden: false, muted: false, locked: false },
};

const TRACKS: { id: TrackId; name: string; label: string; icon: React.ReactNode; height: string; audio: boolean }[] = [
  { id: "s1", name: "S1", label: "Captions", icon: <Captions className="h-3 w-3" />, height: "h-9", audio: false },
  { id: "v2", name: "V2", label: "Graphics", icon: <Sparkles className="h-3 w-3" />, height: "h-12", audio: false },
  { id: "v1", name: "V1", label: "Video", icon: <Film className="h-3 w-3" />, height: "h-20", audio: false },
  { id: "a1", name: "A1", label: "Voice", icon: <Mic2 className="h-3 w-3" />, height: "h-11", audio: true },
  { id: "a2", name: "A2", label: "Music", icon: <Music2 className="h-3 w-3" />, height: "h-11", audio: true },
  { id: "a3", name: "A3", label: "SFX", icon: <AudioWaveform className="h-3 w-3" />, height: "h-9", audio: true },
];

const HEADER_W = 148;

function hash(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) h = Math.imul(h ^ str.charCodeAt(i), 16777619);
  return h >>> 0;
}

/** Deterministic waveform as a stretched SVG path (cheap at any zoom). */
function Waveform({ seed, points = 48, className = "" }: { seed: string; points?: number; className?: string }) {
  const d = useMemo(() => {
    let h = hash(seed);
    const top: string[] = [];
    const bottom: string[] = [];
    for (let i = 0; i <= points; i++) {
      h = Math.imul(h ^ (h >>> 13), 1274126177) >>> 0;
      const env = Math.sin((i / points) * Math.PI) * 0.6 + 0.4;
      const amp = (0.25 + ((h % 1000) / 1000) * 0.75) * env * 45;
      top.push(`${i},${50 - amp}`);
      bottom.push(`${i},${50 + amp}`);
    }
    return `M0,50 L${top.join(" L")} L${points},50 L${bottom.reverse().join(" L")} Z`;
  }, [seed, points]);
  return (
    <svg viewBox={`0 0 ${points} 100`} preserveAspectRatio="none" className={className} aria-hidden="true">
      <path d={d} fill="currentColor" />
    </svg>
  );
}

function rulerStep(pps: number): { major: number; minor: number } {
  const majors = [1, 2, 5, 10, 15, 30, 60, 120];
  const major = majors.find((m) => m * pps >= 70) ?? 120;
  const minor = major / 5;
  return { major, minor: minor * pps >= 8 ? minor : major };
}

function ShotClip({
  shot,
  pps,
  selected,
  locked,
  onSelect,
}: {
  shot: AutopilotSceneProgress;
  pps: number;
  selected: boolean;
  locked: boolean;
  onSelect: () => void;
}) {
  const working = shot.stage === "keyframe" || shot.stage === "animating";
  const mg = shot.engine === "motion_graphics";
  return (
    <button
      type="button"
      title={`${shot.index}. ${shot.title} (${shot.duration.toFixed(1)}s)${shot.error ? ` — ${shot.error}` : ""}`}
      aria-label={`Shot ${shot.index}: ${shot.title}`}
      aria-pressed={selected}
      onClick={(e) => {
        e.stopPropagation();
        if (!locked) onSelect();
      }}
      style={{ left: shot.start * pps, width: Math.max(6, shot.duration * pps - 2) }}
      className={`absolute top-1 bottom-1 overflow-hidden rounded-md border text-left transition-[box-shadow,border-color] ${
        selected
          ? "border-[#fe6e58] ring-2 ring-[#fe6e58]/70 z-10"
          : shot.stage === "failed"
            ? "border-rose-500/70"
            : shot.stage === "queued"
              ? "border-dashed border-white/20"
              : mg
                ? "border-violet-400/40"
                : "border-white/15 hover:border-white/40"
      } ${mg ? "bg-violet-950/60" : "bg-slate-800/80"} ${locked ? "cursor-not-allowed" : "cursor-pointer"}`}
    >
      {shot.image_url ? (
        <img
          key={shot.image_url}
          src={resolveBackendUrl(shot.image_url)}
          alt=""
          className={`absolute inset-0 h-full w-full object-cover animate-pop-in ${
            shot.stage === "ready" ? "" : "opacity-45 saturate-50"
          }`}
        />
      ) : null}
      {working ? <span className="absolute inset-0 bg-working-stripes" /> : null}
      {working ? <span className="absolute inset-0 animate-shimmer" /> : null}
      {shot.stage === "failed" ? (
        <span className="absolute inset-0 bg-[repeating-linear-gradient(-45deg,rgba(244,63,94,0.28)_0_6px,transparent_6px_12px)]" />
      ) : null}
      <span className="absolute inset-x-0 top-0 flex items-center justify-between gap-1 px-1 pt-0.5">
        <span className="rounded bg-black/60 px-1 text-[9px] font-semibold text-white tabular-nums">{shot.index}</span>
        <span className="flex items-center gap-0.5">
          {mg ? <span className="rounded bg-violet-500/90 px-1 text-[8px] font-bold text-white">MG</span> : null}
          {shot.fallback ? <span className="rounded bg-amber-500/90 px-1 text-[8px] font-bold text-black">STILL</span> : null}
          {shot.stage === "ready" && !shot.fallback ? (
            <Play className="h-2.5 w-2.5 text-emerald-300 fill-emerald-300" />
          ) : shot.stage === "failed" ? (
            <XCircle className="h-3 w-3 text-rose-300" />
          ) : null}
        </span>
      </span>
      <span className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/85 to-transparent px-1 pt-3 pb-0.5 text-[9px] text-white truncate">
        {working ? (shot.stage === "keyframe" ? "Drawing frame…" : "Animating…") : shot.title}
      </span>
    </button>
  );
}

export interface EditorTimelineProps {
  shots: AutopilotSceneProgress[];
  lines: PlacedLine[];
  totalSeconds: number;
  time: number;
  playing: boolean;
  pps: number;
  onZoom: (pps: number) => void;
  onSeek: (t: number) => void;
  onTogglePlay: () => void;
  selectedShot: string | null;
  onSelectShot: (id: string) => void;
  playingLine: string | null;
  onToggleLine: (d: DialogueItem) => void;
  musicUrl: string | null;
  musicWorking: boolean;
  voicesWorking: boolean;
  tracks: TrackStates;
  onTracks: (t: TrackStates) => void;
  captions?: CaptionChunk[];
  sfx?: SoundEffectCue[];
  onPlaySfx?: (cue: SoundEffectCue) => void;
}

export function EditorTimeline(props: EditorTimelineProps) {
  const {
    shots,
    lines,
    totalSeconds,
    time,
    playing,
    pps,
    onZoom,
    onSeek,
    onTogglePlay,
    selectedShot,
    onSelectShot,
    playingLine,
    onToggleLine,
    musicUrl,
    musicWorking,
    voicesWorking,
    tracks,
    onTracks,
    captions = [],
    sfx = [],
    onPlaySfx,
  } = props;
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const innerRef = useRef<HTMLDivElement | null>(null);
  const width = Math.max(totalSeconds, 1) * pps + 60;

  const speakerColor = useMemo(() => {
    const map = new Map<string, (typeof SPEAKER_COLORS)[number]>();
    for (const { line } of lines) {
      if (!map.has(line.speaker_key)) map.set(line.speaker_key, SPEAKER_COLORS[map.size % SPEAKER_COLORS.length]);
    }
    return map;
  }, [lines]);

  // Keep the playhead in view while playing.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el || !playing) return;
    const x = time * pps;
    if (x < el.scrollLeft || x > el.scrollLeft + el.clientWidth - 40) {
      el.scrollLeft = Math.max(0, x - 80);
    }
  }, [time, pps, playing]);

  const seekFromPointer = (clientX: number) => {
    const rect = innerRef.current?.getBoundingClientRect();
    if (!rect) return;
    onSeek(Math.min(totalSeconds, Math.max(0, (clientX - rect.left) / pps)));
  };

  const fit = () => {
    const el = scrollRef.current;
    if (!el) return;
    onZoom(Math.max(4, Math.min(160, (el.clientWidth - 60) / Math.max(1, totalSeconds))));
  };

  const setTrack = (id: TrackId, key: keyof TrackState) =>
    onTracks({ ...tracks, [id]: { ...tracks[id], [key]: !tracks[id][key] } });

  const { major, minor } = rulerStep(pps);
  const ticks: { t: number; major: boolean }[] = [];
  for (let t = 0; t <= totalSeconds + 0.001; t += minor) {
    ticks.push({ t, major: Math.abs(t / major - Math.round(t / major)) < 1e-6 });
  }

  const v1 = shots.filter((s) => s.engine !== "motion_graphics");
  const v2 = shots.filter((s) => s.engine === "motion_graphics");
  const ready = shots.filter((s) => s.stage === "ready").length;
  const working = shots.filter((s) => s.stage === "keyframe" || s.stage === "animating").length;
  const failed = shots.filter((s) => s.stage === "failed").length;

  return (
    <section
      aria-label="Timeline"
      className="rounded-2xl border border-white/[0.08] bg-[#0c0d11] text-slate-300 overflow-hidden select-none"
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-white/[0.06] px-3 py-2">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onTogglePlay}
            aria-label={playing ? "Pause" : "Play"}
            className="h-8 w-8 rounded-lg bg-white/10 hover:bg-white/15 flex items-center justify-center text-white"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 translate-x-px" />}
          </button>
          <span className="font-mono text-sm text-white tabular-nums">{timecode(time)}</span>
          <span className="font-mono text-xs text-slate-500 tabular-nums">/ {timecode(totalSeconds)}</span>
        </div>
        <div className="flex items-center gap-3 text-[11px]">
          <span>{shots.length} shots</span>
          <span className="text-emerald-400">{ready} ready</span>
          {working ? <span className="text-[#fe6e58]">{working} in progress</span> : null}
          {failed ? <span className="text-rose-400">{failed} failed</span> : null}
          <span className="text-slate-500">{lines.length} voice lines</span>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          <button type="button" aria-label="Zoom out" onClick={() => onZoom(Math.max(4, pps / 1.4))} className="h-7 w-7 rounded-md hover:bg-white/10 flex items-center justify-center">
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <input
            type="range"
            min={4}
            max={160}
            value={Math.round(pps)}
            onChange={(e) => onZoom(Number(e.target.value))}
            aria-label="Timeline zoom"
            className="w-24 accent-[#fe6e58]"
          />
          <button type="button" aria-label="Zoom in" onClick={() => onZoom(Math.min(160, pps * 1.4))} className="h-7 w-7 rounded-md hover:bg-white/10 flex items-center justify-center">
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button type="button" onClick={fit} className="h-7 rounded-md px-2 text-[11px] hover:bg-white/10 inline-flex items-center gap-1">
            <Maximize2 className="h-3 w-3" /> Fit
          </button>
        </div>
      </div>

      <div className="flex">
        {/* Track headers */}
        <div className="shrink-0 border-r border-white/[0.06] bg-[#0f1015]" style={{ width: HEADER_W }}>
          <div className="h-7 border-b border-white/[0.06]" />
          {TRACKS.map((tr) => {
            const st = tracks[tr.id];
            return (
              <div
                key={tr.id}
                className={`${tr.height} flex items-center justify-between gap-1 border-b border-white/[0.04] px-2`}
              >
                <span className="flex items-center gap-1.5 min-w-0">
                  <span className={`rounded px-1 text-[9px] font-bold ${tr.audio ? "bg-sky-500/20 text-sky-300" : "bg-[#fe6e58]/20 text-[#fe8a75]"}`}>
                    {tr.name}
                  </span>
                  <span className="text-[11px] text-slate-400 truncate inline-flex items-center gap-1">
                    {tr.icon}
                    {tr.label}
                  </span>
                </span>
                <span className="flex items-center">
                  {tr.audio ? (
                    <button type="button" aria-label={`${st.muted ? "Unmute" : "Mute"} ${tr.label}`} onClick={() => setTrack(tr.id, "muted")} className={`h-6 w-6 rounded flex items-center justify-center hover:bg-white/10 ${st.muted ? "text-amber-400" : "text-slate-500"}`}>
                      {st.muted ? <VolumeX className="h-3 w-3" /> : <Volume2 className="h-3 w-3" />}
                    </button>
                  ) : (
                    <button type="button" aria-label={`${st.hidden ? "Show" : "Hide"} ${tr.label}`} onClick={() => setTrack(tr.id, "hidden")} className={`h-6 w-6 rounded flex items-center justify-center hover:bg-white/10 ${st.hidden ? "text-amber-400" : "text-slate-500"}`}>
                      {st.hidden ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                    </button>
                  )}
                  <button type="button" aria-label={`${st.locked ? "Unlock" : "Lock"} ${tr.label}`} onClick={() => setTrack(tr.id, "locked")} className={`h-6 w-6 rounded flex items-center justify-center hover:bg-white/10 ${st.locked ? "text-amber-400" : "text-slate-500"}`}>
                    {st.locked ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />}
                  </button>
                </span>
              </div>
            );
          })}
        </div>

        {/* Lanes */}
        <div ref={scrollRef} className="flex-1 overflow-x-auto scrollbar-thin">
          <div
            ref={innerRef}
            className="relative"
            style={{ width }}
            onPointerDown={(e) => {
              if ((e.target as HTMLElement).closest("button")) return;
              e.currentTarget.setPointerCapture(e.pointerId);
              seekFromPointer(e.clientX);
            }}
            onPointerMove={(e) => {
              if (e.currentTarget.hasPointerCapture(e.pointerId)) seekFromPointer(e.clientX);
            }}
          >
            {/* Ruler */}
            <div className="relative h-7 border-b border-white/[0.06] bg-[#0f1015] cursor-ew-resize">
              {ticks.map(({ t, major: isMajor }) => (
                <span
                  key={t.toFixed(3)}
                  className={`absolute bottom-0 w-px ${isMajor ? "h-3 bg-slate-500" : "h-1.5 bg-slate-700"}`}
                  style={{ left: t * pps }}
                >
                  {isMajor ? (
                    <span className="absolute -top-3.5 left-1 font-mono text-[9px] text-slate-500 whitespace-nowrap">
                      {timecode(t, false)}
                    </span>
                  ) : null}
                </span>
              ))}
            </div>

            {/* S1: captions (burned in from our own word alignment) */}
            <div className={`relative h-9 border-b border-white/[0.04] ${tracks.s1.hidden ? "opacity-20" : ""}`} aria-label="Caption track">
              {captions.length === 0 ? (
                <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-600">
                  Captions appear once voices are recorded
                </span>
              ) : (
                captions.map((c) => {
                  const active = time >= c.start && time < c.end;
                  return (
                    <span
                      key={`${c.start}-${c.text}`}
                      title={c.text}
                      style={{ left: c.start * pps, width: Math.max(3, (c.end - c.start) * pps - 1) }}
                      className={`absolute top-1.5 bottom-1.5 overflow-hidden rounded-sm border px-1 text-[9px] leading-[22px] font-semibold truncate transition-colors ${
                        active
                          ? "border-yellow-300 bg-yellow-300 text-black"
                          : "border-yellow-400/40 bg-yellow-400/10 text-yellow-200"
                      }`}
                    >
                      {c.text}
                    </span>
                  );
                })
              )}
            </div>

            {/* V2: graphics */}
            <div className={`relative h-12 border-b border-white/[0.04] ${tracks.v2.hidden ? "opacity-20" : ""}`}>
              {v2.length === 0 ? (
                <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-600">
                  Motion-graphics shots land here
                </span>
              ) : (
                v2.map((s) => (
                  <ShotClip key={s.scene_id} shot={s} pps={pps} selected={selectedShot === s.scene_id} locked={tracks.v2.locked} onSelect={() => onSelectShot(s.scene_id)} />
                ))
              )}
            </div>

            {/* V1: video */}
            <div className={`relative h-20 border-b border-white/[0.04] ${tracks.v1.hidden ? "opacity-20" : ""}`}>
              {shots.length === 0 ? (
                <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-600">
                  Shots appear here as soon as the shot plan is ready
                </span>
              ) : (
                v1.map((s) => (
                  <ShotClip key={s.scene_id} shot={s} pps={pps} selected={selectedShot === s.scene_id} locked={tracks.v1.locked} onSelect={() => onSelectShot(s.scene_id)} />
                ))
              )}
            </div>

            {/* A1: voice */}
            <div className={`relative h-11 border-b border-white/[0.04] ${tracks.a1.muted ? "opacity-40" : ""}`} aria-label="Voice track">
              {lines.length === 0 ? (
                voicesWorking ? (
                  <span className="absolute inset-y-1.5 left-1 right-1 rounded bg-working-stripes" />
                ) : (
                  <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-600">Voice lines</span>
                )
              ) : (
                lines.map(({ line, start, duration }) => {
                  const failed = line.audio_status === "failed";
                  const pending = !line.audio_url && !failed;
                  const playingNow = playingLine === line.id;
                  const color = speakerColor.get(line.speaker_key) ?? SPEAKER_COLORS[0];
                  return (
                    <button
                      key={line.id}
                      type="button"
                      aria-label={`Play line: ${line.speaker_name}`}
                      disabled={!line.audio_url || tracks.a1.locked}
                      title={`${line.speaker_name}: ${line.text}${line.last_error ? ` (${line.last_error})` : ""}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleLine(line);
                      }}
                      style={{ left: start * pps, width: Math.max(4, duration * pps - 1) }}
                      className={`absolute top-1 bottom-1 overflow-hidden rounded text-left text-[9px] text-white ${
                        failed ? "bg-rose-600/80" : pending ? "bg-working-stripes border border-dashed border-white/20" : color.bg
                      } ${playingNow ? `ring-2 ${color.ring}` : ""} disabled:cursor-default`}
                    >
                      {!pending && !failed ? (
                        <Waveform seed={line.id} points={24} className={`absolute inset-x-0 top-3 bottom-0.5 h-auto w-full text-white/35 ${playingNow ? "animate-pulse" : ""}`} />
                      ) : null}
                      <span className="relative flex items-center gap-0.5 px-1 pt-0.5 truncate">
                        {failed ? <AlertTriangle className="h-2.5 w-2.5 shrink-0" /> : playingNow ? <Pause className="h-2.5 w-2.5 shrink-0" /> : line.audio_url ? <Play className="h-2.5 w-2.5 shrink-0" /> : null}
                        {line.speaker_name}
                      </span>
                    </button>
                  );
                })
              )}
            </div>

            {/* A2: music */}
            <div className={`relative h-11 border-b border-white/[0.04] ${tracks.a2.muted ? "opacity-40" : ""}`}>
              {musicUrl ? (
                <div className="absolute top-1 bottom-1 left-0 rounded bg-indigo-500/45 border border-indigo-400/40 overflow-hidden animate-pop-in" style={{ width: totalSeconds * pps }}>
                  <Waveform seed="score" points={Math.max(60, Math.round(totalSeconds * 3))} className="absolute inset-0 h-full w-full text-indigo-200/45" />
                  <span className="relative px-1.5 text-[9px] text-white">Music · Lyria score (ducked under voices)</span>
                </div>
              ) : musicWorking ? (
                <div className="absolute top-1 bottom-1 left-0 rounded bg-working-stripes border border-dashed border-white/15" style={{ width: totalSeconds * pps }}>
                  <span className="px-1.5 text-[9px] text-slate-300">Composing score…</span>
                </div>
              ) : (
                <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-600">Music</span>
              )}
            </div>

            {/* A3: sound effects */}
            <div className={`relative h-9 border-b border-white/[0.04] ${tracks.a3.muted ? "opacity-30" : ""}`} aria-label="Sound effects track">
              {sfx.length === 0 ? (
                <span className="absolute left-2 top-1/2 -translate-y-1/2 text-[10px] text-slate-600">
                  Whooshes, pops and hits land here
                </span>
              ) : (
                sfx.map((cue) => (
                  <button
                    key={`${cue.sound}-${cue.at}`}
                    type="button"
                    aria-label={`Sound effect ${cue.label} at ${cue.at.toFixed(1)}s`}
                    title={`${cue.label} · ${cue.reason}`}
                    disabled={tracks.a3.locked || tracks.a3.muted}
                    onClick={(e) => {
                      e.stopPropagation();
                      onPlaySfx?.(cue);
                    }}
                    style={{ left: cue.at * pps, width: Math.max(14, cue.duration * pps) }}
                    className="absolute top-1.5 bottom-1.5 overflow-hidden rounded-sm border border-fuchsia-400/50 bg-fuchsia-500/30 px-1 text-left text-[9px] text-fuchsia-100 hover:bg-fuchsia-500/50 disabled:cursor-default animate-pop-in"
                  >
                    <span className="truncate block leading-[22px]">{cue.label}</span>
                  </button>
                ))
              )}
            </div>

            {/* Playhead */}
            <div className="pointer-events-none absolute top-0 bottom-0 z-20" style={{ left: time * pps }}>
              <span className="absolute -left-[5px] top-0 h-3 w-[11px] rounded-b-sm bg-[#fe6e58]" />
              <span className="absolute left-0 top-0 bottom-0 w-px bg-[#fe6e58] shadow-[0_0_8px_rgba(254,110,88,0.8)]" />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
