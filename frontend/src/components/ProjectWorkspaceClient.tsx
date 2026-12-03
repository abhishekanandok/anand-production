"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  DollarSign,
  Folder,
  Pencil,
  Save,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  ApiClientError,
  formatDuration,
  formatUsd,
  resolveBackendUrl,
  studioApi,
} from "@/lib/api";
import { AudioDialoguePanel } from "@/components/AudioDialoguePanel";
import { CharactersPanel } from "@/components/CharactersPanel";
import { MemesPanel } from "@/components/MemesPanel";
import { MetadataPanel } from "@/components/MetadataPanel";
import { PipelineStatusBar } from "@/components/PipelineStatusBar";
import { RenderPanel } from "@/components/RenderPanel";
import { ResearchPanel } from "@/components/ResearchPanel";
import { ScriptPanel } from "@/components/ScriptPanel";
import { ShortsPanel } from "@/components/ShortsPanel";
import { StoryboardPanel } from "@/components/StoryboardPanel";
import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";
import type { AutopilotStatusResponse, ProjectDetail } from "@/types/studio";

const WORKSPACE_TABS = [
  { id: "overview", label: "Overview", phase: "Phase 1" },
  { id: "research", label: "Research", phase: "Phase 2" },
  { id: "script", label: "Script", phase: "Phase 2" },
  { id: "characters", label: "Characters", phase: "Phase 3" },
  { id: "storyboard", label: "Storyboard", phase: "Phase 4" },
  { id: "assets", label: "Visual Assets", phase: "Phase 5" },
  { id: "memes", label: "Memes", phase: "Phase 7" },
  { id: "audio", label: "Audio", phase: "Phase 3" },
  { id: "timeline", label: "Timeline", phase: "Phase 4" },
  { id: "render", label: "Render", phase: "Phase 8" },
  { id: "shorts", label: "Shorts", phase: "Phase 9" },
  { id: "metadata", label: "Metadata", phase: "Phase 10" },
] as const;

type TabId = (typeof WORKSPACE_TABS)[number]["id"];

export function ProjectWorkspaceClient({ projectId }: { projectId: string }) {
  const router = useRouter();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editing, setEditing] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editVisualStyle, setEditVisualStyle] = useState("");
  const [saving, setSaving] = useState(false);
  const [autopilot, setAutopilot] = useState<AutopilotStatusResponse | null>(null);
  const [autopilotStarting, setAutopilotStarting] = useState(false);
  const autoTriggeredRef = useRef(false);

  useEffect(() => {
    let active = true;
    const autoParam =
      typeof window !== "undefined" &&
      new URLSearchParams(window.location.search).get("autopilot") === "1";

    Promise.all([
      studioApi.getProject(projectId),
      studioApi.getProjectAutopilotStatus(projectId).catch(() => null),
    ])
      .then(([data, apStatus]) => {
        if (!active) return;
        setProject(data);
        setEditTitle(data.title);
        setEditVisualStyle(data.visual_style);
        if (apStatus) setAutopilot(apStatus);
        setError(null);
        if (
          (autoParam ||
            (data.autonomous_mode &&
              data.status === "draft" &&
              data.current_stage === "research")) &&
          !autoTriggeredRef.current &&
          (!apStatus || apStatus.status === "idle")
        ) {
          autoTriggeredRef.current = true;
          studioApi
            .startProjectAutopilot(projectId, { youtube_trend_strategy: true })
            .then((started) => {
              if (active) setAutopilot(started);
            })
            .catch(() => {});
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof ApiClientError ? err.message : "Failed to load project.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  useEffect(() => {
    if (autopilot?.status !== "running") return;
    const timer = setInterval(() => {
      studioApi
        .getProjectAutopilotStatus(projectId)
        .then((next) => {
          setAutopilot(next);
          if (next.status !== "running") {
            studioApi.getProject(projectId).then(setProject).catch(() => {});
          }
        })
        .catch(() => {});
    }, 2000);
    return () => clearInterval(timer);
  }, [autopilot?.status, projectId]);

  const handleRunAutopilot = async () => {
    if (!project) return;
    setAutopilotStarting(true);
    setError(null);
    try {
      const res = await studioApi.startProjectAutopilot(project.id, {
        youtube_trend_strategy: true,
      });
      setAutopilot(res);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to start Autopilot."
      );
    } finally {
      setAutopilotStarting(false);
    }
  };

  const handleSaveEdit = async () => {
    if (!project) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await studioApi.updateProject(project.id, {
        title: editTitle.trim(),
        visual_style: editVisualStyle.trim(),
      });
      setProject(updated);
      setEditing(false);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to save changes.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!project) return;
    if (!window.confirm(`Delete "${project.title}" permanently?`)) return;
    try {
      await studioApi.deleteProject(project.id);
      router.push("/");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to delete project.");
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-64 rounded bg-slate-800 animate-pulse" />
        <div className="h-64 rounded-2xl bg-[#0d121d] border border-slate-800 animate-pulse" />
      </div>
    );
  }

  if (error && !project) {
    return (
      <div className="rounded-2xl border border-rose-500/40 bg-rose-950/30 p-6 space-y-3">
        <div className="flex items-center gap-2 text-rose-200 font-medium">
          <AlertTriangle className="h-5 w-5 text-rose-400" />
          {error}
        </div>
        <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-indigo-400">
          <ArrowLeft className="h-4 w-4" />
          Return to Dashboard
        </Link>
      </div>
    );
  }

  if (!project) return null;

  const activeTabInfo = WORKSPACE_TABS.find((t) => t.id === activeTab)!;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
        <div>
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Projects
          </Link>
          <div className="flex flex-wrap items-center gap-2 mt-2">
            <h1 className="text-2xl font-bold text-white">{project.title}</h1>
            <span className="rounded-full border border-indigo-500/40 bg-indigo-500/10 px-2.5 py-0.5 text-[11px] font-medium capitalize text-indigo-300">
              {(project.production_mode || "documentary").replaceAll("_", " ")}
            </span>
          </div>
          <p className="text-sm text-slate-400 mt-0.5">Topic: {project.topic}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={autopilotStarting || autopilot?.status === "running"}
            onClick={() => void handleRunAutopilot()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3.5 py-1.5 text-xs font-medium text-white transition"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {autopilot?.status === "running"
              ? `Autopilot: ${autopilot.current_step.replaceAll("_", " ")}...`
              : "Auto-Produce Trending Video"}
          </button>
          <button
            type="button"
            onClick={() => setEditing((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition"
          >
            <Pencil className="h-3.5 w-3.5" />
            {editing ? "Cancel Edit" : "Edit Details"}
          </button>
          <button
            type="button"
            onClick={() => void handleDelete()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-950/30 hover:bg-rose-900/40 px-3 py-1.5 text-xs font-medium text-rose-200 transition"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete
          </button>
        </div>
      </div>

      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      {autopilot && autopilot.status !== "idle" ? (
        <div className="rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-4 space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-white flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-indigo-400" />
              YouTube-Trending Autonomous Pipeline ({autopilot.status}) · Step:{" "}
              {autopilot.current_step.replaceAll("_", " ")}
            </div>
            {autopilot.export_url ? (
              <a
                href={resolveBackendUrl(autopilot.export_url)}
                className="rounded-md bg-emerald-600 hover:bg-emerald-500 px-3 py-1 font-medium text-white"
              >
                Download Final MP4
              </a>
            ) : null}
          </div>
          {autopilot.trend_plan ? (
            <div className="text-slate-300">
              Trend Hook: {autopilot.trend_plan.viral_hook_angle} · Visual Mix:{" "}
              {autopilot.trend_plan.visual_direction}
            </div>
          ) : null}
          {autopilot.completed_steps.length > 0 ? (
            <div className="text-[11px] text-slate-400">
              Completed: {autopilot.completed_steps.join(" → ")}
            </div>
          ) : null}
          {autopilot.error_message ? (
            <div className="text-rose-300 font-medium">{autopilot.error_message}</div>
          ) : null}
        </div>
      ) : null}

      <PipelineStatusBar key={`${project.id}-${activeTab}`} projectId={project.id} />

      {/* Workspace Stage Tabs */}
      <div className="border-b border-slate-800 flex gap-1 overflow-x-auto pb-px">
        {WORKSPACE_TABS.map((tab) => {
          const isCurrent = tab.id === activeTab;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`shrink-0 px-3.5 py-2.5 text-xs font-medium border-b-2 transition ${
                isCurrent
                  ? "border-indigo-500 text-white"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeTab === "research" ? (
        <ResearchPanel
          projectId={project.id}
          onResearchApproved={() => {
            void studioApi.getProject(project.id).then(setProject).catch(() => {});
          }}
        />
      ) : activeTab === "script" ? (
        <ScriptPanel
          projectId={project.id}
          language={project.language}
          onScriptApproved={() => {
            void studioApi.getProject(project.id).then(setProject).catch(() => {});
          }}
        />
      ) : activeTab === "characters" ? (
        <CharactersPanel projectId={project.id} language={project.language} />
      ) : activeTab === "storyboard" ? (
        <StoryboardPanel
          projectId={project.id}
          mode="storyboard"
          onStoryboardApproved={() => {
            void studioApi.getProject(project.id).then(setProject).catch(() => {});
          }}
        />
      ) : activeTab === "timeline" ? (
        <StoryboardPanel projectId={project.id} mode="timeline" />
      ) : activeTab === "assets" ? (
        <VisualAssetsPanel projectId={project.id} />
      ) : activeTab === "memes" ? (
        <MemesPanel
          projectId={project.id}
          memeEnabled={project.meme_usage_enabled}
          onToggleMemeEnabled={(enabled) => {
            void studioApi
              .updateProject(project.id, { meme_usage_enabled: enabled })
              .then(setProject)
              .catch(() => {});
          }}
        />
      ) : activeTab === "audio" ? (
        <AudioDialoguePanel projectId={project.id} />
      ) : activeTab === "render" ? (
        <RenderPanel projectId={project.id} />
      ) : activeTab === "shorts" ? (
        <ShortsPanel projectId={project.id} />
      ) : activeTab === "metadata" ? (
        <MetadataPanel
          projectId={project.id}
          onApproved={() => {
            void studioApi.getProject(project.id).then(setProject).catch(() => {});
          }}
        />
      ) : activeTab === "overview" ? (
        <div className="space-y-6">
          {editing ? (
            <div className="rounded-xl border border-indigo-500/40 bg-[#0d121d] p-5 space-y-4">
              <h2 className="text-sm font-semibold text-white">Edit Project Details</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Title</label>
                  <input
                    type="text"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-sm text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs text-slate-400 mb-1">Visual Style</label>
                  <input
                    type="text"
                    value={editVisualStyle}
                    onChange={(e) => setEditVisualStyle(e.target.value)}
                    className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-sm text-white"
                  />
                </div>
              </div>
              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => void handleSaveEdit()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-medium text-white"
                >
                  <Save className="h-3.5 w-3.5" />
                  {saving ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </div>
          ) : null}

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-1">
              <div className="text-xs text-slate-400 flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-indigo-400" />
                Current Stage &amp; Status
              </div>
              <div className="text-lg font-semibold text-white capitalize">
                {project.current_stage} · {project.status.replaceAll("_", " ")}
              </div>
              <div className="text-xs text-slate-400">
                Tasks: {project.completed_tasks} completed / {project.pending_tasks} pending
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-1">
              <div className="text-xs text-slate-400 flex items-center gap-1.5">
                <DollarSign className="h-4 w-4 text-emerald-400" />
                Project Cost
              </div>
              <div className="text-lg font-semibold text-white">
                {formatUsd(project.actual_cost_usd)}
              </div>
              <div className="text-xs text-slate-400">
                Estimated: {formatUsd(project.estimated_cost_usd)}
              </div>
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-1">
              <div className="text-xs text-slate-400 flex items-center gap-1.5">
                <Folder className="h-4 w-4 text-cyan-400" />
                Local Media Workspace
              </div>
              <div className="text-xs font-mono text-slate-200 break-all mt-1">
                {project.storage_dir}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-6">
            <h2 className="text-sm font-semibold text-white mb-4">
              Production Configuration
            </h2>
            <dl className="grid grid-cols-2 sm:grid-cols-4 gap-y-4 gap-x-6 text-sm">
              <div>
                <dt className="text-xs text-slate-400">Category</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">{project.category}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Language</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">{project.language}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Target Duration</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">
                  {formatDuration(project.target_duration_seconds)}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Output Format</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">{project.output_format}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Content Style</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">{project.content_style}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Narration</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">
                  {project.narration_preference}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Humor Level</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">{project.humor_level}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-400">Meme Engine</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">
                  {project.meme_usage_enabled ? "Enabled" : "Disabled"}
                </dd>
              </div>
              <div className="col-span-2 sm:col-span-4">
                <dt className="text-xs text-slate-400">Visual Style</dt>
                <dd className="mt-0.5 text-slate-100 font-medium">{project.visual_style}</dd>
              </div>
            </dl>
          </div>
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/70 p-10 text-center space-y-2">
          <Clock className="h-8 w-8 text-indigo-400 mx-auto" />
          <h2 className="text-base font-semibold text-white">
            {activeTabInfo.label} Workspace ({activeTabInfo.phase})
          </h2>
          <p className="text-sm text-slate-400 max-w-lg mx-auto">
            This stage is scheduled for {activeTabInfo.phase}. Your project configuration and
            Cloud MongoDB workspace are ready for the next implementation phase.
          </p>
        </div>
      )}
    </div>
  );
}
