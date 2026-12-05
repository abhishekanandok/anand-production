import type {
  AssetDetail,
  AutopilotSceneProgress,
  AutopilotStatusResponse,
  DialogueItem,
  ProductionEvent,
  SceneItem,
} from "@/types/studio";

export const PIPELINE_STEPS: { id: string; label: string; hint: string }[] = [
  { id: "youtube_trend_strategy", label: "Hook & angle", hint: "Finding the angle that makes people watch" },
  { id: "research", label: "Research", hint: "Gathering and checking facts" },
  { id: "script", label: "Script", hint: "Writing the dialogue" },
  { id: "voice_and_alignment", label: "Cast & voices", hint: "Casting characters, recording every line" },
  { id: "storyboard", label: "Shot plan", hint: "Locking each shot to its lines" },
  { id: "visual_assets", label: "Animate shots", hint: "Keyframes, AI clips, motion graphics, music" },
  { id: "rendering", label: "Final edit", hint: "Cutting, mixing and encoding" },
  { id: "metadata", label: "Title & SEO", hint: "Title, description and tags" },
];

export const SPEAKER_COLORS = [
  { bg: "bg-sky-500/75", ring: "ring-sky-300", dot: "bg-sky-400" },
  { bg: "bg-pink-500/75", ring: "ring-pink-300", dot: "bg-pink-400" },
  { bg: "bg-amber-500/75", ring: "ring-amber-300", dot: "bg-amber-400" },
  { bg: "bg-emerald-500/75", ring: "ring-emerald-300", dot: "bg-emerald-400" },
  { bg: "bg-violet-500/75", ring: "ring-violet-300", dot: "bg-violet-400" },
  { bg: "bg-orange-500/75", ring: "ring-orange-300", dot: "bg-orange-400" },
];

/** 83.4 -> "01:23.4" */
export function timecode(sec: number, tenths = true): string {
  const s = Math.max(0, sec);
  const m = Math.floor(s / 60);
  const rest = s - m * 60;
  const whole = Math.floor(rest);
  const base = `${String(m).padStart(2, "0")}:${String(whole).padStart(2, "0")}`;
  return tenths ? `${base}.${Math.floor((rest - whole) * 10)}` : base;
}

/** 754 -> "12m 34s", 42 -> "42s" */
export function humanDuration(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  if (s < 60) return `${s}s`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}h ${m}m`;
  return r ? `${m}m ${r}s` : `${m}m`;
}

export function secondsBetween(a?: string | null, b?: string | number | null): number | null {
  if (!a) return null;
  const start = Date.parse(a);
  const end = typeof b === "number" ? b : b ? Date.parse(b) : NaN;
  if (Number.isNaN(start) || Number.isNaN(end)) return null;
  return Math.max(0, (end - start) / 1000);
}

/** Shot list: live autopilot progress first, otherwise rebuilt from storyboard + assets. */
export function buildShots(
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
      model: clip?.model ?? null,
      clip_seconds: clip?.duration_seconds ?? null,
      engine: /remotion/i.test(`${clip?.provider ?? ""} ${clip?.model ?? ""}`)
        ? "motion_graphics"
        : "ai_video",
    };
  });
}

export interface PlacedLine {
  line: DialogueItem;
  start: number;
  duration: number;
}

/**
 * Voice lines on the timeline. Shots are voice-locked (each shot = its lines + pauses), so lines
 * are laid out inside their shot in order; lines whose shot is unknown fall back to running time.
 */
export function placeLines(
  dialogues: DialogueItem[],
  scenes: SceneItem[],
  shots: AutopilotSceneProgress[]
): PlacedLine[] {
  const shotStart = new Map(shots.map((s) => [s.scene_id, s.start]));
  const lineShot = new Map<string, string>();
  for (const sc of scenes) {
    for (const l of sc.spoken_lines ?? []) lineShot.set(l.dialogue_id, sc.id);
    for (const id of sc.dialogue_ids ?? []) if (!lineShot.has(id)) lineShot.set(id, sc.id);
  }
  const cursorByShot = new Map<string, number>();
  let running = 0;
  return [...dialogues]
    .sort((a, b) => a.order_index - b.order_index)
    .map((d) => {
      const duration = Math.max(0.3, d.duration_seconds ?? 1.5);
      const pause = (d.pause_after_ms ?? 0) / 1000;
      const sid = lineShot.get(d.id);
      let start: number;
      if (sid && shotStart.has(sid)) {
        start = cursorByShot.get(sid) ?? shotStart.get(sid) ?? running;
        cursorByShot.set(sid, start + duration + pause);
      } else {
        start = running;
      }
      running = Math.max(running, start + duration + pause);
      return { line: d, start, duration };
    });
}

export function eventsForShot(events: ProductionEvent[], title: string): ProductionEvent[] {
  const needle = `'${title}'`;
  return events.filter((e) => e.label.includes(needle));
}

/**
 * Remaining time. While shots are being animated it uses the measured time per shot and the
 * parallelism; otherwise it extrapolates from overall progress.
 */
export function estimateRemaining(
  status: AutopilotStatusResponse | null,
  shots: AutopilotSceneProgress[],
  now: number
): number | null {
  if (!status || !(status.status === "running" || status.status === "queued")) return null;
  const elapsed = secondsBetween(status.started_at, now);
  if (status.current_step === "visual_assets" && shots.length > 0) {
    const done = shots.filter((s) => s.stage === "ready" || s.stage === "failed");
    const times = done
      .map((s) => secondsBetween(s.started_at, s.finished_at))
      .filter((x): x is number => x !== null && x > 0);
    const remaining = shots.length - done.length;
    if (times.length > 0) {
      const avg = times.reduce((a, b) => a + b, 0) / times.length;
      const working = shots.filter((s) => s.stage === "keyframe" || s.stage === "animating").length;
      const lanes = Math.max(1, Math.min(8, working || 8));
      return Math.ceil(remaining / lanes) * avg + 90; // + final edit
    }
  }
  const pct = status.progress_pct ?? 0;
  if (elapsed !== null && pct >= 5 && pct < 100) return (elapsed * (100 - pct)) / pct;
  return null;
}
