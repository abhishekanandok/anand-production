"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, FolderOpen, Loader2, Play, Search, Trash2, Video } from "lucide-react";
import { ApiClientError, formatDuration, formatUsd, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import {
  LANGUAGES,
  type AutopilotStatusResponse,
  type GlobalCostSummary,
  type OutputFormat,
  type ProjectLanguage,
  type ProjectSummary,
  type VideoTemplate,
} from "@/types/studio";

type DashboardFilter = "all" | "running" | "completed";

const LENGTHS: { seconds: number; label: string }[] = [
  { seconds: 30, label: "30s" },
  { seconds: 45, label: "45s" },
  { seconds: 60, label: "1 min" },
  { seconds: 90, label: "90s" },
  { seconds: 180, label: "3 min" },
];

function statusPillClass(status: string): string {
  switch (status) {
    case "completed":
      return "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/30";
    case "running":
    case "queued":
      return "bg-[#fe6e58]/14 text-[#fe6e58] border-[#fe6e58]/35";
    case "failed":
      return "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/30";
    default:
      return "bg-muted/70 text-muted-foreground border-border";
  }
}

function errorInfo(err: unknown, fallback: string): { message: string; hint?: string | null } {
  return err instanceof ApiClientError
    ? { message: err.message, hint: err.recoveryHint }
    : { message: fallback };
}

export function DashboardClient() {
  const router = useRouter();
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [costs, setCosts] = useState<GlobalCostSummary | null>(null);
  const [templates, setTemplates] = useState<VideoTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [workerMap, setWorkerMap] = useState<Record<string, AutopilotStatusResponse>>({});
  const [filterMode, setFilterMode] = useState<DashboardFilter>("all");
  const [query, setQuery] = useState("");

  const [topic, setTopic] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [language, setLanguage] = useState<ProjectLanguage>("Hinglish");
  const [format, setFormat] = useState<OutputFormat>("Shorts 9:16");
  const [seconds, setSeconds] = useState(60);
  const [creating, setCreating] = useState(false);

  const fetchAll = useCallback(
    () =>
      Promise.all([
        studioApi.listProjects(),
        studioApi.getCostSummary(),
        studioApi.listVideoTemplates().catch(() => [] as VideoTemplate[]),
      ]),
    []
  );

  useEffect(() => {
    let active = true;
    fetchAll()
      .then(([projRes, costRes, tpls]) => {
        if (!active) return;
        setProjects(projRes.items);
        setCosts(costRes);
        setTemplates(tpls);
        setError(null);
      })
      .catch((err) => {
        if (active) setError(errorInfo(err, "Failed to load the studio."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [fetchAll]);

  useAutopilotWorker({
    projectId: null,
    enabled: projects.length > 0,
    onSnapshot: (items) => {
      const next: Record<string, AutopilotStatusResponse> = {};
      for (const item of items) {
        if (item.status !== "idle") next[item.project_id] = item;
      }
      setWorkerMap(next);
    },
    onStatus: (item) => {
      setWorkerMap((prev) => ({ ...prev, [item.project_id]: item }));
      if (item.status === "completed" || item.status === "failed") {
        studioApi
          .listProjects()
          .then((res) => setProjects(res.items))
          .catch(() => {});
      }
    },
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (topic.trim().length < 2) {
      setError({ message: "Write what the video is about (at least 2 characters)." });
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const created = await studioApi.createProject({
        topic: topic.trim(),
        language,
        output_format: format,
        target_duration_seconds: seconds,
        autonomous_mode: true,
        template_id: templateId || undefined,
      });
      await studioApi.startProjectAutopilot(created.id, {
        youtube_trend_strategy: true,
        override_budget: true,
      });
      router.push(`/projects/${created.id}`);
    } catch (err) {
      setError(errorInfo(err, "Could not create the video."));
      setCreating(false);
    }
  };

  const handleDelete = async (id: string, title: string) => {
    if (!window.confirm(`Delete "${title}"? This cannot be undone.`)) return;
    setDeletingId(id);
    try {
      await studioApi.deleteProject(id);
      setProjects((prev) => prev.filter((p) => p.id !== id));
    } catch (err) {
      setError(errorInfo(err, "Delete failed."));
    } finally {
      setDeletingId(null);
    }
  };

  const filtered = projects.filter((p) => {
    const st = workerMap[p.id]?.status || p.status;
    if (filterMode === "running" && st !== "running") return false;
    if (filterMode === "completed" && st !== "completed") return false;
    const q = query.trim().toLowerCase();
    return !q || p.title.toLowerCase().includes(q) || p.topic.toLowerCase().includes(q);
  });

  const chip = (active: boolean) =>
    `rounded-full border px-3 py-1 text-xs transition ${
      active
        ? "border-[#fe6e58] bg-[#fe6e58]/14 text-foreground font-semibold"
        : "border-border bg-card/60 text-muted-foreground hover:text-foreground"
    }`;

  return (
    <div className="space-y-8 animate-fade-in-up">
      <header className="glass-surface p-6 sm:p-7 space-y-4">
        <div>
          <h1 className="font-bricolage text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
            Make a video
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Describe it once. The studio writes, casts, voices, animates, scores and edits it.
          </p>
        </div>

        <form onSubmit={(e) => void handleCreate(e)} className="space-y-3">
          <div className="flex flex-col sm:flex-row gap-3">
            <input
              type="text"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="e.g. Why do cats always land on their feet?"
              aria-label="Video topic"
              className="flex-1 rounded-2xl border border-border bg-card/75 px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-[#fe6e58] focus:outline-none"
            />
            <button
              type="submit"
              disabled={creating}
              className="inline-flex items-center justify-center gap-2 rounded-2xl bg-[#fe6e58] hover:bg-[#f45b43] disabled:opacity-50 px-6 py-3 text-sm font-semibold text-white transition shrink-0"
            >
              {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              {creating ? "Starting..." : "Create video"}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Template"
              value={templateId}
              onChange={(e) => {
                setTemplateId(e.target.value);
                const t = templates.find((x) => x.id === e.target.value);
                if (t) {
                  setFormat(t.default_format);
                  setSeconds(t.default_seconds);
                }
              }}
              className="rounded-full border border-border bg-card/75 px-3 py-1 text-xs text-foreground"
            >
              <option value="">Template: let the AI decide</option>
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  Template: {t.name}
                </option>
              ))}
            </select>
            {(["Shorts 9:16", "YouTube 16:9"] as OutputFormat[]).map((f) => (
              <button key={f} type="button" onClick={() => setFormat(f)} className={chip(format === f)}>
                {f}
              </button>
            ))}
            {LENGTHS.map((l) => (
              <button
                key={l.seconds}
                type="button"
                onClick={() => setSeconds(l.seconds)}
                className={chip(seconds === l.seconds)}
              >
                {l.label}
              </button>
            ))}
            {LANGUAGES.map((lang) => (
              <button key={lang} type="button" onClick={() => setLanguage(lang)} className={chip(language === lang)}>
                {lang}
              </button>
            ))}
            <Link href="/projects/new" className="text-xs text-muted-foreground hover:text-foreground ml-auto">
              More options
            </Link>
          </div>
        </form>
      </header>

      {error ? (
        <div
          role="alert"
          className="glass-surface border-rose-500/45 bg-rose-500/10 p-4 flex items-start gap-3"
        >
          <AlertTriangle className="h-5 w-5 text-rose-500 shrink-0 mt-0.5" />
          <div>
            <div className="text-sm font-medium text-rose-600 dark:text-rose-200">{error.message}</div>
            {error.hint ? (
              <div className="text-xs text-rose-500/90 dark:text-rose-300/80 mt-1">{error.hint}</div>
            ) : null}
          </div>
        </div>
      ) : null}

      <section className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="font-bricolage text-xl font-bold text-foreground">Your videos</h2>
            {costs ? (
              <p className="text-xs text-muted-foreground">
                AI spend this month: {formatUsd(costs.current_month_actual_usd)}
              </p>
            ) : null}
          </div>
          {projects.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search..."
                  className="rounded-full border border-border bg-card/80 pl-8 pr-3.5 py-1.5 text-xs text-foreground"
                />
              </div>
              {(
                [
                  ["all", "All"],
                  ["running", "Producing"],
                  ["completed", "Done"],
                ] as const
              ).map(([id, label]) => (
                <button key={id} type="button" onClick={() => setFilterMode(id)} className={chip(filterMode === id)}>
                  {label}
                </button>
              ))}
            </div>
          ) : null}
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {[1, 2, 3].map((n) => (
              <div key={n} className="h-36 glass-surface animate-pulse" />
            ))}
          </div>
        ) : projects.length === 0 ? (
          <div className="glass-surface border-dashed p-10 text-center">
            <Video className="h-8 w-8 text-[#fe6e58] mx-auto" />
            <p className="mt-3 text-sm text-muted-foreground">
              No videos yet. Type a topic above and press Create video.
            </p>
          </div>
        ) : filtered.length === 0 ? (
          <div className="glass-surface p-8 text-center text-sm text-muted-foreground">
            Nothing matches.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {filtered.map((p) => {
              const worker = workerMap[p.id];
              const st = worker?.status || p.status;
              const running = st === "running";
              return (
                <article
                  key={p.id}
                  className="glass-surface hover:border-[#fe6e58]/50 p-4 flex flex-col justify-between gap-3 transition"
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-3">
                      <Link
                        href={`/projects/${p.id}`}
                        className="font-bricolage text-sm font-bold text-foreground line-clamp-2 hover:text-[#fe6e58]"
                      >
                        {p.title}
                      </Link>
                      <span
                        className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize ${statusPillClass(st)}`}
                      >
                        {running ? "producing" : st.replaceAll("_", " ")}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      {p.output_format} · {p.language} · {formatDuration(p.target_duration_seconds)}
                    </p>
                    {running && worker ? (
                      <div className="space-y-1">
                        <div className="h-1.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#fe6e58] transition-all duration-300"
                            style={{ width: `${worker.progress_pct ?? 0}%` }}
                          />
                        </div>
                        <p className="text-[11px] text-muted-foreground truncate">
                          {worker.stage_label} · {worker.detail}
                        </p>
                      </div>
                    ) : null}
                  </div>
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      aria-label={`Delete ${p.title}`}
                      disabled={deletingId === p.id}
                      onClick={() => void handleDelete(p.id, p.title)}
                      className="rounded-full border border-border hover:border-rose-500/50 hover:text-rose-500 p-2 text-muted-foreground transition disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                    <Link
                      href={`/projects/${p.id}`}
                      className="inline-flex items-center gap-1.5 rounded-full bg-card hover:bg-[#fe6e58] hover:text-white border border-border px-3.5 py-1.5 text-xs font-semibold text-foreground transition"
                    >
                      <FolderOpen className="h-3.5 w-3.5" />
                      Open editor
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
