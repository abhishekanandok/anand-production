"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  Laugh,
  Plus,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { ApiClientError, resolveBackendUrl, studioApi } from "@/lib/api";
import type { MemeAsset, MemeCategory, MemePlacement } from "@/types/studio";

const MEME_CATEGORIES: MemeCategory[] = [
  "Reaction",
  "Confusion",
  "Shock",
  "Comedy",
  "Sarcasm",
  "Suspense",
  "Dramatic",
  "Celebration",
  "Failure",
  "Surprise",
];

export function MemesPanel({
  projectId,
  memeEnabled = true,
  globalMode = false,
  onToggleMemeEnabled,
}: {
  projectId?: string;
  memeEnabled?: boolean;
  globalMode?: boolean;
  onToggleMemeEnabled?: (enabled: boolean) => void;
}) {
  const [library, setLibrary] = useState<MemeAsset[]>([]);
  const [placements, setPlacements] = useState<MemePlacement[]>([]);
  const [name, setName] = useState("");
  const [category, setCategory] = useState<MemeCategory>("Shock");
  const [preset, setPreset] = useState("dramatic_zoom");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      studioApi.listMemes(),
      !globalMode && projectId
        ? studioApi.listProjectMemes(projectId)
        : Promise.resolve({ items: [] as MemePlacement[], total: 0 }),
    ])
      .then(([libRes, plRes]) => {
        if (!active) return;
        setLibrary(libRes.items);
        setPlacements(plRes.items);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load memes.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, globalMode]);

  const handleCreateOriginal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setWorking(true);
    setError(null);
    try {
      const created = await studioApi.createOriginalMeme({
        name: name.trim(),
        category,
        reaction_preset: preset,
      });
      setLibrary((prev) => [created, ...prev]);
      setName("");
      setNotice(`Added original reaction '${created.name}' to library.`);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to create reaction."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleSuggest = async () => {
    if (!projectId) return;
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.suggestProjectMemes(projectId);
      setPlacements(res.items);
      setNotice(`Generated ${res.total} context-aware meme suggestion(s).`);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to suggest memes."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleApprovePlacement = async (
    placementId: string,
    approvalStatus: "approved" | "rejected"
  ) => {
    try {
      const updated = await studioApi.approveMemePlacement(placementId, {
        approval_status: approvalStatus,
      });
      setPlacements((prev) =>
        prev.map((p) => (p.id === placementId ? updated : p))
      );
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to update placement."
      );
    }
  };

  const handleDeleteMeme = async (memeId: string) => {
    try {
      await studioApi.deleteMemeAsset(memeId);
      setLibrary((prev) => prev.filter((m) => m.id !== memeId));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Delete failed.");
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {!globalMode && projectId ? (
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Laugh className="h-4 w-4 text-amber-400" />
              Meme &amp; Reaction Engine
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Context-aware humor suggestions with copyright-safe original reactions and
              sensitive-topic guardrails.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {onToggleMemeEnabled ? (
              <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={memeEnabled}
                  onChange={(e) => onToggleMemeEnabled(e.target.checked)}
                  className="rounded border-slate-600 bg-slate-900 text-indigo-500"
                />
                Memes enabled
              </label>
            ) : null}
            <button
              type="button"
              disabled={working}
              onClick={() => void handleSuggest()}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Suggest Scene Memes
            </button>
          </div>
        </div>
      ) : null}

      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5 flex items-center gap-2 text-sm text-rose-200">
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {notice ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">
          {notice}
        </div>
      ) : null}

      {/* Project Meme Placements */}
      {!globalMode && projectId ? (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-white">
            Suggested Scene Placements ({placements.length})
          </h3>
          {placements.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-700 bg-[#0d121d]/50 p-8 text-center text-xs text-slate-400">
              No meme placements yet. Click <strong>Suggest Scene Memes</strong> after
              generating your Storyboard.
            </div>
          ) : (
            <div className="space-y-3">
              {placements.map((pl) => (
                <div
                  key={pl.id}
                  className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-white">{pl.scene_title}</span>
                      <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] text-amber-300">
                        {pl.category} · {pl.reaction_preset}
                      </span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                        {pl.audio_sync_mode} · +{pl.start_offset_seconds}s ({pl.duration_seconds}s)
                      </span>
                      <span className="text-[10px] uppercase font-semibold text-slate-300">
                        {pl.approval_status}
                      </span>
                    </div>
                    <div className="text-sm text-cyan-200">&ldquo;{pl.caption_text}&rdquo;</div>
                    <div className="text-slate-400">{pl.rationale}</div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      aria-label="Approve meme"
                      onClick={() => void handleApprovePlacement(pl.id, "approved")}
                      className="inline-flex items-center gap-1 rounded border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1 text-emerald-200"
                    >
                      <Check className="h-3.5 w-3.5" />
                      Approve
                    </button>
                    <button
                      type="button"
                      aria-label="Reject meme"
                      onClick={() => void handleApprovePlacement(pl.id, "rejected")}
                      className="inline-flex items-center gap-1 rounded border border-rose-500/40 bg-rose-500/15 px-2.5 py-1 text-rose-200"
                    >
                      <X className="h-3.5 w-3.5" />
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* Create Original Reaction */}
      <form
        onSubmit={handleCreateOriginal}
        className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 grid grid-cols-1 sm:grid-cols-4 gap-2"
      >
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="New original reaction name..."
          className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
        />
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value as MemeCategory)}
          className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
        >
          {MEME_CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          value={preset}
          onChange={(e) => setPreset(e.target.value)}
          className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
        >
          <option value="dramatic_zoom">Dramatic Zoom</option>
          <option value="sarcastic_caption">Sarcastic Caption</option>
          <option value="confusion_tilt">Confusion Tilt</option>
          <option value="shock_pop">Shock Pop</option>
          <option value="celebration_burst">Celebration Burst</option>
        </select>
        <button
          type="submit"
          disabled={working}
          className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-2 text-xs font-medium text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Original Reaction
        </button>
      </form>

      {/* Reusable Meme Library */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-white">
          Reusable Meme &amp; Reaction Library ({library.length})
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {library.map((m) => (
            <div
              key={m.id}
              className="rounded-xl border border-slate-800 bg-[#0d121d] p-3 flex items-center justify-between gap-3 text-xs"
            >
              <div className="flex items-center gap-3 min-w-0">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={resolveBackendUrl(m.file_url)}
                  alt={m.name}
                  className="h-12 w-16 rounded object-cover border border-slate-700 shrink-0"
                />
                <div className="min-w-0">
                  <div className="font-semibold text-white truncate">{m.name}</div>
                  <div className="text-[11px] text-slate-400">
                    {m.category} · {m.duration_seconds}s · {m.license_type}
                  </div>
                </div>
              </div>
              <button
                type="button"
                aria-label={`Delete meme ${m.name}`}
                onClick={() => void handleDeleteMeme(m.id)}
                className="text-slate-400 hover:text-rose-300 p-1"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
