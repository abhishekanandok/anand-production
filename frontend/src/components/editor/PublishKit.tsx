"use client";
/* eslint-disable @next/next/no-img-element */

import { useEffect, useState } from "react";
import {
  Check,
  ClipboardCopy,
  Copy,
  Download,
  ExternalLink,
  Hash,
  ImageIcon,
  Loader2,
  Megaphone,
  RefreshCw,
  Sparkles,
  Tag,
} from "lucide-react";
import { ApiClientError, assetDownloadUrl, resolveBackendUrl, studioApi } from "@/lib/api";
import type { PublishingMetadataItem } from "@/types/studio";

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Clipboard API is unavailable on plain-http origins other than localhost.
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  }
}

export function CopyButton({
  text,
  label,
  compact = false,
}: {
  text: string;
  label: string;
  compact?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      aria-label={`Copy ${label}`}
      title={`Copy ${label}`}
      disabled={!text}
      onClick={async () => {
        if (await copyText(text)) {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1600);
        }
      }}
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-md border text-[11px] font-medium transition disabled:opacity-40 ${
        copied
          ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-300"
          : "border-white/12 text-slate-300 hover:border-[#fe6e58]/60 hover:text-white"
      } ${compact ? "h-7 w-7 justify-center" : "h-7 px-2"}`}
    >
      {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
      {compact ? null : copied ? "Copied" : "Copy"}
    </button>
  );
}

function Field({
  icon,
  title,
  meta,
  copy,
  copyLabel,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  meta?: string;
  copy: string;
  copyLabel: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">
          {icon}
          {title}
          {meta ? <span className="normal-case tracking-normal font-normal text-slate-500">· {meta}</span> : null}
        </span>
        <CopyButton text={copy} label={copyLabel} />
      </div>
      {children}
    </div>
  );
}

/**
 * Everything needed to publish: the thumbnail/cover (download, regenerate) and the SEO title,
 * description, tags and hashtags with one-click copy.
 */
export function PublishKit({
  projectId,
  format,
  refreshKey,
  busy,
  onThumbnail,
}: {
  projectId: string;
  format: string;
  /** Changes when production finishes, so the kit reloads. */
  refreshKey: string;
  busy: boolean;
  onThumbnail?: (url: string | null) => void;
}) {
  const [meta, setMeta] = useState<PublishingMetadataItem | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [working, setWorking] = useState<"all" | "thumb" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .getMetadata(projectId)
      .then((m) => {
        if (!active) return;
        setMeta(m);
        onThumbnail?.(m.thumbnail_url);
      })
      .catch(() => {
        if (active) setMeta(null);
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
    // onThumbnail is a parent setter; reload only when the project or run changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, refreshKey]);

  const run = async (what: "all" | "thumb") => {
    setWorking(what);
    setError(null);
    try {
      if (what === "all" || !meta) {
        await studioApi.generateMetadata(projectId, { override_budget: true });
      }
      const next = await studioApi.generateThumbnail(projectId, { override_budget: true });
      setMeta(next);
      onThumbnail?.(next.thumbnail_url);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Generation failed.");
    } finally {
      setWorking(null);
    }
  };

  const vertical = format.includes("9:16");
  const square = format.includes("1:1");
  const hashtags = (meta?.hashtags ?? []).map((h) => (h.startsWith("#") ? h : `#${h}`));
  const everything = meta
    ? [meta.youtube_title, "", meta.description, "", hashtags.join(" ")].join("\n").trim()
    : "";

  return (
    <section
      aria-label="Publish kit"
      className="rounded-2xl border border-white/[0.08] bg-[#0c0d11] p-4 text-slate-300"
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-bricolage text-base font-semibold text-white">Publish kit</h2>
          <p className="text-[11px] text-slate-500">
            Thumbnail and SEO copy for YouTube and Instagram. Copy, download, publish.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {meta ? <CopyButton text={everything} label="title, description and hashtags" /> : null}
          {meta ? (
            <button
              type="button"
              onClick={() => void run("all")}
              disabled={busy || working !== null}
              className="inline-flex items-center gap-1.5 rounded-md border border-white/12 px-2.5 h-7 text-[11px] text-slate-300 hover:border-[#fe6e58]/60 hover:text-white disabled:opacity-40"
            >
              {working === "all" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Rewrite all
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div role="alert" className="mb-3 rounded-lg border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-300">
          {error}
        </div>
      ) : null}

      {!loaded ? (
        <div className="h-48 rounded-xl bg-white/[0.03] animate-pulse" />
      ) : !meta ? (
        <div className="rounded-xl border border-dashed border-white/12 px-6 py-10 text-center">
          <Megaphone className="mx-auto h-6 w-6 text-[#fe6e58]" />
          <p className="mt-3 text-sm font-semibold text-white">Not generated yet</p>
          <p className="mt-1 text-xs text-slate-500 max-w-md mx-auto">
            The SEO title, description, tags and thumbnail are created automatically at the end of
            production. You can also generate them now from the script.
          </p>
          <button
            type="button"
            onClick={() => void run("all")}
            disabled={busy || working !== null}
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] px-4 h-9 text-xs font-semibold text-white disabled:opacity-50"
          >
            {working ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            {working ? "Generating…" : "Generate SEO & thumbnail"}
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)] gap-4">
          {/* Thumbnail */}
          <div className="space-y-2">
            <div
              className={`relative mx-auto overflow-hidden rounded-xl border border-white/10 bg-black ${
                vertical ? "aspect-[9/16] max-h-[460px]" : square ? "aspect-square" : "aspect-video"
              } w-full`}
            >
              {meta.thumbnail_url ? (
                <img
                  key={meta.thumbnail_url}
                  src={resolveBackendUrl(meta.thumbnail_url)}
                  alt={`Thumbnail for ${meta.youtube_title}`}
                  className="h-full w-full object-cover animate-pop-in"
                />
              ) : (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-xs text-slate-500">
                  <ImageIcon className="h-6 w-6" />
                  No thumbnail yet
                </div>
              )}
              {working === "thumb" || working === "all" ? (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/60 text-xs text-white">
                  <span className="absolute inset-0 animate-shimmer" />
                  <Loader2 className="h-5 w-5 animate-spin text-[#fe6e58]" />
                  Designing thumbnail…
                </div>
              ) : null}
            </div>
            <div className="flex flex-wrap gap-2">
              {meta.thumbnail_asset_id ? (
                <a
                  href={assetDownloadUrl(meta.thumbnail_asset_id)}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-white text-black px-3 h-8 text-xs font-semibold hover:bg-white/90"
                >
                  <Download className="h-3.5 w-3.5" /> Download thumbnail
                </a>
              ) : null}
              <button
                type="button"
                onClick={() => void run("thumb")}
                disabled={busy || working !== null}
                className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-white/15 px-3 h-8 text-xs font-semibold text-slate-200 hover:border-[#fe6e58]/60 disabled:opacity-40"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${working === "thumb" ? "animate-spin" : ""}`} />
                {meta.thumbnail_url ? "Regenerate" : "Generate thumbnail"}
              </button>
              {meta.thumbnail_url ? (
                <a
                  href={resolveBackendUrl(meta.thumbnail_url)}
                  target="_blank"
                  rel="noreferrer"
                  aria-label="Open thumbnail full size"
                  className="inline-flex items-center justify-center rounded-lg border border-white/15 w-8 h-8 text-slate-300 hover:text-white"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              ) : null}
            </div>
            {meta.thumbnail_overlay_text ? (
              <p className="text-[11px] text-slate-500">
                Overlay text: <span className="text-slate-300">&ldquo;{meta.thumbnail_overlay_text}&rdquo;</span>
              </p>
            ) : null}
          </div>

          {/* SEO copy */}
          <div className="space-y-3 min-w-0">
            <Field
              icon={<Megaphone className="h-3 w-3" />}
              title="Title"
              meta={`${meta.youtube_title.length}/100`}
              copy={meta.youtube_title}
              copyLabel="title"
            >
              <p className="text-sm font-semibold text-white">{meta.youtube_title}</p>
              {meta.alternative_titles.length > 0 ? (
                <ul className="mt-2 space-y-1">
                  {meta.alternative_titles.map((t) => (
                    <li key={t} className="flex items-center justify-between gap-2 text-xs text-slate-400">
                      <span className="min-w-0">Alt: {t}</span>
                      <CopyButton text={t} label={`alternative title ${t}`} compact />
                    </li>
                  ))}
                </ul>
              ) : null}
            </Field>

            <Field
              icon={<ClipboardCopy className="h-3 w-3" />}
              title="Description"
              meta={`${meta.description.length} chars`}
              copy={meta.description}
              copyLabel="description"
            >
              <p className="max-h-44 overflow-y-auto scrollbar-thin whitespace-pre-wrap text-xs leading-relaxed text-slate-300 pr-1">
                {meta.description}
              </p>
            </Field>

            <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
              <Field icon={<Tag className="h-3 w-3" />} title="Tags" meta={`${meta.tags.length}`} copy={meta.tags.join(", ")} copyLabel="tags">
                <div className="flex flex-wrap gap-1">
                  {meta.tags.map((t) => (
                    <span key={t} className="rounded-md bg-white/[0.06] px-1.5 py-0.5 text-[10.5px] text-slate-300">
                      {t}
                    </span>
                  ))}
                </div>
              </Field>
              <Field icon={<Hash className="h-3 w-3" />} title="Hashtags" meta={`${hashtags.length}`} copy={hashtags.join(" ")} copyLabel="hashtags">
                <p className="text-xs text-sky-300">{hashtags.join(" ")}</p>
              </Field>
            </div>

            {meta.pinned_comment ? (
              <Field icon={<Megaphone className="h-3 w-3" />} title="Pinned comment" copy={meta.pinned_comment} copyLabel="pinned comment">
                <p className="text-xs text-slate-300">{meta.pinned_comment}</p>
              </Field>
            ) : null}
          </div>
        </div>
      )}
    </section>
  );
}
