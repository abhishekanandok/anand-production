"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Clapperboard,
  Clock,
  Lock,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Trash2,
  Unlock,
} from "lucide-react";
import { ApiClientError, formatDuration, formatUsd, resolveBackendUrl, studioApi } from "@/lib/api";
import {
  CAMERA_MOVEMENTS,
  SCENE_VISUAL_TYPES,
  type DialogueItem,
  type SceneItem,
  type SceneVisualType,
  type StoryboardDocument,
} from "@/types/studio";

function visualTypeBadge(vtype: SceneVisualType): string {
  switch (vtype) {
    case "blender_3d":
      return "bg-indigo-500/20 text-indigo-300 border-indigo-500/40";
    case "ai_video":
      return "bg-cyan-500/20 text-cyan-300 border-cyan-500/40";
    case "character_animation":
      return "bg-emerald-500/20 text-emerald-300 border-emerald-500/40";
    case "meme_reaction":
      return "bg-amber-500/20 text-amber-300 border-amber-500/40";
    default:
      return "bg-slate-700/40 text-slate-200 border-slate-600/50";
  }
}

export function StoryboardPanel({
  projectId,
  mode = "storyboard",
  onStoryboardApproved,
}: {
  projectId: string;
  mode?: "storyboard" | "timeline";
  onStoryboardApproved?: () => void;
}) {
  const [storyboard, setStoryboard] = useState<StoryboardDocument | null>(null);
  const [scenes, setScenes] = useState<SceneItem[]>([]);
  const [dialoguesById, setDialoguesById] = useState<Record<string, DialogueItem>>({});
  const [feedbackDrafts, setFeedbackDrafts] = useState<Record<string, string>>({});
  const [selectedTimelineId, setSelectedTimelineId] = useState<string | null>(null);
  const [newSceneTitle, setNewSceneTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [busySceneId, setBusySceneId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const syncSb = (doc: StoryboardDocument) => {
    setStoryboard(doc);
    setScenes(doc.scenes);
    if (doc.scenes[0]) setSelectedTimelineId(doc.scenes[0].id);
  };

  useEffect(() => {
    let active = true;
    studioApi
      .listDialogues?.(projectId)
      ?.then((dRes) => {
        if (!active) return;
        const map: Record<string, DialogueItem> = {};
        for (const d of dRes.items) map[d.id] = d;
        setDialoguesById(map);
      })
      .catch(() => {});

    studioApi
      .getStoryboard(projectId)
      .then((doc) => {
        if (!active) return;
        syncSb(doc);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiClientError && err.statusCode === 404) {
          setStoryboard(null);
        } else {
          setError(err instanceof Error ? err.message : "Failed to load storyboard.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  const reloadStoryboard = async () => {
    try {
      const latest = await studioApi.getStoryboard(projectId);
      syncSb(latest);
    } catch {
      // ignore if empty
    }
  };

  const handleGenerate = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const doc = await studioApi.generateStoryboard(projectId, {
        preserve_locked_scenes: true,
      });
      syncSb(doc);
      setNotice("Storyboard generated. Locked scenes were preserved.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to generate storyboard."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleAddScene = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSceneTitle.trim()) return;
    setWorking(true);
    setError(null);
    try {
      await studioApi.createScene(projectId, {
        title: newSceneTitle.trim(),
        duration_seconds: 8,
        visual_type: "ai_image",
      });
      setNewSceneTitle("");
      await reloadStoryboard();
      setNotice("Scene added to storyboard.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to add scene.");
    } finally {
      setWorking(false);
    }
  };

  const handleSaveScene = async (scene: SceneItem) => {
    setBusySceneId(scene.id);
    setError(null);
    setNotice(null);
    try {
      await studioApi.updateScene(scene.id, {
        title: scene.title,
        duration_seconds: scene.duration_seconds,
        visual_type: scene.visual_type,
        visual_prompt: scene.visual_prompt,
        visual_description: scene.visual_description,
        camera_movement: scene.camera_movement,
        lighting: scene.lighting,
        environment: scene.environment,
        transition: scene.transition,
        background_music: scene.background_music,
        character_reference: scene.character_reference,
      });
      await reloadStoryboard();
      setNotice(`Saved scene '${scene.title}'.`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to update scene.");
    } finally {
      setBusySceneId(null);
    }
  };

  const handleToggleLock = async (scene: SceneItem) => {
    setBusySceneId(scene.id);
    setError(null);
    try {
      const updated = await studioApi.setSceneLock(scene.id, !scene.is_locked);
      setScenes((prev) => prev.map((s) => (s.id === scene.id ? updated : s)));
      setNotice(
        updated.is_locked
          ? `Locked '${updated.title}'.`
          : `Unlocked '${updated.title}'.`
      );
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to toggle lock.");
    } finally {
      setBusySceneId(null);
    }
  };

  const handleSceneApproval = async (
    scene: SceneItem,
    approvalStatus: "approved" | "needs_revision"
  ) => {
    setBusySceneId(scene.id);
    setError(null);
    setNotice(null);
    try {
      const note = (feedbackDrafts[scene.id] ?? "").trim();
      await studioApi.approveScene(scene.id, {
        approval_status: approvalStatus,
        feedback: note || undefined,
      });
      setFeedbackDrafts((prev) => ({ ...prev, [scene.id]: "" }));
      await reloadStoryboard();
      onStoryboardApproved?.();
      setNotice(
        approvalStatus === "approved"
          ? `Approved scene '${scene.title}'.`
          : `Marked scene '${scene.title}' for revision.`
      );
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to update scene approval."
      );
    } finally {
      setBusySceneId(null);
    }
  };

  const handleRegenerateScene = async (sceneId: string) => {
    setBusySceneId(sceneId);
    setError(null);
    setNotice(null);
    try {
      await studioApi.regenerateScene(sceneId);
      await reloadStoryboard();
      setNotice("Scene regenerated without affecting other scenes.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Scene regeneration failed."
      );
    } finally {
      setBusySceneId(null);
    }
  };

  const handleMove = async (index: number, delta: -1 | 1) => {
    const target = index + delta;
    if (target < 0 || target >= scenes.length) return;
    const copy = [...scenes];
    const [moved] = copy.splice(index, 1);
    copy.splice(target, 0, moved);
    setScenes(copy);
    try {
      const updated = await studioApi.reorderScenes(
        projectId,
        copy.map((s) => s.id)
      );
      syncSb(updated);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reorder scenes.");
    }
  };

  const handleDeleteScene = async (sceneId: string) => {
    setBusySceneId(sceneId);
    setError(null);
    try {
      await studioApi.deleteScene(sceneId);
      await reloadStoryboard();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to delete scene.");
    } finally {
      setBusySceneId(null);
    }
  };

  const handleApprove = async () => {
    setWorking(true);
    setError(null);
    try {
      const approved = await studioApi.approveStoryboard(projectId);
      syncSb(approved);
      setNotice("Storyboard approved! Ready for visual asset generation.");
      onStoryboardApproved?.();
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to approve storyboard."
      );
    } finally {
      setWorking(false);
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  const totalDuration = scenes.reduce((acc, s) => acc + s.duration_seconds, 0);

  if (mode === "timeline") {
    const selectedScene =
      scenes.find((s) => s.id === selectedTimelineId) ?? scenes[0] ?? null;

    return (
      <div className="space-y-6">
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Clock className="h-4 w-4 text-cyan-400" />
              Visual Production Timeline
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              {scenes.length} scenes · Total planned duration:{" "}
              {formatDuration(totalDuration)}
            </p>
          </div>
        </div>

        {scenes.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
            Generate a storyboard first to inspect the proportional timeline.
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 overflow-x-auto">
              <div className="flex gap-1.5 min-w-[600px]">
                {scenes.map((sc, i) => {
                  const pct = Math.max(
                    8,
                    Math.round((sc.duration_seconds / Math.max(1, totalDuration)) * 100)
                  );
                  const active = selectedScene?.id === sc.id;
                  return (
                    <button
                      key={sc.id}
                      type="button"
                      style={{ width: `${pct}%` }}
                      onClick={() => setSelectedTimelineId(sc.id)}
                      className={`rounded-lg border p-2.5 text-left transition ${visualTypeBadge(
                        sc.visual_type
                      )} ${active ? "ring-2 ring-white/60" : "opacity-85 hover:opacity-100"}`}
                    >
                      <div className="text-[11px] font-semibold truncate">
                        #{i + 1} {sc.title}
                      </div>
                      <div className="text-[10px] opacity-80 mt-0.5">
                        {sc.duration_seconds}s · {sc.visual_type.replaceAll("_", " ")}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {selectedScene ? (
              <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-white">
                    {selectedScene.title}
                  </span>
                  <span className="text-slate-400">
                    {selectedScene.camera_movement} · {selectedScene.transition} ·{" "}
                    {selectedScene.aspect_ratio}
                  </span>
                </div>
                <p className="text-slate-300">{selectedScene.visual_description}</p>
                <div className="rounded bg-[#07090f] p-2.5 font-mono text-[11px] text-cyan-200">
                  Prompt: {selectedScene.visual_prompt || "—"}
                </div>
              </div>
            ) : null}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Storyboard Controls */}
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Clapperboard className="h-4 w-4 text-indigo-400" />
            Storyboard &amp; Scene Planning
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Mix Blender 3D, AI video, AI images, and character animation. Lock approved
            scenes to protect them from regeneration.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={working}
            onClick={() => void handleGenerate()}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {working
              ? "Planning Scenes..."
              : storyboard
                ? "Regenerate Unlocked Scenes"
                : "Generate Storyboard"}
          </button>
          {storyboard && storyboard.status !== "approved" ? (
            <button
              type="button"
              disabled={working}
              onClick={() => void handleApprove()}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              Approve All Scenes
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5 flex items-center gap-2.5 text-sm text-rose-200"
        >
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {notice ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">
          {notice}
        </div>
      ) : null}

      {storyboard && storyboard.validation_warnings.length > 0 ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-950/20 p-4 space-y-1 text-xs text-amber-200">
          <div className="font-semibold">Storyboard Validation Warnings:</div>
          {storyboard.validation_warnings.map((w, i) => (
            <div key={i}>
              • [{w.code}] {w.message}
            </div>
          ))}
        </div>
      ) : null}

      {/* Add Scene Quick Bar */}
      <form
        onSubmit={handleAddScene}
        className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 flex items-center gap-2"
      >
        <input
          type="text"
          value={newSceneTitle}
          onChange={(e) => setNewSceneTitle(e.target.value)}
          placeholder="Add custom scene title..."
          className="flex-1 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
        />
        <button
          type="submit"
          disabled={working}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 px-3.5 py-2 text-xs font-medium text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Scene
        </button>
      </form>

      {storyboard ? (
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] px-4 py-2.5 flex flex-wrap items-center gap-4 text-xs text-slate-300">
          <span>
            Status:{" "}
            <strong className="text-white uppercase">{storyboard.status}</strong>
          </span>
          <span>
            Scenes: <strong className="text-white">{scenes.length}</strong>
          </span>
          <span>
            Total Duration:{" "}
            <strong className="text-white">{formatDuration(totalDuration)}</strong>
          </span>
          <span>
            Planner:{" "}
            <strong className="text-white">
              {storyboard.provider} / {storyboard.model}
            </strong>
          </span>
          <span>
            Cost:{" "}
            <strong className="text-white">
              {formatUsd(storyboard.estimated_cost_usd)}
            </strong>
          </span>
        </div>
      ) : null}

      {scenes.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
          No scenes yet. Click <strong>Generate Storyboard</strong> or add a scene above.
        </div>
      ) : (
        <div className="space-y-4">
          {scenes.map((scene, idx) => (
            <div
              key={scene.id}
              className={`rounded-xl border p-5 space-y-4 ${
                scene.is_locked
                  ? "border-amber-500/40 bg-[#0f141e]"
                  : "border-slate-800 bg-[#0d121d]"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 flex-1 min-w-[220px]">
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-mono text-slate-300">
                    Scene {idx + 1}
                  </span>
                  <input
                    type="text"
                    disabled={scene.is_locked}
                    value={scene.title}
                    onChange={(e) => {
                      const val = e.target.value;
                      setScenes((prev) =>
                        prev.map((s) => (s.id === scene.id ? { ...s, title: val } : s))
                      );
                    }}
                    className="flex-1 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-70"
                  />
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${visualTypeBadge(
                      scene.visual_type
                    )}`}
                  >
                    {scene.aspect_ratio}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                      scene.approval_status === "approved"
                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                        : scene.approval_status === "needs_revision"
                          ? "border-rose-500/40 bg-rose-500/15 text-rose-300"
                          : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {scene.approval_status ?? "pending"}
                  </span>
                  <button
                    type="button"
                    disabled={busySceneId === scene.id}
                    onClick={() => void handleSceneApproval(scene, "approved")}
                    className="inline-flex items-center gap-1 rounded-md border border-emerald-500/40 bg-emerald-500/15 hover:bg-emerald-500/25 px-2.5 py-1 text-[11px] font-medium text-emerald-200"
                  >
                    <CheckCircle2 className="h-3 w-3" />
                    Approve Scene
                  </button>
                  <button
                    type="button"
                    aria-label={scene.is_locked ? "Unlock scene" : "Lock scene"}
                    onClick={() => void handleToggleLock(scene)}
                    className={`inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-[11px] font-medium ${
                      scene.is_locked
                        ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                        : "border-slate-700 bg-slate-900 text-slate-300"
                    }`}
                  >
                    {scene.is_locked ? (
                      <>
                        <Lock className="h-3 w-3" /> Locked
                      </>
                    ) : (
                      <>
                        <Unlock className="h-3 w-3" /> Lock
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    aria-label="Move scene up"
                    onClick={() => void handleMove(idx, -1)}
                    className="p-1.5 text-slate-400 hover:text-white"
                  >
                    <ArrowUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Move scene down"
                    onClick={() => void handleMove(idx, 1)}
                    className="p-1.5 text-slate-400 hover:text-white"
                  >
                    <ArrowDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={scene.is_locked || busySceneId === scene.id}
                    onClick={() => void handleRegenerateScene(scene.id)}
                    className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 hover:bg-slate-800 disabled:opacity-40 px-2.5 py-1 text-[11px] text-slate-200"
                  >
                    <RefreshCw
                      className={`h-3 w-3 ${busySceneId === scene.id ? "animate-spin" : ""}`}
                    />
                    Regenerate
                  </button>
                  <button
                    type="button"
                    disabled={scene.is_locked || busySceneId === scene.id}
                    onClick={() => void handleSaveScene(scene)}
                    className="inline-flex items-center gap-1 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 px-2.5 py-1 text-[11px] font-medium text-white"
                  >
                    <Save className="h-3 w-3" />
                    Save
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete scene ${scene.title}`}
                    disabled={scene.is_locked || busySceneId === scene.id}
                    onClick={() => void handleDeleteScene(scene.id)}
                    className="p-1.5 text-slate-400 hover:text-rose-300 disabled:opacity-40"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Visual Type
                  </label>
                  <select
                    disabled={scene.is_locked}
                    value={scene.visual_type}
                    onChange={(e) => {
                      const val = e.target.value as SceneVisualType;
                      setScenes((prev) =>
                        prev.map((s) =>
                          s.id === scene.id ? { ...s, visual_type: val } : s
                        )
                      );
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-white disabled:opacity-70"
                  >
                    {SCENE_VISUAL_TYPES.map((vt) => (
                      <option key={vt.value} value={vt.value}>
                        {vt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Duration (seconds)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={600}
                    disabled={scene.is_locked}
                    value={scene.duration_seconds}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      setScenes((prev) =>
                        prev.map((s) =>
                          s.id === scene.id ? { ...s, duration_seconds: val } : s
                        )
                      );
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-white disabled:opacity-70"
                  />
                </div>

                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Camera Movement
                  </label>
                  <select
                    disabled={scene.is_locked}
                    value={scene.camera_movement}
                    onChange={(e) => {
                      const val = e.target.value;
                      setScenes((prev) =>
                        prev.map((s) =>
                          s.id === scene.id ? { ...s, camera_movement: val } : s
                        )
                      );
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-white disabled:opacity-70"
                  >
                    {CAMERA_MOVEMENTS.map((cm) => (
                      <option key={cm} value={cm}>
                        {cm}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Transition
                  </label>
                  <input
                    type="text"
                    disabled={scene.is_locked}
                    value={scene.transition}
                    onChange={(e) => {
                      const val = e.target.value;
                      setScenes((prev) =>
                        prev.map((s) =>
                          s.id === scene.id ? { ...s, transition: val } : s
                        )
                      );
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-white disabled:opacity-70"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] text-slate-400 mb-1">
                  Visual / Generation Prompt
                </label>
                <textarea
                  rows={2}
                  disabled={scene.is_locked}
                  value={scene.visual_prompt}
                  onChange={(e) => {
                    const val = e.target.value;
                    setScenes((prev) =>
                      prev.map((s) =>
                        s.id === scene.id ? { ...s, visual_prompt: val } : s
                      )
                    );
                  }}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] p-2.5 text-xs text-slate-100 disabled:opacity-70"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px] text-slate-400">
                <div>
                  Environment:{" "}
                  <span className="text-slate-200">{scene.environment || "—"}</span>
                </div>
                <div>
                  Lighting:{" "}
                  <span className="text-slate-200">{scene.lighting || "—"}</span>
                </div>
                <div>
                  Music:{" "}
                  <span className="text-slate-200">{scene.background_music || "—"}</span>
                </div>
              </div>

              {scene.production_decision_reason ? (
                <div className="text-[11px] text-indigo-300/90">
                  Production choice: {scene.production_decision_reason}
                </div>
              ) : null}

              {scene.dialogue_ids.some((did) => dialoguesById[did]) ? (
                <div className="rounded-lg border border-slate-800 bg-[#07090f] p-3 space-y-2">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">
                    Linked Narration &amp; Audio Preview
                  </div>
                  {scene.dialogue_ids.map((did) => {
                    const dl = dialoguesById[did];
                    if (!dl) return null;
                    return (
                      <div key={dl.id} className="space-y-1 text-xs">
                        <div className="text-slate-200">
                          <span className="font-semibold text-cyan-300">{dl.speaker_name}:</span>{" "}
                          {dl.text}
                        </div>
                        {dl.audio_url ? (
                          <audio
                            controls
                            src={resolveBackendUrl(dl.audio_url)}
                            className="h-7 w-full"
                          />
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              ) : null}

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <input
                  type="text"
                  value={feedbackDrafts[scene.id] ?? ""}
                  onChange={(e) => {
                    const val = e.target.value;
                    setFeedbackDrafts((prev) => ({ ...prev, [scene.id]: val }));
                  }}
                  placeholder="Scene feedback note (optional)..."
                  className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-xs text-white placeholder:text-slate-500"
                />
                <button
                  type="button"
                  disabled={busySceneId === scene.id}
                  onClick={() => void handleSceneApproval(scene, "needs_revision")}
                  className="rounded-md border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 px-2.5 py-1.5 text-[11px] text-rose-200"
                >
                  Request Revision
                </button>
              </div>
              {scene.feedback_notes && scene.feedback_notes.length > 0 ? (
                <div className="text-[11px] text-slate-400">
                  Feedback: {scene.feedback_notes.join(" | ")}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
