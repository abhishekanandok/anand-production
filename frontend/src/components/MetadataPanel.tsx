"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ClipboardList,
  Image as ImageIcon,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import { ApiClientError, formatUsd, resolveBackendUrl, studioApi } from "@/lib/api";
import type { AuditLogItem, ProjectCostSummary, PublishingMetadataItem } from "@/types/studio";

export function MetadataPanel({
  projectId,
  onApproved,
}: {
  projectId: string;
  onApproved?: () => void;
}) {
  const [metadata, setMetadata] = useState<PublishingMetadataItem | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [projectCosts, setProjectCosts] = useState<ProjectCostSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [channelIdentity, setChannelIdentity] = useState(
    "Cinematic science & mystery documentary style, dark high-contrast gold & cyan accents"
  );
  const [youtubeTitle, setYoutubeTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [hashtagsText, setHashtagsText] = useState("");
  const [pinnedComment, setPinnedComment] = useState("");
  const [thumbnailPrompt, setThumbnailPrompt] = useState("");
  const [thumbnailOverlay, setThumbnailOverlay] = useState("");

  function syncDraftFields(item: PublishingMetadataItem) {
    setYoutubeTitle(item.youtube_title);
    setDescription(item.description);
    setTagsText(item.tags.join(", "));
    setHashtagsText(item.hashtags.join(" "));
    setPinnedComment(item.pinned_comment);
    setThumbnailPrompt(item.thumbnail_prompt);
    setThumbnailOverlay(item.thumbnail_overlay_text);
  }

  async function refreshSideData() {
    const [logsRes, costsRes] = await Promise.all([
      studioApi.listAuditLogs(projectId).catch(() => ({ items: [], total: 0 })),
      studioApi.getProjectCosts(projectId).catch(() => null),
    ]);
    setAuditLogs(logsRes.items);
    if (costsRes) setProjectCosts(costsRes);
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      studioApi.getMetadata(projectId).catch(() => null),
      studioApi.listAuditLogs(projectId).catch(() => ({ items: [], total: 0 })),
      studioApi.getProjectCosts(projectId).catch(() => null),
    ])
      .then(([metaRes, logsRes, costsRes]) => {
        if (!active) return;
        if (metaRes) {
          setMetadata(metaRes);
          setYoutubeTitle(metaRes.youtube_title);
          setDescription(metaRes.description);
          setTagsText(metaRes.tags.join(", "));
          setHashtagsText(metaRes.hashtags.join(" "));
          setPinnedComment(metaRes.pinned_comment);
          setThumbnailPrompt(metaRes.thumbnail_prompt);
          setThumbnailOverlay(metaRes.thumbnail_overlay_text);
        }
        setAuditLogs(logsRes.items);
        if (costsRes) setProjectCosts(costsRes);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  async function handleGenerateMetadata() {
    setBusy("generate");
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.generateMetadata(projectId, {
        channel_identity: channelIdentity.trim(),
      });
      setMetadata(res);
      syncDraftFields(res);
      await refreshSideData();
      setNotice("YouTube metadata, tags, hashtags, and thumbnail prompt generated.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Metadata generation failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleGenerateThumbnail() {
    setBusy("thumbnail");
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.generateThumbnail(projectId, {
        prompt_override: thumbnailPrompt.trim() || undefined,
      });
      setMetadata(res);
      syncDraftFields(res);
      await refreshSideData();
      setNotice("16:9 YouTube thumbnail generated and linked.");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Thumbnail generation failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleSaveMetadata(approve = false) {
    setBusy(approve ? "approve" : "save");
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.updateMetadata(projectId, {
        youtube_title: youtubeTitle.trim(),
        description: description.trim(),
        tags: tagsText
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        hashtags: hashtagsText
          .split(/\s+/)
          .map((h) => h.trim())
          .filter(Boolean),
        pinned_comment: pinnedComment.trim(),
        thumbnail_prompt: thumbnailPrompt.trim(),
        thumbnail_overlay_text: thumbnailOverlay.trim(),
        approval_status: approve ? "approved" : undefined,
      });
      setMetadata(res);
      syncDraftFields(res);
      await refreshSideData();
      if (approve) {
        onApproved?.();
        setNotice("Publishing metadata approved. Project stage marked completed.");
      } else {
        setNotice("Metadata changes saved.");
      }
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save metadata.");
    } finally {
      setBusy(null);
    }
  }

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-8 text-center text-sm text-slate-400">
        Loading publishing metadata &amp; audit trail...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white">
              YouTube Metadata &amp; Thumbnail Studio
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Generate SEO titles, description, tags, pinned comment, short captions, and a 16:9
              custom thumbnail aligned with your channel identity.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void handleGenerateMetadata()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3.5 py-2 text-xs font-medium text-white"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy === "generate"
                ? "Generating..."
                : metadata
                  ? "Regenerate Metadata"
                  : "Generate Metadata"}
            </button>
            {metadata ? (
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void handleGenerateThumbnail()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 hover:bg-cyan-500/20 disabled:opacity-50 px-3.5 py-2 text-xs font-medium text-cyan-200"
              >
                <ImageIcon className="h-3.5 w-3.5" />
                {busy === "thumbnail" ? "Rendering Thumbnail..." : "Generate 16:9 Thumbnail"}
              </button>
            ) : null}
          </div>
        </div>

        <div>
          <label className="block text-xs text-slate-400 mb-1">Channel Identity Guidance</label>
          <input
            type="text"
            value={channelIdentity}
            onChange={(e) => setChannelIdentity(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          />
        </div>

        {error ? (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        ) : null}
        {notice ? (
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
            {notice}
          </div>
        ) : null}
      </div>

      {metadata ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Publishing Package</h3>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium border ${
                  metadata.approval_status === "approved"
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                    : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                }`}
              >
                {metadata.approval_status}
              </span>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">YouTube Title</label>
              <input
                type="text"
                value={youtubeTitle}
                onChange={(e) => setYoutubeTitle(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-sm text-white"
              />
            </div>

            {metadata.alternative_titles.length > 0 ? (
              <div>
                <div className="text-xs text-slate-400 mb-1">Alternative Title Hooks</div>
                <div className="flex flex-wrap gap-1.5">
                  {metadata.alternative_titles.map((alt) => (
                    <button
                      key={alt}
                      type="button"
                      onClick={() => setYoutubeTitle(alt)}
                      className="rounded-md border border-slate-700 bg-slate-800/70 hover:bg-slate-800 px-2.5 py-1 text-[11px] text-slate-200 text-left"
                    >
                      Use: {alt}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            <div>
              <label className="block text-xs text-slate-400 mb-1">Video Description</label>
              <textarea
                rows={4}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Tags (comma separated)</label>
                <input
                  type="text"
                  value={tagsText}
                  onChange={(e) => setTagsText(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Hashtags</label>
                <input
                  type="text"
                  value={hashtagsText}
                  onChange={(e) => setHashtagsText(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-1">Pinned Comment Suggestion</label>
              <input
                type="text"
                value={pinnedComment}
                onChange={(e) => setPinnedComment(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Thumbnail Overlay Text</label>
                <input
                  type="text"
                  value={thumbnailOverlay}
                  onChange={(e) => setThumbnailOverlay(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Thumbnail Prompt</label>
                <input
                  type="text"
                  value={thumbnailPrompt}
                  onChange={(e) => setThumbnailPrompt(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
                />
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2 pt-2">
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void handleSaveMetadata(false)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 px-3.5 py-2 text-xs font-medium text-white"
              >
                <Save className="h-3.5 w-3.5" />
                {busy === "save" ? "Saving..." : "Save Edits"}
              </button>
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void handleSaveMetadata(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3.5 py-2 text-xs font-medium text-white"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {busy === "approve" ? "Approving..." : "Approve for Publishing"}
              </button>
            </div>
          </div>

          <div className="space-y-6">
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3">
              <h3 className="text-sm font-semibold text-white">16:9 Thumbnail Preview</h3>
              {metadata.thumbnail_url ? (
                <div className="overflow-hidden rounded-lg border border-slate-700 bg-black">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={resolveBackendUrl(metadata.thumbnail_url)}
                    alt={metadata.youtube_title}
                    className="w-full aspect-video object-cover"
                  />
                </div>
              ) : (
                <div className="aspect-video rounded-lg border border-dashed border-slate-700 flex items-center justify-center text-xs text-slate-500 p-4 text-center">
                  No thumbnail image rendered yet. Click &quot;Generate 16:9 Thumbnail&quot; above.
                </div>
              )}
              {metadata.short_form_captions.length > 0 ? (
                <div className="pt-2 space-y-1.5">
                  <div className="text-xs font-medium text-slate-300">Short-Form Captions</div>
                  {metadata.short_form_captions.map((cap, idx) => (
                    <div
                      key={`${idx}-${cap.slice(0, 12)}`}
                      className="rounded border border-slate-800 bg-[#07090f] px-2.5 py-1.5 text-[11px] text-slate-300"
                    >
                      {cap}
                    </div>
                  ))}
                </div>
              ) : null}
            </div>

            {projectCosts ? (
              <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-2.5">
                <h3 className="text-sm font-semibold text-white">Project Cost Breakdown</h3>
                <div className="text-xs text-slate-400">
                  Actual Spend:{" "}
                  <span className="font-semibold text-white">
                    {formatUsd(projectCosts.actual_total_usd)}
                  </span>{" "}
                  (Est. {formatUsd(projectCosts.estimated_total_usd)})
                </div>
                <div className="space-y-1">
                  {Object.entries(projectCosts.by_provider).map(([prov, usd]) => (
                    <div
                      key={prov}
                      className="flex items-center justify-between text-[11px] text-slate-300"
                    >
                      <span className="capitalize">{prov}</span>
                      <span>{formatUsd(usd)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <ClipboardList className="h-4 w-4 text-indigo-400" />
            Project Audit Log
          </h3>
          <button
            type="button"
            onClick={() => void refreshSideData()}
            className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw className="h-3 w-3" />
            Refresh
          </button>
        </div>
        {auditLogs.length === 0 ? (
          <p className="text-xs text-slate-500">
            No audit events recorded yet for this project.
          </p>
        ) : (
          <div className="space-y-1.5">
            {auditLogs.map((log) => (
              <div
                key={log.id}
                className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1 rounded-lg border border-slate-800/80 bg-[#07090f] px-3 py-2 text-xs"
              >
                <div className="font-mono text-indigo-300">{log.action}</div>
                <div className="text-slate-400 text-[11px]">
                  {log.actor} • {new Date(log.created_at).toLocaleString()}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
