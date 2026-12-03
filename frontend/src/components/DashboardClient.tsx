"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Cpu,
  DollarSign,
  FolderOpen,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Video,
} from "lucide-react";
import { ApiClientError, formatDuration, formatUsd, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import { AutoModeStageTracker } from "@/components/AutoModeStageTracker";
import type {
  AutopilotStatusResponse,
  GlobalCostSummary,
  ProjectSummary,
  ProvidersStatusResponse,
} from "@/types/studio";

type DashboardFilter = "all" | "auto" | "running" | "completed";

function statusPillClass(status: string): string {
  switch (status) {
    case "completed":
      return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/35";
    case "running":
      return "bg-primary/15 text-primary border-primary/40";
    case "failed":
      return "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/35";
    case "waiting_for_approval":
      return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/35";
    default:
      return "bg-white/60 dark:bg-white/10 text-muted-foreground border-black/10 dark:border-white/15";
  }
}

export function DashboardClient() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [costs, setCosts] = useState<GlobalCostSummary | null>(null);
  const [providers, setProviders] = useState<ProvidersStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(
    null
  );
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [workerMap, setWorkerMap] = useState<Record<string, AutopilotStatusResponse>>({});
  const [filterMode, setFilterMode] = useState<DashboardFilter>("all");
  const [query, setQuery] = useState("");

  const fetchAll = useCallback(async () => {
    const [projRes, costRes, provRes] = await Promise.all([
      studioApi.listProjects(),
      studioApi.getCostSummary(),
      studioApi.getProvidersStatus(),
    ]);
    return { projRes, costRes, provRes };
  }, []);

  const hasAutoOrRunning = projects.some(
    (p) => p.autonomous_mode || p.status === "running"
  );

  useAutopilotWorker({
    projectId: null,
    enabled: hasAutoOrRunning,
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

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { projRes, costRes, provRes } = await fetchAll();
      setProjects(projRes.items);
      setCosts(costRes);
      setProviders(provRes);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      } else {
        setError({ message: "Failed to load studio dashboard." });
      }
    } finally {
      setLoading(false);
    }
  }, [fetchAll]);

  useEffect(() => {
    let active = true;
    fetchAll()
      .then(({ projRes, costRes, provRes }) => {
        if (!active) return;
        setProjects(projRes.items);
        setCosts(costRes);
        setProviders(provRes);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiClientError) {
          setError({ message: err.message, hint: err.recoveryHint });
        } else {
          setError({ message: "Failed to load studio dashboard." });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [fetchAll]);

  const handleDelete = async (id: string, title: string) => {
    if (!window.confirm(`Delete project "${title}"? This cannot be undone.`)) {
      return;
    }
    setDeletingId(id);
    try {
      await studioApi.deleteProject(id);
      setProjects((prev) => prev.filter((p) => p.id !== id));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setDeletingId(null);
    }
  };

  const configuredTasks = providers?.tasks.filter((t) => t.is_valid).length ?? 0;
  const totalTasks = providers?.tasks.length ?? 0;
  const activeWorkers = Object.values(workerMap).filter((w) => w.status === "running");

  const budgetPct =
    costs && costs.monthly_budget_usd > 0
      ? Math.min(
          100,
          Math.round((costs.current_month_actual_usd / costs.monthly_budget_usd) * 100)
        )
      : 0;

  const filteredProjects = projects.filter((project) => {
    const worker = workerMap[project.id];
    const effectiveStatus = worker?.status || project.status;
    if (filterMode === "auto" && !project.autonomous_mode) return false;
    if (filterMode === "running" && effectiveStatus !== "running") return false;
    if (filterMode === "completed" && effectiveStatus !== "completed") return false;
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      return (
        project.title.toLowerCase().includes(q) ||
        project.topic.toLowerCase().includes(q) ||
        project.category.toLowerCase().includes(q)
      );
    }
    return true;
  });

  return (
    <div className="space-y-8 animate-fade-in-up">
      {/* Apple Glass Hero Header */}
      <header className="glass-surface p-6 sm:p-7 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-5">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-[11px] font-medium text-primary mb-3">
            <Sparkles className="h-3.5 w-3.5" />
            Gemini Autonomous Pipeline
          </div>
          <h1 className="font-bricolage text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
            Production Studio
          </h1>
          <p className="text-sm text-muted-foreground mt-1.5 max-w-xl">
            Orchestrate cinematic documentaries, 3D visuals, and short-form stories with
            live background worker tracking.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => void loadData()}
            className="inline-flex items-center gap-2 rounded-full border border-white/60 dark:border-white/15 bg-white/70 dark:bg-white/5 hover:bg-white dark:hover:bg-white/10 px-4 py-2.5 text-sm font-medium text-foreground transition backdrop-blur-xl"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <Link
            href="/projects/new"
            className="inline-flex items-center gap-2 rounded-full bg-primary hover:opacity-95 px-5 py-2.5 text-sm font-semibold text-primary-foreground transition shadow-[0_10px_28px_-6px_hsl(var(--primary)/0.65)]"
          >
            <Plus className="h-4 w-4" />
            Create Project
          </Link>
        </div>
      </header>

      {error ? (
        <div
          role="alert"
          className="glass-surface border-rose-500/45 bg-rose-500/10 p-4 flex items-start justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-sm font-medium text-rose-600 dark:text-rose-200">
                {error.message}
              </div>
              {error.hint ? (
                <div className="text-xs text-rose-500/90 dark:text-rose-300/80 mt-1">
                  {error.hint}
                </div>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            onClick={() => void loadData()}
            className="rounded-full bg-rose-500/20 hover:bg-rose-500/30 px-3.5 py-1.5 text-xs font-medium text-rose-600 dark:text-rose-200 transition"
          >
            Retry
          </button>
        </div>
      ) : null}

      {/* Apple Glass Bento Summary Cards */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-5">
        <div className="badge w-full justify-between !p-5 !h-auto">
          <div className="space-y-1">
            <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              Projects
            </div>
            <div className="font-bricolage text-3xl font-bold text-foreground">
              {projects.length}
            </div>
            <div className="text-xs text-muted-foreground">
              {activeWorkers.length > 0
                ? `${activeWorkers.length} worker running live`
                : "Stored in Cloud MongoDB"}
            </div>
          </div>
          <div className="h-12 w-12 rounded-2xl bg-primary/15 border border-primary/30 flex items-center justify-center text-primary shrink-0">
            <Video className="h-5 w-5" />
          </div>
        </div>

        <div className="badge w-full flex-col !items-stretch !p-5 !h-auto gap-3">
          <div className="flex items-center justify-between">
            <div className="space-y-1">
              <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                Monthly Spend
              </div>
              <div className="font-bricolage text-3xl font-bold text-foreground">
                {costs ? formatUsd(costs.current_month_actual_usd) : "$0.00"}
              </div>
            </div>
            <div className="h-12 w-12 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center text-emerald-500 shrink-0">
              <DollarSign className="h-5 w-5" />
            </div>
          </div>
          <div className="space-y-1">
            <div className="h-1.5 w-full rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
              <div
                className="h-full rounded-full bg-emerald-500 transition-all"
                style={{ width: `${budgetPct}%` }}
              />
            </div>
            <div className="text-xs text-muted-foreground">
              Budget: {costs ? formatUsd(costs.monthly_budget_usd) : "$50.00"} / mo
            </div>
          </div>
        </div>

        <div className="badge w-full justify-between !p-5 !h-auto">
          <div className="space-y-1">
            <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
              AI Task Routing
            </div>
            <div className="font-bricolage text-3xl font-bold text-foreground">
              {configuredTasks} / {totalTasks} Ready
            </div>
            <Link
              href="/settings"
              className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-primary hover:opacity-80"
            >
              Inspect providers &amp; tools <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="h-12 w-12 rounded-2xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center text-cyan-500 shrink-0">
            <Cpu className="h-5 w-5" />
          </div>
        </div>
      </section>

      {/* Live Auto Mode Background Worker Spotlight */}
      {activeWorkers.length > 0 ? (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bricolage text-sm font-semibold uppercase tracking-wider text-primary flex items-center gap-2">
              <Sparkles className="h-4 w-4" />
              Live Auto Mode Worker
            </h2>
          </div>
          <div className="space-y-3">
            {activeWorkers.map((w) => {
              const proj = projects.find((p) => p.id === w.project_id);
              return (
                <AutoModeStageTracker
                  key={w.project_id}
                  autopilot={w}
                  projectTitle={proj?.title}
                  projectHref={`/projects/${w.project_id}`}
                  compact
                />
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Projects Section */}
      <section className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="font-bricolage text-xl font-bold text-foreground">
            Your Projects
          </h2>

          {projects.length > 0 ? (
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search projects..."
                  className="rounded-full border border-white/60 dark:border-white/10 bg-white/65 dark:bg-white/5 pl-8 pr-3.5 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/50 backdrop-blur-xl"
                />
              </div>
              <div className="inline-flex rounded-full border border-white/60 dark:border-white/10 bg-white/60 dark:bg-white/5 p-0.5 backdrop-blur-xl text-xs">
                {(
                  [
                    ["all", "All"],
                    ["auto", "Auto Mode"],
                    ["running", "Running"],
                    ["completed", "Completed"],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setFilterMode(id)}
                    className={`rounded-full px-3 py-1 transition font-medium ${
                      filterMode === id
                        ? "bg-primary text-primary-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {[1, 2].map((n) => (
              <div
                key={n}
                className="h-48 glass-surface animate-pulse"
              />
            ))}
          </div>
        ) : projects.length === 0 ? (
          <div className="glass-surface border-dashed p-12 text-center">
            <div className="h-14 w-14 rounded-2xl bg-primary/15 border border-primary/30 flex items-center justify-center text-primary mx-auto">
              <Video className="h-7 w-7" />
            </div>
            <h3 className="mt-4 font-bricolage text-lg font-semibold text-foreground">
              No projects yet
            </h3>
            <p className="mt-1 text-sm text-muted-foreground max-w-md mx-auto">
              Start your first AI video project by choosing a topic, language (Hinglish,
              Hindi, or English), style, and target duration.
            </p>
            <Link
              href="/projects/new"
              className="mt-5 inline-flex items-center gap-2 rounded-full bg-primary hover:opacity-95 px-5 py-2.5 text-sm font-semibold text-primary-foreground transition shadow-[0_10px_28px_-6px_hsl(var(--primary)/0.65)]"
            >
              <Plus className="h-4 w-4" />
              Create First Project
            </Link>
          </div>
        ) : filteredProjects.length === 0 ? (
          <div className="glass-surface p-8 text-center text-sm text-muted-foreground">
            No projects match the current filter.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {filteredProjects.map((project) => {
              const worker = workerMap[project.id];
              return (
                <article
                  key={project.id}
                  className="glass-surface hover:border-primary/40 p-5 flex flex-col justify-between transition duration-200 hover:-translate-y-0.5"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h3 className="font-bricolage text-base font-bold text-foreground line-clamp-1">
                          {project.title}
                        </h3>
                        <p className="text-xs text-muted-foreground mt-0.5 line-clamp-1">
                          Topic: {project.topic}
                        </p>
                      </div>
                      <span
                        className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${statusPillClass(
                          worker?.status || project.status
                        )}`}
                      >
                        {(worker?.status || project.status).replaceAll("_", " ")}
                      </span>
                    </div>

                    <div className="mt-4 flex flex-wrap gap-2 text-xs text-foreground/90">
                      <span className="rounded-full bg-black/5 dark:bg-white/10 border border-black/5 dark:border-white/10 px-2.5 py-1">
                        {project.category}
                      </span>
                      <span className="rounded-full bg-black/5 dark:bg-white/10 border border-black/5 dark:border-white/10 px-2.5 py-1">
                        {project.language}
                      </span>
                      <span className="rounded-full bg-black/5 dark:bg-white/10 border border-black/5 dark:border-white/10 px-2.5 py-1">
                        {formatDuration(project.target_duration_seconds)}
                      </span>
                      <span className="rounded-full bg-black/5 dark:bg-white/10 border border-black/5 dark:border-white/10 px-2.5 py-1">
                        {project.output_format}
                      </span>
                      {project.autonomous_mode ? (
                        <span className="rounded-full bg-primary/15 border border-primary/35 text-primary px-2.5 py-1 font-medium inline-flex items-center gap-1">
                          <Sparkles className="h-3 w-3" />
                          Auto Mode
                        </span>
                      ) : null}
                    </div>

                    {worker ? (
                      <div className="mt-3.5 glass-subtle px-3.5 py-2.5 text-[11px] space-y-1.5 border-primary/25">
                        <div className="flex items-center justify-between font-semibold text-foreground">
                          <span>
                            {worker.stage_label ||
                              worker.current_step.replaceAll("_", " ")}
                          </span>
                          <span className="text-primary">{worker.progress_pct ?? 0}%</span>
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-primary to-amber-400 transition-all duration-300"
                            style={{ width: `${worker.progress_pct ?? 0}%` }}
                          />
                        </div>
                        {worker.detail ? (
                          <div className="text-muted-foreground truncate">
                            {worker.detail}
                          </div>
                        ) : null}
                      </div>
                    ) : null}
                  </div>

                  <div className="mt-5 pt-4 border-t border-black/5 dark:border-white/10 flex items-center justify-between gap-3 text-xs">
                    <div className="text-muted-foreground space-x-3">
                      <span>
                        Stage:{" "}
                        <strong className="text-foreground capitalize">
                          {project.current_stage}
                        </strong>
                      </span>
                      <span>
                        Tasks:{" "}
                        <strong className="text-foreground">
                          {project.completed_tasks}/
                          {project.completed_tasks + project.pending_tasks}
                        </strong>
                      </span>
                      <span>
                        Est:{" "}
                        <strong className="text-foreground">
                          {formatUsd(project.estimated_cost_usd)}
                        </strong>
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        aria-label={`Delete ${project.title}`}
                        disabled={deletingId === project.id}
                        onClick={() => void handleDelete(project.id, project.title)}
                        className="rounded-full border border-white/60 dark:border-white/10 hover:border-rose-500/50 hover:text-rose-400 p-2 text-muted-foreground transition disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                      <Link
                        href={`/projects/${project.id}`}
                        className="inline-flex items-center gap-1.5 rounded-full bg-white/75 dark:bg-white/10 hover:bg-primary hover:text-primary-foreground border border-white/60 dark:border-white/15 px-3.5 py-1.5 text-xs font-semibold text-foreground transition"
                      >
                        <FolderOpen className="h-3.5 w-3.5" />
                        Open
                      </Link>
                    </div>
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
