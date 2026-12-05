"use client";

import Link from "next/link";
import { Clock, Globe2, Loader2, MonitorPlay, Smartphone, Square, Trash2 } from "lucide-react";
import { formatDuration, formatUsd, resolveBackendUrl } from "@/lib/api";
import type { AutopilotStatusResponse, ProjectSummary } from "@/types/studio";

/** Effective status of a video: the live autopilot state wins over the stored project status. */
export function videoStatus(p: ProjectSummary, live?: AutopilotStatusResponse): string {
  const s = live?.status;
  if (s === "running" || s === "queued") return "running";
  if (s === "completed" || s === "failed") return s;
  if (s === "awaiting_review") return "waiting_for_approval";
  if (s === "stopped") return "cancelled";
  return p.status;
}

const STATUS_STYLE: Record<string, { label: string; cls: string }> = {
  running: { label: "In production", cls: "bg-[#fe6e58]/14 text-[#fe6e58] border-[#fe6e58]/30" },
  pending: { label: "Queued", cls: "bg-[#fe6e58]/10 text-[#fe6e58] border-[#fe6e58]/25" },
  completed: { label: "Ready", cls: "bg-emerald-500/12 text-emerald-500 border-emerald-500/30" },
  failed: { label: "Needs attention", cls: "bg-rose-500/12 text-rose-500 border-rose-500/30" },
  waiting_for_approval: { label: "Needs your review", cls: "bg-amber-500/12 text-amber-500 border-amber-500/30" },
  cancelled: { label: "Stopped", cls: "bg-muted text-muted-foreground border-border" },
  draft: { label: "Draft", cls: "bg-muted text-muted-foreground border-border" },
};

export function StatusPill({ status }: { status: string }) {
  const st = STATUS_STYLE[status] ?? STATUS_STYLE.draft;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10.5px] font-semibold ${st.cls}`}
    >
      {status === "running" ? (
        <span className="relative flex h-1.5 w-1.5">
          <span className="absolute inset-0 rounded-full bg-current animate-live-ping" />
          <span className="relative h-1.5 w-1.5 rounded-full bg-current" />
        </span>
      ) : null}
      {st.label}
    </span>
  );
}

export function FormatIcon({ format, className = "h-3.5 w-3.5" }: { format: string; className?: string }) {
  if (format.includes("9:16")) return <Smartphone className={className} />;
  if (format.includes("1:1")) return <Square className={className} />;
  return <MonitorPlay className={className} />;
}

const POSTERS = [
  ["#ff8a5b", "#e0426a"],
  ["#6366f1", "#0ea5e9"],
  ["#10b981", "#0e7490"],
  ["#f59e0b", "#ef4444"],
  ["#a855f7", "#ec4899"],
  ["#14b8a6", "#6366f1"],
];

function posterFor(id: string): [string, string] {
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return POSTERS[h % POSTERS.length] as [string, string];
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow ? (
          <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-[#fe6e58]">{eyebrow}</p>
        ) : null}
        <h1 className="mt-1 font-bricolage text-3xl font-bold tracking-tight text-foreground">{title}</h1>
        {description ? <p className="mt-1.5 text-sm text-muted-foreground max-w-2xl">{description}</p> : null}
      </div>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export function VideoCard({
  project,
  live,
  onDelete,
  deleting,
}: {
  project: ProjectSummary;
  live?: AutopilotStatusResponse;
  onDelete?: (p: ProjectSummary) => void;
  deleting?: boolean;
}) {
  const status = videoStatus(project, live);
  const [c1, c2] = posterFor(project.id);
  const pct = status === "running" ? (live?.progress_pct ?? 0) : null;
  const cost = project.actual_cost_usd || project.estimated_cost_usd;
  return (
    <article className="group relative rounded-2xl border border-border bg-card/70 overflow-hidden transition hover:border-[#fe6e58]/40 hover:-translate-y-0.5 hover:shadow-[0_18px_40px_-20px_rgba(0,0,0,0.6)] animate-fade-in-up">
      <Link href={`/projects/${project.id}`} className="block">
        <div
          className="relative aspect-video overflow-hidden"
          style={{ background: `linear-gradient(135deg, ${c1}, ${c2})` }}
        >
          {project.cover_url ? (
            <>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={resolveBackendUrl(project.cover_url)}
                alt=""
                loading="lazy"
                className="absolute inset-0 h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.04]"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/10 to-transparent" />
            </>
          ) : (
            <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_20%,rgba(255,255,255,0.25),transparent_55%)]" />
          )}
          <div className="absolute inset-0 p-4 flex flex-col justify-end">
            <p className="font-bricolage text-lg font-bold leading-snug text-white line-clamp-2 drop-shadow">
              {project.title}
            </p>
          </div>
          <div className="absolute top-3 left-3">
            <StatusPill status={status} />
          </div>
          {status === "running" ? (
            <div className="absolute inset-x-0 bottom-0 h-1 bg-black/30">
              <div
                className="h-full bg-white/90 transition-all duration-700"
                style={{ width: `${pct}%` }}
              />
            </div>
          ) : null}
        </div>
        <div className="p-4 space-y-2">
          <p className="text-xs text-muted-foreground line-clamp-1">
            {status === "running"
              ? `${live?.stage_label ?? "Working"} · ${pct}%`
              : project.additional_instructions?.trim() ||
                (project.topic.trim() !== project.title.trim() ? project.topic : "Open in the editor")}
          </p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <FormatIcon format={project.output_format} /> {project.output_format}
            </span>
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" /> {formatDuration(project.target_duration_seconds)}
            </span>
            <span className="inline-flex items-center gap-1">
              <Globe2 className="h-3.5 w-3.5" /> {project.language}
            </span>
            {cost > 0 ? <span>{formatUsd(cost)}</span> : null}
          </div>
        </div>
      </Link>
      {onDelete ? (
        <button
          type="button"
          onClick={() => onDelete(project)}
          disabled={deleting}
          aria-label={`Delete ${project.title}`}
          className="absolute top-3 right-3 h-8 w-8 rounded-lg bg-black/45 text-white/80 backdrop-blur flex items-center justify-center opacity-0 group-hover:opacity-100 focus:opacity-100 hover:bg-rose-600 hover:text-white transition"
        >
          {deleting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
        </button>
      ) : null}
    </article>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-border bg-card/40 px-6 py-14 text-center">
      <div className="mx-auto h-12 w-12 rounded-2xl bg-[#fe6e58]/12 text-[#fe6e58] flex items-center justify-center">
        {icon}
      </div>
      <h3 className="mt-4 font-bricolage text-lg font-semibold text-foreground">{title}</h3>
      <p className="mt-1 text-sm text-muted-foreground max-w-md mx-auto">{description}</p>
      {action ? <div className="mt-5 flex justify-center">{action}</div> : null}
    </div>
  );
}

export const primaryButton =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] px-4 h-10 text-sm font-semibold text-white shadow-[0_10px_24px_-12px_rgba(254,110,88,0.9)] transition hover:brightness-110 active:scale-[0.98] disabled:opacity-50 disabled:pointer-events-none";

export const secondaryButton =
  "inline-flex items-center justify-center gap-2 rounded-xl border border-border bg-card/70 px-4 h-10 text-sm font-medium text-foreground transition hover:border-[#fe6e58]/50 hover:bg-foreground/[0.04] disabled:opacity-50";
