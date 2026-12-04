"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AudioLines,
  Captions,
  CheckCircle2,
  Clapperboard,
  Download,
  Film,
  Loader2,
  Play,
  Sparkles,
  UserCheck,
  Video,
} from "lucide-react";
import { formatDuration, resolveBackendUrl, studioApi } from "@/lib/api";
import type {
  AssetDetail,
  AutopilotStatusResponse,
  DialogueItem,
  ExportItem,
  ProjectDetail,
  SceneItem,
} from "@/types/studio";

function engineBadge(scene: SceneItem): {
  label: string;
  chipClass: string;
  trackClass: string;
} {
  const vt = scene.visual_type;
  if (vt === "character_animation") {
    return {
      label: "3D Speaking Host",
      chipClass: "border-[#fe6e58]/45 bg-[#fe6e58]/15 text-[#fe6e58]",
      trackClass: "border-[#fe6e58]/45 bg-[#fe6e58]/16",
    };
  }
  if (vt === "blender_3d") {
    return {
      label: scene.blender_template ? `Blender 3D · ${scene.blender_template}` : "Blender 3D",
      chipClass: "border-purple-500/40 bg-purple-500/15 text-purple-600 dark:text-purple-300",
      trackClass: "border-purple-500/40 bg-purple-500/14",
    };
  }
  if (
    vt === "remotion_motion_graphics" ||
    vt === "infographic" ||
    vt === "data_visualization" ||
    vt === "timeline_animation" ||
    vt === "map_animation" ||
    vt === "ui_demo"
  ) {
    return {
      label: "Motion Graphics",
      chipClass: "border-sky-500/40 bg-sky-500/15 text-sky-600 dark:text-sky-300",
      trackClass: "border-sky-500/40 bg-sky-500/14",
    };
  }
  return {
    label: "Cinematic Motion",
    chipClass: "border-emerald-500/40 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
    trackClass: "border-emerald-500/35 bg-emerald-500/12",
  };
}

function formatTimecode(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function VideoEditorWorkspace({
  project,
  autopilot,
}: {
  project: ProjectDetail;
  autopilot: AutopilotStatusResponse | null;
}) {
  const [scenes, setScenes] = useState<SceneItem[]>([]);
  const [dialogues, setDialogues] = useState<DialogueItem[]>([]);
  const [assets, setAssets] = useState<AssetDetail[]>([]);
  const [exportsList, setExportsList] = useState<ExportItem[]>([]);
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);
  const [monitorMode, setMonitorMode] = useState<"final" | "scene">("scene");

  const refreshTimeline = useCallback(async () => {
    const [sbRes, dlgRes, assetRes, renderRes] = await Promise.all([
      studioApi.getStoryboard(project.id).catch(() => null),
      studioApi.listDialogues(project.id).catch(() => null),
      studioApi.listProjectAssets(project.id).catch(() => null),
      studioApi.listProjectRenders(project.id).catch(() => null),
    ]);
    if (sbRes?.scenes) setScenes(sbRes.scenes);
    if (dlgRes?.items) setDialogues(dlgRes.items);
    if (assetRes?.items) setAssets(assetRes.items);
    if (renderRes?.exports) setExportsList(renderRes.exports);
  }, [project.id]);

  // Live sync timeline tracks whenever Auto Mode progresses across steps or logs scenes
  const syncSignature = `${autopilot?.status ?? ""}:${autopilot?.current_step ?? ""}:${
    autopilot?.completed_steps.length ?? 0
  }:${autopilot?.detail ?? ""}:${autopilot?.export_id ?? ""}`;

  useEffect(() => {
    let active = true;
    void Promise.all([
      studioApi.getStoryboard(project.id).catch(() => null),
      studioApi.listDialogues(project.id).catch(() => null),
      studioApi.listProjectAssets(project.id).catch(() => null),
      studioApi.listProjectRenders(project.id).catch(() => null),
    ]).then(([sbRes, dlgRes, assetRes, renderRes]) => {
      if (!active) return;
      if (sbRes?.scenes) setScenes(sbRes.scenes);
      if (dlgRes?.items) setDialogues(dlgRes.items);
      if (assetRes?.items) setAssets(assetRes.items);
      if (renderRes?.exports) setExportsList(renderRes.exports);
    });
    return () => {
      active = false;
    };
  }, [project.id, syncSignature]);

  // Also gently poll assets/scenes every 4s while actively generating visuals so timeline updates live
  useEffect(() => {
    if (autopilot?.status !== "running") return;
    const timer = window.setInterval(() => {
      void refreshTimeline();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [autopilot?.status, refreshTimeline]);

  // Map scene -> latest video (.mp4) and latest image asset
  const sceneMedia = useMemo(() => {
    const byScene: Record<string, { video?: AssetDetail; image?: AssetDetail }> = {};
    for (const asset of assets) {
      if (!asset.scene_id) continue;
      const cur = byScene[asset.scene_id] || {};
      const mime = (asset.mime_type || "").toLowerCase();
      if (mime.startsWith("video/") && !cur.video) {
        cur.video = asset;
      } else if (mime.startsWith("image/") && !cur.image) {
        cur.image = asset;
      }
      byScene[asset.scene_id] = cur;
    }
    return byScene;
  }, [assets]);

  const latestFinalExport = useMemo(() => {
    const nonPreview = exportsList.find((e) => !e.is_preview);
    return nonPreview || exportsList[0] || null;
  }, [exportsList]);

  const finalDownloadPath =
    autopilot?.export_url || latestFinalExport?.file_url || null;

  // Auto-switch monitor to Final MP4 once completed, or follow active/latest animated scene
  const effectiveSelectedScene = useMemo(() => {
    if (selectedSceneId) {
      const found = scenes.find((s) => s.id === selectedSceneId);
      if (found) return found;
    }
    // Find latest scene with video or matching running index
    for (let i = scenes.length - 1; i >= 0; i -= 1) {
      const m = sceneMedia[scenes[i].id];
      if (m?.video || m?.image) return scenes[i];
    }
    return scenes[0] || null;
  }, [scenes, selectedSceneId, sceneMedia]);

  const showFinalInMonitor =
    monitorMode === "final" || (Boolean(finalDownloadPath) && !selectedSceneId);

  // Detect which scene # is currently animating from autopilot.detail
  const activeAnimatingIndex = useMemo(() => {
    if (autopilot?.status !== "running" || !autopilot?.detail) return -1;
    const m = autopilot.detail.match(/Scene\s+(\d+)\//i);
    return m ? Number(m[1]) - 1 : -1;
  }, [autopilot]);

  const totalTimelineSeconds = useMemo(
    () =>
      Math.max(
        10,
        scenes.reduce((acc, s) => acc + Math.max(2, s.duration_seconds || 4), 0)
      ),
    [scenes]
  );

  const selectedMedia = effectiveSelectedScene
    ? sceneMedia[effectiveSelectedScene.id]
    : undefined;

  const selectedDialogues = useMemo(() => {
    if (!effectiveSelectedScene) return [];
    const byIds = dialogues.filter((d) =>
      effectiveSelectedScene.dialogue_ids?.includes(d.id)
    );
    if (byIds.length > 0) return byIds;
    return dialogues.filter((d) => d.section_id === effectiveSelectedScene.section_id);
  }, [dialogues, effectiveSelectedScene]);

  const rulerMarks = useMemo(() => {
    const step = totalTimelineSeconds > 120 ? 15 : totalTimelineSeconds > 45 ? 10 : 5;
    const marks: number[] = [];
    for (let t = 0; t <= totalTimelineSeconds; t += step) {
      marks.push(t);
    }
    return marks;
  }, [totalTimelineSeconds]);

  return (
    <div className="space-y-4">
      {/* Main NLE Workspace Grid: Monitor + Scene Continuity Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left/Center Live Monitor */}
        <div className="lg:col-span-8 glass-surface p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 font-bricolage font-semibold text-foreground">
                <Film className="h-4 w-4 text-[#fe6e58]" />
                Live Video Monitor
              </span>
              {autopilot?.status === "running" ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#fe6e58]/14 border border-[#fe6e58]/35 px-2.5 py-0.5 text-[11px] font-medium text-[#fe6e58]">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  {autopilot.stage_label || "Producing..."}
                </span>
              ) : finalDownloadPath ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/14 border border-emerald-500/35 px-2.5 py-0.5 text-[11px] font-medium text-emerald-600 dark:text-emerald-300">
                  <CheckCircle2 className="h-3 w-3" />
                  Final Cut Ready
                </span>
              ) : null}
            </div>

            <div className="flex items-center gap-2">
              {finalDownloadPath ? (
                <div className="inline-flex rounded-full border border-border bg-card/70 p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedSceneId(null);
                      setMonitorMode("final");
                    }}
                    className={`rounded-full px-3 py-1 transition ${
                      showFinalInMonitor
                        ? "bg-[#fe6e58] text-white font-semibold"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    Final Video
                  </button>
                  <button
                    type="button"
                    onClick={() => setMonitorMode("scene")}
                    className={`rounded-full px-3 py-1 transition ${
                      !showFinalInMonitor
                        ? "bg-[#fe6e58] text-white font-semibold"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    Scene Clip
                  </button>
                </div>
              ) : null}
              {finalDownloadPath ? (
                <a
                  href={resolveBackendUrl(finalDownloadPath)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500 hover:bg-emerald-400 px-3.5 py-1 text-[11px] font-semibold text-white shadow-sm transition"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download MP4
                </a>
              ) : null}
            </div>
          </div>

          {/* 16:9 Monitor Viewport */}
          <div className="relative aspect-video w-full overflow-hidden rounded-2xl border border-border bg-[#070a12] flex items-center justify-center">
            {showFinalInMonitor && finalDownloadPath ? (
              <video
                key={finalDownloadPath}
                src={resolveBackendUrl(finalDownloadPath)}
                controls
                playsInline
                className="h-full w-full object-contain"
              />
            ) : selectedMedia?.video ? (
              <video
                key={selectedMedia.video.id}
                src={resolveBackendUrl(selectedMedia.video.file_url)}
                controls
                autoPlay
                loop
                muted
                playsInline
                className="h-full w-full object-contain"
              />
            ) : selectedMedia?.image ? (
              <img
                key={selectedMedia.image.id}
                src={resolveBackendUrl(selectedMedia.image.file_url)}
                alt={effectiveSelectedScene?.title || "Scene frame"}
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="text-center px-6 py-8 space-y-2.5 max-w-md">
                {autopilot?.status === "running" ? (
                  <Loader2 className="h-9 w-9 text-[#fe6e58] animate-spin mx-auto" />
                ) : (
                  <Video className="h-9 w-9 text-[#fe6e58]/80 mx-auto" />
                )}
                <div className="font-bricolage text-base font-semibold text-white">
                  {effectiveSelectedScene
                    ? `Scene #${effectiveSelectedScene.order_index}: ${effectiveSelectedScene.title}`
                    : autopilot?.status === "running"
                      ? autopilot.stage_label
                      : "Waiting to Produce Video"}
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  {effectiveSelectedScene?.visual_description ||
                    autopilot?.detail ||
                    "As soon as scenes animate, click any track clip below to preview it live here."}
                </p>
              </div>
            )}

            {/* Live Overlay Caption / Scene HUD */}
            {!showFinalInMonitor && effectiveSelectedScene ? (
              <div className="pointer-events-none absolute inset-x-3 bottom-3 flex flex-col gap-1.5">
                {selectedDialogues[0]?.text ? (
                  <div className="mx-auto max-w-xl rounded-xl bg-black/70 px-3.5 py-1.5 text-center text-xs font-medium text-white backdrop-blur-md border border-white/15">
                    <span className="text-[#fe6e58] font-semibold mr-1.5">
                      {selectedDialogues[0].speaker_name}:
                    </span>
                    {selectedDialogues[0].text}
                  </div>
                ) : effectiveSelectedScene.on_screen_text ? (
                  <div className="mx-auto rounded-xl bg-black/70 px-3.5 py-1.5 text-xs font-semibold text-white backdrop-blur-md border border-white/15">
                    {effectiveSelectedScene.on_screen_text}
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>

        {/* Right Scene & Continuity Inspector */}
        <div className="lg:col-span-4 glass-surface p-4 flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bricolage font-semibold text-foreground flex items-center gap-1.5">
                <Sparkles className="h-4 w-4 text-[#fe6e58]" />
                Scene Inspector
              </span>
              <span className="rounded-full border border-border bg-card/70 px-2.5 py-0.5 text-[11px] text-muted-foreground">
                {scenes.length} scenes · {formatDuration(totalTimelineSeconds)}
              </span>
            </div>

            {effectiveSelectedScene ? (
              <div className="space-y-3 text-xs">
                <div className="rounded-2xl border border-border bg-card/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground truncate">
                      #{effectiveSelectedScene.order_index} {effectiveSelectedScene.title}
                    </span>
                    <span className="shrink-0 text-[11px] text-muted-foreground">
                      {effectiveSelectedScene.duration_seconds}s
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                        engineBadge(effectiveSelectedScene).chipClass
                      }`}
                    >
                      {engineBadge(effectiveSelectedScene).label}
                    </span>
                    <span className="rounded-full border border-border bg-muted/50 px-2 py-0.5 text-[10px] text-muted-foreground">
                      {effectiveSelectedScene.camera_movement || "Push-in"}
                    </span>
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    {effectiveSelectedScene.visual_description}
                  </p>
                </div>

                {effectiveSelectedScene.character_reference ||
                effectiveSelectedScene.characters?.length > 0 ? (
                  <div className="rounded-2xl border border-[#fe6e58]/30 bg-[#fe6e58]/8 p-3 space-y-1">
                    <div className="text-[11px] font-semibold text-foreground flex items-center gap-1.5">
                      <UserCheck className="h-3.5 w-3.5 text-[#fe6e58]" />
                      Character Continuity
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {effectiveSelectedScene.characters?.join(", ") || "Cast"}{" "}
                      {effectiveSelectedScene.character_reference
                        ? `· ${effectiveSelectedScene.character_reference}`
                        : ""}
                    </div>
                  </div>
                ) : null}

                {selectedDialogues.length > 0 ? (
                  <div className="rounded-2xl border border-border bg-card/70 p-3 space-y-2">
                    <div className="text-[11px] font-semibold text-foreground flex items-center gap-1.5">
                      <AudioLines className="h-3.5 w-3.5 text-[#fe6e58]" />
                      Spoken Voice ({selectedDialogues[0].speaker_name})
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      “{selectedDialogues[0].text}”
                    </p>
                    {selectedDialogues[0].audio_url ? (
                      <audio
                        src={resolveBackendUrl(selectedDialogues[0].audio_url)}
                        controls
                        className="w-full h-8"
                      />
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : (
              <div className="rounded-2xl border border-dashed border-border p-4 text-xs text-muted-foreground">
                Scene details, 3D/motion animation engines, and dialogue lines appear here automatically as Auto Mode plans your video.
              </div>
            )}
          </div>

          <div className="rounded-xl border border-border bg-card/60 px-3 py-2 text-[11px] text-muted-foreground flex items-center justify-between">
            <span>Style: {project.content_style}</span>
            <span>{project.output_format}</span>
          </div>
        </div>
      </div>

      {/* Bottom Live Multi-Track Video Editor Timeline */}
      <div className="glass-surface p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs">
            <Clapperboard className="h-4 w-4 text-[#fe6e58]" />
            <span className="font-bricolage font-semibold text-foreground">
              Live Multi-Track Timeline
            </span>
            <span className="text-[11px] text-muted-foreground">
              Click any clip to inspect or play in monitor
            </span>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
            <span>{scenes.length} visual clips</span>
            <span>{dialogues.length} voice lines</span>
            {latestFinalExport ? (
              <span className="text-emerald-600 dark:text-emerald-300 font-medium">
                {latestFinalExport.resolution} · {Math.round(latestFinalExport.duration_seconds)}s
              </span>
            ) : null}
          </div>
        </div>

        {scenes.length === 0 && dialogues.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-border p-6 text-center text-xs text-muted-foreground">
            Timeline tracks (`V1 Video &amp; 3D Animation`, `A1 Voice &amp; Dialogue`, `T1 Captions`) populate live as scenes are planned and rendered.
          </div>
        ) : (
          <div className="overflow-x-auto pb-2">
            <div className="min-w-[720px] space-y-2">
              {/* Time Ruler */}
              <div className="flex items-center gap-2 text-[10px] font-mono text-muted-foreground pl-24">
                <div className="relative h-5 flex-1 border-b border-border flex items-center justify-between">
                  {rulerMarks.map((sec) => (
                    <span key={sec}>{formatTimecode(sec)}</span>
                  ))}
                </div>
              </div>

              {/* Track V1: Video & 3D Animation */}
              <div className="flex items-stretch gap-2">
                <div className="w-22 shrink-0 flex items-center gap-1.5 rounded-xl border border-border bg-card/70 px-2.5 py-2 text-[11px] font-semibold text-foreground">
                  <Play className="h-3 w-3 text-[#fe6e58]" />
                  V1 Video
                </div>
                <div className="flex-1 flex items-stretch gap-1.5">
                  {scenes.map((sc, idx) => {
                    const meta = engineBadge(sc);
                    const media = sceneMedia[sc.id];
                    const isSelected = effectiveSelectedScene?.id === sc.id && !showFinalInMonitor;
                    const isAnimatingNow = idx === activeAnimatingIndex;
                    const hasVideo = Boolean(media?.video);
                    const hasImage = Boolean(media?.image);
                    const widthPx = Math.max(96, Math.round((sc.duration_seconds || 4) * 26));

                    return (
                      <button
                        key={sc.id}
                        type="button"
                        onClick={() => {
                          setSelectedSceneId(sc.id);
                          setMonitorMode("scene");
                        }}
                        style={{ width: `${widthPx}px` }}
                        className={`shrink-0 rounded-xl border p-2 text-left transition ${
                          meta.trackClass
                        } ${
                          isSelected
                            ? "ring-2 ring-[#fe6e58] shadow-md"
                            : "hover:brightness-105"
                        }`}
                      >
                        <div className="flex items-center justify-between gap-1 text-[10px] font-semibold text-foreground">
                          <span className="truncate">
                            #{sc.order_index} {sc.title}
                          </span>
                          {isAnimatingNow ? (
                            <Loader2 className="h-3 w-3 text-[#fe6e58] animate-spin shrink-0" />
                          ) : hasVideo ? (
                            <CheckCircle2 className="h-3 w-3 text-emerald-500 shrink-0" />
                          ) : hasImage ? (
                            <span className="h-2 w-2 rounded-full bg-amber-400 shrink-0" />
                          ) : null}
                        </div>
                        <div className="flex items-center justify-between text-[10px] text-muted-foreground mt-1">
                          <span className="truncate">{meta.label}</span>
                          <span className="shrink-0">{sc.duration_seconds}s</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Track A1: Voice & Dialogue */}
              {dialogues.length > 0 ? (
                <div className="flex items-stretch gap-2">
                  <div className="w-22 shrink-0 flex items-center gap-1.5 rounded-xl border border-border bg-card/70 px-2.5 py-2 text-[11px] font-semibold text-foreground">
                    <AudioLines className="h-3 w-3 text-emerald-500" />
                    A1 Voice
                  </div>
                  <div className="flex-1 flex items-stretch gap-1.5">
                    {dialogues.map((d) => {
                      const dur = d.duration_seconds || 3;
                      const widthPx = Math.max(88, Math.round(dur * 26));
                      const hasAudio = Boolean(d.audio_url);
                      const hasWords = Boolean(d.word_timings && d.word_timings.length > 0);
                      return (
                        <div
                          key={d.id}
                          style={{ width: `${widthPx}px` }}
                          className={`shrink-0 rounded-xl border px-2 py-1.5 text-[10px] ${
                            hasAudio
                              ? "border-emerald-500/35 bg-emerald-500/10 text-foreground"
                              : "border-border bg-muted/40 text-muted-foreground"
                          }`}
                          title={d.text}
                        >
                          <div className="flex items-center justify-between gap-1 font-semibold">
                            <span className="truncate">{d.speaker_name}</span>
                            <span>{Math.round(dur)}s</span>
                          </div>
                          <div className="truncate text-muted-foreground mt-0.5">
                            {hasWords ? "Synced ✓ · " : ""}
                            {d.text}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : null}

              {/* Track T1: Word-Synced Captions */}
              {dialogues.some((d) => d.word_timings && d.word_timings.length > 0) ? (
                <div className="flex items-stretch gap-2">
                  <div className="w-22 shrink-0 flex items-center gap-1.5 rounded-xl border border-border bg-card/70 px-2.5 py-2 text-[11px] font-semibold text-foreground">
                    <Captions className="h-3 w-3 text-sky-500" />
                    T1 Text
                  </div>
                  <div className="flex-1 flex items-stretch gap-1.5">
                    {dialogues.map((d) => {
                      const dur = d.duration_seconds || 3;
                      const widthPx = Math.max(88, Math.round(dur * 26));
                      return (
                        <div
                          key={`${d.id}-cap`}
                          style={{ width: `${widthPx}px` }}
                          className="shrink-0 rounded-xl border border-sky-500/30 bg-sky-500/10 px-2 py-1.5 text-[10px] text-foreground truncate"
                          title={d.text}
                        >
                          {d.text}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
