"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertTriangle, Film, Plus, Search } from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import { EmptyState, PageHeader, VideoCard, primaryButton, videoStatus } from "@/components/StudioUI";
import type { AutopilotStatusResponse, ProjectSummary } from "@/types/studio";

type Filter = "all" | "running" | "completed" | "failed" | "draft";

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "running", label: "In production" },
  { id: "completed", label: "Ready" },
  { id: "failed", label: "Needs attention" },
  { id: "draft", label: "Drafts" },
];

/** Every video, searchable and filterable. */
export function VideoLibraryClient() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(null);
  const [live, setLive] = useState<Record<string, AutopilotStatusResponse>>({});
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"newest" | "oldest" | "title">("newest");
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .listProjects()
      .then((res) => active && setProjects(res.items))
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? { message: err.message, hint: err.recoveryHint }
            : { message: "Failed to load videos." }
        );
      })
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  useAutopilotWorker({
    projectId: null,
    enabled: projects.length > 0,
    onSnapshot: (items) => {
      const next: Record<string, AutopilotStatusResponse> = {};
      for (const item of items) if (item.status !== "idle") next[item.project_id] = item;
      setLive(next);
    },
    onStatus: (item) => setLive((prev) => ({ ...prev, [item.project_id]: item })),
  });

  const handleDelete = async (p: ProjectSummary) => {
    if (!window.confirm(`Delete "${p.title}"? This cannot be undone.`)) return;
    setDeletingId(p.id);
    try {
      await studioApi.deleteProject(p.id);
      setProjects((prev) => prev.filter((x) => x.id !== p.id));
    } catch (err) {
      setError({ message: err instanceof ApiClientError ? err.message : "Delete failed." });
    } finally {
      setDeletingId(null);
    }
  };

  const counts = projects.reduce<Record<string, number>>((acc, p) => {
    const st = videoStatus(p, live[p.id]);
    const key = st === "running" || st === "pending" ? "running" : st === "completed" ? st : st === "failed" || st === "waiting_for_approval" || st === "cancelled" ? "failed" : "draft";
    acc[key] = (acc[key] ?? 0) + 1;
    acc.all = (acc.all ?? 0) + 1;
    return acc;
  }, {});

  const q = query.trim().toLowerCase();
  const visible = projects
    .filter((p) => {
      const st = videoStatus(p, live[p.id]);
      const bucket = st === "running" || st === "pending" ? "running" : st === "completed" ? st : st === "failed" || st === "waiting_for_approval" || st === "cancelled" ? "failed" : "draft";
      if (filter !== "all" && bucket !== filter) return false;
      return !q || p.title.toLowerCase().includes(q) || p.topic.toLowerCase().includes(q);
    })
    .sort((a, b) =>
      sort === "title"
        ? a.title.localeCompare(b.title)
        : sort === "oldest"
          ? a.created_at.localeCompare(b.created_at)
          : b.created_at.localeCompare(a.created_at)
    );

  return (
    <div className="space-y-6 animate-fade-in-up">
      <PageHeader
        eyebrow="Library"
        title="Videos"
        description="Every film the studio has made or is making. Open one to watch it being edited live."
        actions={
          <Link href="/projects/new" className={primaryButton}>
            <Plus className="h-4 w-4" /> New video
          </Link>
        }
      />

      {error ? (
        <div role="alert" className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-500 dark:text-rose-200 flex gap-3">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold">{error.message}</div>
            {error.hint ? <div className="text-xs opacity-80 mt-0.5">{error.hint}</div> : null}
          </div>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by title or topic"
            aria-label="Search videos"
            className="w-full h-10 rounded-xl border border-border bg-card/70 pl-9 pr-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-[#fe6e58] focus:outline-none"
          />
        </div>
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter videos">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              role="tab"
              aria-selected={filter === f.id}
              onClick={() => setFilter(f.id)}
              className={`h-8 rounded-full border px-3 text-xs transition ${
                filter === f.id
                  ? "border-[#fe6e58] bg-[#fe6e58]/12 text-foreground font-semibold"
                  : "border-border text-muted-foreground hover:text-foreground"
              }`}
            >
              {f.label}
              <span className="ml-1.5 tabular-nums opacity-70">{counts[f.id] ?? 0}</span>
            </button>
          ))}
        </div>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value as typeof sort)}
          aria-label="Sort videos"
          className="ml-auto h-9 rounded-xl border border-border bg-card/70 px-3 text-xs text-foreground focus:outline-none"
        >
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="title">Title A–Z</option>
        </select>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-60 rounded-2xl border border-border bg-card/50 animate-pulse" />
          ))}
        </div>
      ) : visible.length === 0 && !error ? (
        <EmptyState
          icon={<Film className="h-5 w-5" />}
          title={projects.length === 0 ? "No videos yet" : "Nothing matches"}
          description={
            projects.length === 0
              ? "Your films will appear here."
              : "Try a different search or filter."
          }
          action={
            projects.length === 0 ? (
              <Link href="/projects/new" className={primaryButton}>
                <Plus className="h-4 w-4" /> Create video
              </Link>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {visible.map((p) => (
            <VideoCard
              key={p.id}
              project={p}
              live={live[p.id]}
              onDelete={(x) => void handleDelete(x)}
              deleting={deletingId === p.id}
            />
          ))}
        </div>
      )}
    </div>
  );
}
