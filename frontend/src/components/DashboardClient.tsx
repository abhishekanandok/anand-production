"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  DollarSign,
  FolderOpen,
  Play,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Video,
} from "lucide-react";
import { ApiClientError, formatDuration, formatUsd, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import { AutoModeStageTracker } from "@/components/AutoModeStageTracker";
import {
  LANGUAGES,
  VIDEO_FOCUS_OPTIONS,
  type AutopilotStatusResponse,
  type GlobalCostSummary,
  type OutputFormat,
  type ProjectLanguage,
  type ProjectSummary,
  type ProvidersStatusResponse,
  type VideoFocus,
} from "@/types/studio";

type DashboardFilter = "all" | "auto" | "running" | "completed";

function statusPillClass(status: string): string {
  switch (status) {
    case "completed":
      return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/35";
    case "running":
      return "bg-[#fe6e58]/15 text-[#fe6e58] border-[#fe6e58]/40";
    case "failed":
      return "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/35";
    case "waiting_for_approval":
      return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/35";
    default:
      return "bg-muted text-muted-foreground border-border";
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
  const [quickTopic, setQuickTopic] = useState("");
  const [quickFocus, setQuickFocus] = useState<VideoFocus>("auto");
  const [quickLanguage, setQuickLanguage] = useState<ProjectLanguage>("Hinglish");
  const [quickFormat, setQuickFormat] = useState<OutputFormat>("Shorts 9:16");
  const [quickCreating, setQuickCreating] = useState(false);

  const handleQuickCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (quickTopic.trim().length < 2) {
      setError({ message: "Enter a topic or story idea (at least 2 characters)." });
      return;
    }
    setQuickCreating(true);
    setError(null);
    try {
      const created = await studioApi.createProject({
        topic: quickTopic.trim(),
        video_focus: quickFocus,
        language: quickLanguage,
        output_format: quickFormat,
        target_duration_seconds: 60,
        autonomous_mode: true,
      });
      window.location.href = `/projects/${created.id}?autopilot=1`;
    } catch (err) {
      setError({
        message: err instanceof ApiClientError ? err.message : "Failed to create video.",
        hint: err instanceof ApiClientError ? err.recoveryHint : undefined,
      });
      setQuickCreating(false);
    }
  };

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
      {/* Instant One-Step AI Video Studio */}
      <header className="glass-surface p-6 sm:p-7 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="font-bricolage text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
              AI Video Studio
            </h1>
            <p className="text-sm text-muted-foreground mt-1 max-w-2xl">
              Enter your topic once—the AI automatically plans scenes, 3D speaking characters,
              continuity, voices, animation, and final MP4 rendering.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => void loadData()}
              className="inline-flex items-center gap-2 rounded-full border border-border bg-card/80 hover:border-[#fe6e58]/60 px-4 py-2 text-xs font-medium text-foreground transition"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
            <Link
              href="/projects/new"
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card/80 hover:border-[#fe6e58]/60 px-4 py-2 text-xs font-medium text-foreground transition"
            >
              <Plus className="h-3.5 w-3.5" />
              Advanced Setup
            </Link>
          </div>
        </div>

        <form onSubmit={(e) => void handleQuickCreate(e)} className="space-y-4">
          <div className="flex flex-col sm:flex-row gap-3">
            <input
              type="text"
              value={quickTopic}
              onChange={(e) => setQuickTopic(e.target.value)}
              placeholder="What video do you want to make? (e.g. 'Why the Moon is slowly drifting away' or '3D host explaining AI agents')"
              aria-label="Instant video topic"
              className="flex-1 rounded-2xl border border-border bg-card/75 px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-[#fe6e58] focus:outline-none backdrop-blur-xl"
            />
            <button
              type="submit"
              disabled={quickCreating}
              className="inline-flex items-center justify-center gap-2 rounded-2xl bg-[#fe6e58] hover:bg-[#f45b43] disabled:opacity-50 px-6 py-3 text-sm font-semibold text-white transition shadow-[0_10px_28px_-6px_rgba(254,110,88,0.65)] shrink-0"
            >
              <Play className="h-4 w-4" />
              {quickCreating ? "Launching Studio..." : "Auto-Create Video"}
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
            {VIDEO_FOCUS_OPTIONS.map((opt) => {
              const selected = quickFocus === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setQuickFocus(opt.id)}
                  className={`rounded-2xl border p-3 text-left transition ${
                    selected
                      ? "border-[#fe6e58] bg-[#fe6e58]/12 shadow-[0_6px_18px_-8px_rgba(254,110,88,0.45)]"
                      : "border-border bg-card/60 hover:border-[#fe6e58]/40"
                  }`}
                >
                  <div className="text-xs font-semibold text-foreground">{opt.label}</div>
                  <div className="text-[11px] text-muted-foreground mt-0.5 line-clamp-2">
                    {opt.tagline}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span className="text-muted-foreground font-medium">Language:</span>
            {LANGUAGES.map((lang) => (
              <button
                key={lang}
                type="button"
                onClick={() => setQuickLanguage(lang)}
                className={`rounded-full border px-3 py-1 transition ${
                  quickLanguage === lang
                    ? "border-[#fe6e58] bg-[#fe6e58]/14 text-foreground font-semibold"
                    : "border-border bg-card/60 text-muted-foreground hover:text-foreground"
                }`}
              >
                {lang}
              </button>
            ))}
            <span className="text-muted-foreground font-medium ml-2">Format:</span>
            {(["Shorts 9:16", "YouTube 16:9"] as OutputFormat[]).map((fmt) => (
              <button
                key={fmt}
                type="button"
                onClick={() => setQuickFormat(fmt)}
                className={`rounded-full border px-3 py-1 transition ${
                  quickFormat === fmt
                    ? "border-[#fe6e58] bg-[#fe6e58]/14 text-foreground font-semibold"
                    : "border-border bg-card/60 text-muted-foreground hover:text-foreground"
                }`}
              >
                {fmt}
              </button>
            ))}
          </div>
        </form>
      </header>

      {error ? (
        <div
          role="alert"
          className="glass-surface border-rose-500/45 bg-rose-500/10 p-4 flex items-start justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-rose-500 shrink-0 mt-0.5" />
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
          <div className="h-12 w-12 rounded-2xl bg-[#fe6e58]/14 border border-[#fe6e58]/30 flex items-center justify-center text-[#fe6e58] shrink-0">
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
            <div className="h-12 w-12 rounded-2xl bg-[#fe6e58]/14 border border-[#fe6e58]/30 flex items-center justify-center text-[#fe6e58] shrink-0">
              <DollarSign className="h-5 w-5" />
            </div>
          </div>
          <div className="space-y-1">
            <div className="h-1.5 w-full rounded-full bg-black/5 dark:bg-white/10 overflow-hidden">
              <div
                className="h-full rounded-full bg-[#fe6e58] transition-all"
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
              className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-[#fe6e58] hover:opacity-80"
            >
              Inspect providers &amp; tools <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="h-12 w-12 rounded-2xl bg-[#fe6e58]/14 border border-[#fe6e58]/30 flex items-center justify-center text-[#fe6e58] shrink-0">
            <Cpu className="h-5 w-5" />
          </div>
        </div>
      </section>

      {/* Live Auto Mode Background Worker Spotlight */}
      {activeWorkers.length > 0 ? (
        <section className="space-y-3">
          <h2 className="font-bricolage text-sm font-semibold uppercase tracking-wider text-[#fe6e58] flex items-center gap-2">
            <Activity className="h-4 w-4" />
            Live Auto Mode Worker
          </h2>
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
                  className="rounded-full border border-border bg-card/80 pl-8 pr-3.5 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-[#fe6e58]/50 backdrop-blur-xl"
                />
              </div>
              <div className="inline-flex rounded-full border border-border bg-card/75 p-0.5 backdrop-blur-xl text-xs">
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
                        ? "bg-[#fe6e58] text-white shadow-sm"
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
              <div key={n} className="h-48 glass-surface animate-pulse" />
            ))}
          </div>
        ) : projects.length === 0 ? (
          <div className="glass-surface border-dashed p-12 text-center">
            <div className="h-14 w-14 rounded-2xl bg-[#fe6e58]/14 border border-[#fe6e58]/30 flex items-center justify-center text-[#fe6e58] mx-auto">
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
              className="mt-5 inline-flex items-center gap-2 rounded-full bg-[#fe6e58] hover:bg-[#f45b43] px-5 py-2.5 text-sm font-semibold text-white transition shadow-[0_10px_28px_-6px_rgba(254,110,88,0.65)]"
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
                  className="glass-surface hover:border-[#fe6e58]/50 p-5 flex flex-col justify-between transition duration-200 hover:-translate-y-0.5"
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
                      <span className="rounded-full bg-muted/70 border border-border px-2.5 py-1">
                        {project.category}
                      </span>
                      <span className="rounded-full bg-muted/70 border border-border px-2.5 py-1">
                        {project.language}
                      </span>
                      <span className="rounded-full bg-muted/70 border border-border px-2.5 py-1">
                        {formatDuration(project.target_duration_seconds)}
                      </span>
                      <span className="rounded-full bg-muted/70 border border-border px-2.5 py-1">
                        {project.output_format}
                      </span>
                      {project.autonomous_mode ? (
                        <span className="rounded-full bg-[#fe6e58]/14 border border-[#fe6e58]/35 text-[#fe6e58] px-2.5 py-1 font-medium">
                          Auto Mode
                        </span>
                      ) : null}
                    </div>

                    {worker ? (
                      <div className="mt-3.5 glass-subtle px-3.5 py-2.5 text-[11px] space-y-1.5 border-[#fe6e58]/30">
                        <div className="flex items-center justify-between font-semibold text-foreground">
                          <span>
                            {worker.stage_label ||
                              worker.current_step.replaceAll("_", " ")}
                          </span>
                          <span className="text-[#fe6e58]">{worker.progress_pct ?? 0}%</span>
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#fe6e58] transition-all duration-300"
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

                  <div className="mt-5 pt-4 border-t border-border flex items-center justify-between gap-3 text-xs">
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
                        className="rounded-full border border-border hover:border-rose-500/50 hover:text-rose-500 p-2 text-muted-foreground transition disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                      <Link
                        href={`/projects/${project.id}`}
                        className="inline-flex items-center gap-1.5 rounded-full bg-card hover:bg-[#fe6e58] hover:text-white border border-border px-3.5 py-1.5 text-xs font-semibold text-foreground transition"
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
