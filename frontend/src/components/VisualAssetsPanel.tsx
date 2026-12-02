"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Box,
  Check,
  Download,
  Film,
  ImageIcon,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  API_BASE_URL,
  ApiClientError,
  formatUsd,
  resolveBackendUrl,
  studioApi,
} from "@/lib/api";
import type { AssetDetail, SceneItem } from "@/types/studio";

export function VisualAssetsPanel({
  projectId,
  globalMode = false,
}: {
  projectId?: string;
  globalMode?: boolean;
}) {
  const [assets, setAssets] = useState<AssetDetail[]>([]);
  const [scenes, setScenes] = useState<SceneItem[]>([]);
  const [confirmExpensive, setConfirmExpensive] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(
    null
  );
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      if (globalMode || !projectId) {
        const res = await studioApi.listReusableAssets();
        return { assetItems: res.items, sceneItems: [] as SceneItem[] };
      }
      const [aRes, sbRes] = await Promise.all([
        studioApi.listProjectAssets(projectId),
        studioApi.getStoryboard(projectId).catch(() => null),
      ]);
      return {
        assetItems: aRes.items,
        sceneItems: sbRes?.scenes ?? [],
      };
    };

    load()
      .then(({ assetItems, sceneItems }) => {
        if (!active) return;
        setAssets(assetItems);
        setScenes(sceneItems);
      })
      .catch((err) => {
        if (!active) return;
        setError({
          message: err instanceof Error ? err.message : "Failed to load visual assets.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, globalMode]);

  const handleGenerateImage = async (sceneId: string, force = false) => {
    setBusyKey(`img-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneVisual(sceneId, {
        force_regenerate: force,
      });
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(
        created.cache_hit
          ? "Reused cached visual asset ($0.00)."
          : "Generated new scene image."
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleLipSync = async (sceneId: string) => {
    setBusyKey(`lip-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneLipSync(sceneId, {});
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(`Generated lip-synced character video (${created.provider}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleGenerateVideo = async (sceneId: string, force = false) => {
    setBusyKey(`vid-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneVideo(sceneId, {
        force_regenerate: force,
        confirm_expensive: confirmExpensive,
      });
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(
        created.cache_hit
          ? "Reused cached AI video clip ($0.00)."
          : "Generated AI video clip."
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleLipSync = async (sceneId: string) => {
    setBusyKey(`lip-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneLipSync(sceneId, {});
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(`Generated lip-synced character video (${created.provider}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleGenerate3D = async (sceneId: string, templateId?: string | null) => {
    setBusyKey(`3d-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateScene3D(sceneId, {
        template_id: templateId || undefined,
      });
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(
        created.cache_hit
          ? "Reused cached Blender 3D render ($0.00)."
          : "Rendered Blender 3D scene."
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleLipSync = async (sceneId: string) => {
    setBusyKey(`lip-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneLipSync(sceneId, {});
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(`Generated lip-synced character video (${created.provider}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleGenerateRemotion = async (sceneId: string, previewOnly: boolean) => {
    setBusyKey(`remotion-${sceneId}-${previewOnly ? "still" : "video"}`);
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.generateSceneRemotion(sceneId, {
        preview_only: previewOnly,
      });
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== res.asset.id);
        return [res.asset, ...filtered];
      });
      const tpl = String(res.spec.templateType || "motion");
      setNotice(
        res.cached
          ? `Reused cached Remotion ${previewOnly ? "preview frame" : "motion clip"} (${tpl}).`
          : `Rendered Remotion ${previewOnly ? "preview frame" : "motion graphics MP4"} (${tpl}${
              res.repair_attempts > 0 ? `, auto-repaired ${res.repair_attempts}x` : ""
            }).`
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleLipSync = async (sceneId: string) => {
    setBusyKey(`lip-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneLipSync(sceneId, {});
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(`Generated lip-synced character video (${created.provider}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleAnimateImage = async (sceneId: string, cameraMovement?: string) => {
    setBusyKey(`kb-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.animateSceneImage(sceneId, {
        camera_movement: cameraMovement || undefined,
      });
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(
        created.cache_hit
          ? "Reused cached Ken Burns motion clip ($0.00)."
          : `Animated scene image (${created.model} Ken Burns MP4).`
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleLipSync = async (sceneId: string) => {
    setBusyKey(`lip-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneLipSync(sceneId, {});
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(`Generated lip-synced character video (${created.provider}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleUpload = async (file: File | undefined, sceneId?: string) => {
    if (!file || !projectId) return;
    setBusyKey(`up-${sceneId || "project"}`);
    setError(null);
    setNotice(null);
    try {
      const uploaded = await studioApi.uploadProjectAsset(projectId, file, sceneId);
      setAssets((prev) => [uploaded, ...prev]);
      setNotice(`Uploaded '${file.name}'.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleLipSync = async (sceneId: string) => {
    setBusyKey(`lip-${sceneId}`);
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.generateSceneLipSync(sceneId, {});
      setAssets((prev) => {
        const filtered = prev.filter((a) => a.id !== created.id);
        return [created, ...filtered];
      });
      setNotice(`Generated lip-synced character video (${created.provider}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleApprove = async (assetId: string, status: "approved" | "rejected") => {
    try {
      const updated = await studioApi.approveAsset(assetId, status);
      setAssets((prev) => prev.map((a) => (a.id === assetId ? updated : a)));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    }
  };

  const handleDelete = async (assetId: string) => {
    try {
      await studioApi.deleteAsset(assetId);
      setAssets((prev) => prev.filter((a) => a.id !== assetId));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {!globalMode ? (
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <ImageIcon className="h-4 w-4 text-indigo-400" />
              Visual Asset Generation &amp; Cache
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Unchanged prompts reuse cached assets automatically. Approve visuals before
              final rendering.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmExpensive}
                onChange={(e) => setConfirmExpensive(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-indigo-500"
              />
              Confirm expensive AI video
            </label>
            <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-2 text-xs font-medium text-white cursor-pointer">
              <Upload className="h-3.5 w-3.5" />
              Upload Media
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.webp,.mp4,.mov,.webm"
                className="hidden"
                onChange={(e) => void handleUpload(e.target.files?.[0])}
              />
            </label>
          </div>
        </div>
      ) : null}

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

      {/* Per-scene generation controls (project mode) */}
      {!globalMode && scenes.length > 0 ? (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-white">Scene Visual Generators</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {scenes.map((sc, idx) => (
              <div
                key={sc.id}
                className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-white">
                      #{idx + 1} {sc.title}
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {sc.visual_type.replaceAll("_", " ")} · {sc.aspect_ratio} ·{" "}
                      {sc.duration_seconds}s
                    </div>
                  </div>
                </div>
                <p className="text-xs text-slate-300 line-clamp-2">
                  {sc.visual_prompt || "No prompt set in Storyboard."}
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={busyKey === `img-${sc.id}`}
                    onClick={() => void handleGenerateImage(sc.id, false)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white"
                  >
                    <ImageIcon className="h-3.5 w-3.5" />
                    Generate Image
                  </button>
                  <button
                    type="button"
                    disabled={busyKey === `vid-${sc.id}`}
                    onClick={() => void handleGenerateVideo(sc.id, false)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 hover:bg-cyan-500/20 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-cyan-200"
                  >
                    <Film className="h-3.5 w-3.5" />
                    Generate AI Video
                  </button>
                  <button
                    type="button"
                    disabled={busyKey === `kb-${sc.id}`}
                    onClick={() => void handleAnimateImage(sc.id, sc.camera_movement)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 hover:bg-amber-500/20 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-amber-200"
                  >
                    <Film className="h-3.5 w-3.5" />
                    Animate Image
                  </button>
                  <button
                    type="button"
                    disabled={busyKey === `3d-${sc.id}`}
                    onClick={() => void handleGenerate3D(sc.id, sc.blender_template)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-purple-500/40 bg-purple-500/10 hover:bg-purple-500/20 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-purple-200"
                  >
                    <Box className="h-3.5 w-3.5" />
                    Render 3D Scene
                  </button>
                  <button
                    type="button"
                    disabled={
                      busyKey === `remotion-${sc.id}-video` ||
                      busyKey === `remotion-${sc.id}-still`
                    }
                    onClick={() => void handleGenerateRemotion(sc.id, false)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 hover:bg-emerald-500/20 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-emerald-200"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Render Motion Graphics
                  </button>
                  <button
                    type="button"
                    disabled={
                      busyKey === `remotion-${sc.id}-video` ||
                      busyKey === `remotion-${sc.id}-still`
                    }
                    onClick={() => void handleGenerateRemotion(sc.id, true)}
                    className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 px-2.5 py-1.5 text-[11px] text-emerald-200 hover:bg-emerald-500/10 disabled:opacity-50"
                  >
                    Preview Frame
                  </button>
                  {sc.characters && sc.characters.length > 0 ? (
                    <button
                      type="button"
                      disabled={busyKey === `lip-${sc.id}`}
                      onClick={() => void handleLipSync(sc.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-500/10 hover:bg-rose-500/20 disabled:opacity-50 px-2.5 py-1.5 text-[11px] font-medium text-rose-200"
                    >
                      Lip-Sync ({sc.characters.join(", ")})
                    </button>
                  ) : null}
                  <button
                    type="button"
                    disabled={busyKey === `img-${sc.id}`}
                    onClick={() => void handleGenerateImage(sc.id, true)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-[11px] text-slate-300 hover:bg-slate-800"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Force Refresh
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {/* Asset Gallery */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-white">
          {globalMode ? "Reusable Assets" : "Project Assets"} ({assets.length})
        </h3>
        {assets.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
            No visual assets yet. Generate scene images/videos or upload custom media.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {assets.map((asset) => {
              const isVideo = asset.mime_type.startsWith("video/");
              const mediaUrl = resolveBackendUrl(asset.file_url);
              return (
                <div
                  key={asset.id}
                  className="rounded-xl border border-slate-800 bg-[#0d121d] overflow-hidden flex flex-col justify-between"
                >
                  <div className="bg-black/40 aspect-video flex items-center justify-center overflow-hidden">
                    {isVideo ? (
                      <video controls src={mediaUrl} className="w-full h-full object-cover" />
                    ) : (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={mediaUrl}
                        alt={asset.prompt || asset.asset_type}
                        className="w-full h-full object-cover"
                      />
                    )}
                  </div>

                  <div className="p-4 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white capitalize">
                        {asset.asset_type.replaceAll("_", " ")}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {asset.cache_hit ? (
                          <span className="rounded-full bg-cyan-500/15 border border-cyan-500/30 px-2 py-0.5 text-[10px] text-cyan-300">
                            Cache Hit
                          </span>
                        ) : null}
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] capitalize ${
                            asset.approval_status === "approved"
                              ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                              : asset.approval_status === "rejected"
                                ? "border-rose-500/30 bg-rose-500/15 text-rose-300"
                                : "border-slate-600 bg-slate-800 text-slate-300"
                          }`}
                        >
                          {asset.approval_status}
                        </span>
                      </div>
                    </div>

                    <div className="text-[11px] text-slate-400">
                      {asset.provider} / {asset.model} · {formatUsd(asset.cost_usd)}
                    </div>

                    {asset.prompt ? (
                      <p className="text-[11px] text-slate-300 line-clamp-2">
                        {asset.prompt}
                      </p>
                    ) : null}

                    <div className="pt-2 border-t border-slate-800 flex items-center justify-between gap-1">
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          aria-label="Approve asset"
                          onClick={() => void handleApprove(asset.id, "approved")}
                          className="rounded border border-emerald-500/30 p-1.5 text-emerald-300 hover:bg-emerald-500/15"
                        >
                          <Check className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          aria-label="Reject asset"
                          onClick={() => void handleApprove(asset.id, "rejected")}
                          className="rounded border border-rose-500/30 p-1.5 text-rose-300 hover:bg-rose-500/15"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      <div className="flex items-center gap-1">
                        <a
                          href={`${API_BASE_URL}/assets/${asset.id}/download`}
                          className="rounded border border-slate-700 p-1.5 text-slate-300 hover:bg-slate-800"
                          aria-label="Download asset"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </a>
                        <button
                          type="button"
                          aria-label="Delete asset"
                          onClick={() => void handleDelete(asset.id)}
                          className="rounded border border-slate-700 p-1.5 text-slate-400 hover:text-rose-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
