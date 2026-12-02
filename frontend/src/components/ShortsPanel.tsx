"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  Download,
  Film,
  Save,
  Smartphone,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { ApiClientError, resolveBackendUrl, studioApi } from "@/lib/api";
import type { ShortClipItem, ShortPlatformPreset } from "@/types/studio";

export function ShortsPanel({ projectId }: { projectId: string }) {
  const [shorts, setShorts] = useState<ShortClipItem[]>([]);
  const [duration, setDuration] = useState<number>(30);
  const [platform, setPlatform] = useState<ShortPlatformPreset>("youtube_shorts");
  const [count, setCount] = useState<number>(2);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(
    null
  );
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .listShorts(projectId)
      .then((res) => {
        if (!active) return;
        setShorts(res.items);
      })
      .catch((err) => {
        if (!active) return;
        setError({
          message: err instanceof Error ? err.message : "Failed to load shorts.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  const handleExtract = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.extractShorts(projectId, {
        target_duration_seconds: duration,
        platform_preset: platform,
        count,
      });
      setShorts((prev) => [...res.items, ...prev]);
      setNotice(`Extracted ${res.items.length} vertical 9:16 short candidate(s).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleSave = async (short: ShortClipItem) => {
    setBusyId(short.id);
    setError(null);
    try {
      const updated = await studioApi.updateShort(short.id, {
        title: short.title,
        caption: short.caption,
        hashtags: short.hashtags,
      });
      setShorts((prev) => prev.map((s) => (s.id === short.id ? updated : s)));
      setNotice(`Saved '${updated.title}'.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleApprove = async (
    shortId: string,
    approvalStatus: "approved" | "rejected"
  ) => {
    try {
      const updated = await studioApi.updateShort(shortId, {
        approval_status: approvalStatus,
      });
      setShorts((prev) => prev.map((s) => (s.id === shortId ? updated : s)));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    }
  };

  const handleRender = async (shortId: string) => {
    setBusyId(shortId);
    setError(null);
    setNotice(null);
    try {
      const updated = await studioApi.renderShort(shortId);
      setShorts((prev) => prev.map((s) => (s.id === shortId ? updated : s)));
      setNotice("Rendered 9:16 vertical short with captions.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (shortId: string) => {
    try {
      await studioApi.deleteShort(shortId);
      setShorts((prev) => prev.filter((s) => s.id !== shortId));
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
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Smartphone className="h-4 w-4 text-indigo-400" />
              Shorts &amp; Reels Repurposing (9:16)
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Extract high-hook moments and re-render natively in 1080×1920 vertical
              framing with captions.
            </p>
          </div>
          <button
            type="button"
            disabled={working}
            onClick={() => void handleExtract()}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {working ? "Extracting..." : "Extract Vertical Shorts"}
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">
              Target Duration
            </label>
            <select
              aria-label="Short duration"
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-white"
            >
              <option value={15}>15 seconds</option>
              <option value={30}>30 seconds</option>
              <option value={45}>45 seconds</option>
              <option value={60}>60 seconds</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">
              Platform Preset
            </label>
            <select
              aria-label="Platform preset"
              value={platform}
              onChange={(e) => setPlatform(e.target.value as ShortPlatformPreset)}
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-white"
            >
              <option value="youtube_shorts">YouTube Shorts</option>
              <option value="instagram_reels">Instagram Reels</option>
              <option value="facebook_reels">Facebook Reels</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Count</label>
            <input
              type="number"
              min={1}
              max={6}
              value={count}
              onChange={(e) => setCount(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-white"
            />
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

      {shorts.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
          No vertical shorts extracted yet. Click <strong>Extract Vertical Shorts</strong>{" "}
          above.
        </div>
      ) : (
        <div className="space-y-4">
          {shorts.map((sc) => (
            <div
              key={sc.id}
              className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full border border-indigo-500/30 bg-indigo-500/15 px-2.5 py-0.5 text-[11px] font-medium text-indigo-300">
                    {sc.platform_preset.replaceAll("_", " ")}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                    {sc.resolution} ({sc.aspect_ratio}) · {sc.target_duration_seconds}s
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {sc.source_start_seconds}s → {sc.source_end_seconds}s ·{" "}
                    {sc.reframing_strategy}
                  </span>
                  <span className="text-[11px] uppercase font-semibold text-amber-300">
                    {sc.approval_status}
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    aria-label="Approve short"
                    onClick={() => void handleApprove(sc.id, "approved")}
                    className="rounded border border-emerald-500/40 p-1.5 text-emerald-300 hover:bg-emerald-500/15"
                  >
                    <Check className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Reject short"
                    onClick={() => void handleApprove(sc.id, "rejected")}
                    className="rounded border border-rose-500/40 p-1.5 text-rose-300 hover:bg-rose-500/15"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={busyId === sc.id}
                    onClick={() => void handleSave(sc)}
                    className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-slate-200 hover:bg-slate-800"
                  >
                    <Save className="h-3 w-3" />
                    Save
                  </button>
                  <button
                    type="button"
                    disabled={busyId === sc.id}
                    onClick={() => void handleRender(sc.id)}
                    className="inline-flex items-center gap-1 rounded bg-indigo-600 hover:bg-indigo-500 px-3 py-1 font-medium text-white"
                  >
                    <Film className="h-3 w-3" />
                    Render 9:16
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete short ${sc.title}`}
                    onClick={() => void handleDelete(sc.id)}
                    className="p-1.5 text-slate-400 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Title</label>
                  <input
                    type="text"
                    value={sc.title}
                    onChange={(e) => {
                      const val = e.target.value;
                      setShorts((prev) =>
                        prev.map((x) => (x.id === sc.id ? { ...x, title: val } : x))
                      );
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-white"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">
                    Hashtags (comma separated)
                  </label>
                  <input
                    type="text"
                    value={sc.hashtags.join(", ")}
                    onChange={(e) => {
                      const tags = e.target.value
                        .split(",")
                        .map((t) => t.trim())
                        .filter(Boolean);
                      setShorts((prev) =>
                        prev.map((x) => (x.id === sc.id ? { ...x, hashtags: tags } : x))
                      );
                    }}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-white"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] text-slate-400 mb-1">
                  Social Caption
                </label>
                <textarea
                  rows={2}
                  value={sc.caption}
                  onChange={(e) => {
                    const val = e.target.value;
                    setShorts((prev) =>
                      prev.map((x) => (x.id === sc.id ? { ...x, caption: val } : x))
                    );
                  }}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] p-2 text-slate-100"
                />
              </div>

              <div className="rounded-lg bg-[#07090f]/70 p-3 space-y-1 text-[11px] text-slate-300">
                <div>
                  <strong className="text-indigo-300">Hook:</strong> {sc.hook_text}
                </div>
                <div>
                  <strong className="text-cyan-300">Middle:</strong> {sc.middle_summary}
                </div>
                <div>
                  <strong className="text-amber-300">Curiosity Ending:</strong>{" "}
                  {sc.ending_curiosity_gap}
                </div>
              </div>

              {sc.file_url ? (
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <video
                    controls
                    src={resolveBackendUrl(sc.file_url)}
                    className="h-56 rounded-lg bg-black"
                  />
                  <div className="flex flex-col gap-2">
                    <a
                      href={resolveBackendUrl(sc.file_url)}
                      className="inline-flex items-center gap-1 rounded bg-indigo-600 px-3 py-1.5 text-white"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download 9:16 MP4
                    </a>
                    {sc.subtitle_ass_url ? (
                      <a
                        href={resolveBackendUrl(sc.subtitle_ass_url)}
                        className="inline-flex items-center gap-1 rounded border border-slate-700 px-3 py-1.5 text-slate-200"
                      >
                        Download Vertical ASS
                      </a>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
