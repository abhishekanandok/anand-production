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
  Trash2,
  Video,
} from "lucide-react";
import { ApiClientError, formatDuration, formatUsd, studioApi } from "@/lib/api";
import type {
  GlobalCostSummary,
  ProjectSummary,
  ProvidersStatusResponse,
} from "@/types/studio";

function statusPillClass(status: string): string {
  switch (status) {
    case "completed":
      return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    case "running":
      return "bg-cyan-500/15 text-cyan-300 border-cyan-500/30";
    case "failed":
      return "bg-rose-500/15 text-rose-300 border-rose-500/30";
    case "waiting_for_approval":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    default:
      return "bg-slate-700/40 text-slate-300 border-slate-600/50";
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

  const fetchAll = useCallback(async () => {
    const [projRes, costRes, provRes] = await Promise.all([
      studioApi.listProjects(),
      studioApi.getCostSummary(),
      studioApi.getProvidersStatus(),
    ]);
    return { projRes, costRes, provRes };
  }, []);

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

  return (
    <div className="space-y-8">
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            Production Studio
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Manage your YouTube documentaries, animated stories, and short-form reels.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => void loadData()}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3.5 py-2 text-sm text-slate-200 transition"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <Link
            href="/projects/new"
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-medium text-white transition"
          >
            <Plus className="h-4 w-4" />
            Create Project
          </Link>
        </div>
      </header>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 flex items-start justify-between gap-4"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <div className="text-sm font-medium text-rose-200">{error.message}</div>
              {error.hint ? (
                <div className="text-xs text-rose-300/80 mt-1">{error.hint}</div>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            onClick={() => void loadData()}
            className="rounded-lg bg-rose-500/20 hover:bg-rose-500/30 px-3 py-1.5 text-xs font-medium text-rose-200 transition"
          >
            Retry
          </button>
        </div>
      ) : null}

      {/* Summary Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs uppercase tracking-wider">
            <span>Projects</span>
            <Video className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-white">{projects.length}</div>
          <div className="mt-1 text-xs text-slate-400">Stored in Cloud MongoDB</div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs uppercase tracking-wider">
            <span>Monthly Spend</span>
            <DollarSign className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-white">
            {costs ? formatUsd(costs.current_month_actual_usd) : "$0.00"}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Budget: {costs ? formatUsd(costs.monthly_budget_usd) : "$50.00"} / mo
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs uppercase tracking-wider">
            <span>AI Task Routing</span>
            <Cpu className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-white">
            {configuredTasks} / {totalTasks} Ready
          </div>
          <Link
            href="/settings"
            className="mt-1 inline-flex items-center gap-1 text-xs text-cyan-400 hover:text-cyan-300"
          >
            Inspect providers &amp; tools <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </section>

      {/* Projects Grid */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-white">Your Projects</h2>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[1, 2].map((n) => (
              <div
                key={n}
                className="h-44 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse"
              />
            ))}
          </div>
        ) : projects.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-12 text-center">
            <Video className="h-10 w-10 text-slate-500 mx-auto" />
            <h3 className="mt-4 text-base font-medium text-white">No projects yet</h3>
            <p className="mt-1 text-sm text-slate-400 max-w-md mx-auto">
              Start your first AI video project by choosing a topic, language (Hinglish,
              Hindi, or English), style, and target duration.
            </p>
            <Link
              href="/projects/new"
              className="mt-5 inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-medium text-white transition"
            >
              <Plus className="h-4 w-4" />
              Create First Project
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {projects.map((project) => (
              <article
                key={project.id}
                className="rounded-xl border border-slate-800 hover:border-slate-700 bg-[#0d121d] p-5 flex flex-col justify-between transition"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-base font-semibold text-white line-clamp-1">
                        {project.title}
                      </h3>
                      <p className="text-xs text-slate-400 mt-0.5 line-clamp-1">
                        Topic: {project.topic}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${statusPillClass(
                        project.status
                      )}`}
                    >
                      {project.status.replaceAll("_", " ")}
                    </span>
                  </div>

                  <div className="mt-4 flex flex-wrap gap-2 text-xs text-slate-300">
                    <span className="rounded-md bg-slate-800/80 px-2 py-1">
                      {project.category}
                    </span>
                    <span className="rounded-md bg-slate-800/80 px-2 py-1">
                      {project.language}
                    </span>
                    <span className="rounded-md bg-slate-800/80 px-2 py-1">
                      {formatDuration(project.target_duration_seconds)}
                    </span>
                    <span className="rounded-md bg-slate-800/80 px-2 py-1">
                      {project.output_format}
                    </span>
                  </div>
                </div>

                <div className="mt-5 pt-4 border-t border-slate-800/80 flex items-center justify-between gap-3 text-xs">
                  <div className="text-slate-400 space-x-3">
                    <span>
                      Stage:{" "}
                      <strong className="text-slate-200 capitalize">
                        {project.current_stage}
                      </strong>
                    </span>
                    <span>
                      Tasks:{" "}
                      <strong className="text-slate-200">
                        {project.completed_tasks}/{project.completed_tasks + project.pending_tasks}
                      </strong>
                    </span>
                    <span>
                      Est:{" "}
                      <strong className="text-slate-200">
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
                      className="rounded-lg border border-slate-700/80 hover:border-rose-500/50 hover:text-rose-300 p-1.5 text-slate-400 transition disabled:opacity-50"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                    <Link
                      href={`/projects/${project.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs font-medium text-white transition"
                    >
                      <FolderOpen className="h-3.5 w-3.5" />
                      Open
                    </Link>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
