"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Plus,
  Save,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { ApiClientError, formatUsd, studioApi } from "@/lib/api";
import type { ResearchDocument, SourceItem, VerificationStatus } from "@/types/studio";

function verificationBadge(status: VerificationStatus): {
  label: string;
  classes: string;
} {
  switch (status) {
    case "verified":
      return {
        label: "Verified",
        classes: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
      };
    case "reasonable_interpretation":
      return {
        label: "Interpretation",
        classes: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
      };
    case "speculation":
      return {
        label: "Speculation",
        classes: "bg-amber-500/15 text-amber-300 border-amber-500/30",
      };
    default:
      return {
        label: "Fictional",
        classes: "bg-purple-500/15 text-purple-300 border-purple-500/30",
      };
  }
}

export function ResearchPanel({
  projectId,
  onResearchApproved,
}: {
  projectId: string;
  onResearchApproved?: () => void;
}) {
  const [research, setResearch] = useState<ResearchDocument | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [focusInstructions, setFocusInstructions] = useState("");
  const [overviewDraft, setOverviewDraft] = useState("");
  const [sourcesDraft, setSourcesDraft] = useState<SourceItem[]>([]);
  const [newSourceTitle, setNewSourceTitle] = useState("");
  const [newSourceUrl, setNewSourceUrl] = useState("");
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(
    null
  );
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .getResearch(projectId)
      .then((doc) => {
        if (!active) return;
        setResearch(doc);
        setOverviewDraft(doc.overview);
        setSourcesDraft(doc.sources);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiClientError && err.statusCode === 404) {
          setResearch(null);
        } else {
          setError({
            message: err instanceof Error ? err.message : "Failed to load research.",
          });
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  const handleGenerate = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const doc = await studioApi.generateResearch(projectId, {
        focus_instructions: focusInstructions.trim() || undefined,
      });
      setResearch(doc);
      setOverviewDraft(doc.overview);
      setSourcesDraft(doc.sources);
      setNotice("Research generated. Review facts and sources before approving.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      } else {
        setError({ message: "Failed to generate research." });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleSaveEdits = async () => {
    if (!research) return;
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await studioApi.updateResearch(projectId, {
        overview: overviewDraft,
        sources: sourcesDraft.map((s) => ({
          title: s.title,
          url: s.url,
          publisher: s.publisher || "",
          snippet: s.snippet || "",
        })),
      });
      setResearch(updated);
      setOverviewDraft(updated.overview);
      setSourcesDraft(updated.sources);
      setNotice("Research edits saved.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      } else {
        setError({ message: "Failed to save research edits." });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleApprove = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const approved = await studioApi.approveResearch(projectId);
      setResearch(approved);
      setNotice("Research approved! You can now generate the Script.");
      onResearchApproved?.();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleAddSource = () => {
    if (!newSourceTitle.trim() || !newSourceUrl.trim()) return;
    setSourcesDraft((prev) => [
      ...prev,
      {
        title: newSourceTitle.trim(),
        url: newSourceUrl.trim(),
        publisher: "User Added",
        snippet: "",
      },
    ]);
    setNewSourceTitle("");
    setNewSourceUrl("");
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {/* Control Bar */}
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Search className="h-4 w-4 text-indigo-400" />
              Grounded Topic Research
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Collect verified facts, timelines, controversies, and source URLs. Review and
              approve before generating a script.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={working}
              onClick={() => void handleGenerate()}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white transition"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {working
                ? "Running Research..."
                : research
                  ? "Regenerate Research"
                  : "Generate Research"}
            </button>
            {research && research.status !== "approved" ? (
              <button
                type="button"
                disabled={working}
                onClick={() => void handleApprove()}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white transition"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Approve Research
              </button>
            ) : null}
          </div>
        </div>

        <input
          type="text"
          value={focusInstructions}
          onChange={(e) => setFocusInstructions(e.target.value)}
          placeholder="Optional focus angle (e.g., focus on James Webb discoveries and Indian astrophysicists)"
          className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3.5 py-2 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
        />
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

      {!research ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
          No research generated yet. Click <strong>Generate Research</strong> above to start.
        </div>
      ) : (
        <div className="space-y-6">
          {/* Provider & Status Banner */}
          <div className="rounded-xl border border-slate-800 bg-[#0d121d] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-3 text-slate-300">
              <span>
                Status:{" "}
                <strong
                  className={
                    research.status === "approved" ? "text-emerald-300" : "text-amber-300"
                  }
                >
                  {research.status.toUpperCase()}
                </strong>
              </span>
              <span>
                Provider:{" "}
                <strong className="text-white">
                  {research.provider} / {research.model}
                </strong>
              </span>
              <span>
                Est. Cost:{" "}
                <strong className="text-white">
                  {formatUsd(research.estimated_cost_usd)}
                </strong>
              </span>
            </div>
            {research.fallback_used ? (
              <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-amber-300">
                Fallback used (from {research.original_provider}/{research.original_model})
              </span>
            ) : null}
          </div>

          {research.rejected_source_urls.length > 0 ? (
            <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-3 text-xs text-amber-200">
              Filtered {research.rejected_source_urls.length} invalid or placeholder URL(s)
              returned by AI: {research.rejected_source_urls.join(", ")}
            </div>
          ) : null}

          {/* Editable Overview */}
          <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Overview</h3>
              <button
                type="button"
                disabled={working}
                onClick={() => void handleSaveEdits()}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-1.5 text-xs text-slate-200"
              >
                <Save className="h-3.5 w-3.5" />
                Save Research Edits
              </button>
            </div>
            <textarea
              rows={4}
              value={overviewDraft}
              onChange={(e) => setOverviewDraft(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] p-3 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          {/* Facts with Verification Classification */}
          <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white">
              Claims &amp; Fact Classification ({research.important_facts.length})
            </h3>
            <div className="space-y-2.5">
              {research.important_facts.map((fact, idx) => {
                const badge = verificationBadge(fact.verification_status);
                return (
                  <div
                    key={idx}
                    className="rounded-lg border border-slate-800 bg-[#07090f]/70 p-3 flex items-start justify-between gap-3"
                  >
                    <p className="text-sm text-slate-200">{fact.claim}</p>
                    <span
                      className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${badge.classes}`}
                    >
                      {badge.label}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Timeline & People */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3">
              <h3 className="text-sm font-semibold text-white">Timeline</h3>
              {research.timeline.length === 0 ? (
                <p className="text-xs text-slate-500">No timeline entries.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {research.timeline.map((item, i) => (
                    <li key={i} className="border-l-2 border-indigo-500/60 pl-3 py-0.5">
                      <span className="font-semibold text-indigo-300">
                        {item.date_or_period}:
                      </span>{" "}
                      <span className="text-slate-200">{item.event}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3">
              <h3 className="text-sm font-semibold text-white">
                Key People &amp; Organizations
              </h3>
              {research.key_people_and_orgs.length === 0 ? (
                <p className="text-xs text-slate-500">No entities listed.</p>
              ) : (
                <ul className="space-y-2 text-xs">
                  {research.key_people_and_orgs.map((ent, i) => (
                    <li key={i} className="rounded-lg bg-[#07090f]/70 p-2.5">
                      <div className="font-semibold text-white">
                        {ent.name}{" "}
                        {ent.role ? (
                          <span className="text-slate-400 font-normal">({ent.role})</span>
                        ) : null}
                      </div>
                      {ent.significance ? (
                        <div className="text-slate-300 mt-0.5">{ent.significance}</div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {/* Discoveries, Controversies, Caveats */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-2">
              <h4 className="font-semibold text-white">Interesting Discoveries</h4>
              <ul className="list-disc pl-4 space-y-1 text-slate-300">
                {research.interesting_discoveries.map((d, i) => (
                  <li key={i}>{d}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-2">
              <h4 className="font-semibold text-white">Potential Controversies</h4>
              <ul className="list-disc pl-4 space-y-1 text-slate-300">
                {research.potential_controversies.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-2">
              <h4 className="font-semibold text-white">Important Caveats</h4>
              <ul className="list-disc pl-4 space-y-1 text-slate-300">
                {research.important_caveats.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          </div>

          {/* Sources Manager */}
          <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
            <h3 className="text-sm font-semibold text-white">
              Verified Sources ({sourcesDraft.length})
            </h3>
            <div className="space-y-2">
              {sourcesDraft.map((src, i) => (
                <div
                  key={i}
                  className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#07090f]/70 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-medium text-white truncate">{src.title}</div>
                    <a
                      href={src.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-cyan-400 hover:underline inline-flex items-center gap-1 truncate max-w-full"
                    >
                      {src.url} <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  </div>
                  <button
                    type="button"
                    aria-label={`Remove source ${src.title}`}
                    onClick={() =>
                      setSourcesDraft((prev) => prev.filter((_, idx) => idx !== i))
                    }
                    className="text-slate-400 hover:text-rose-300 p-1"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-5 gap-2 pt-2 border-t border-slate-800">
              <input
                type="text"
                placeholder="Source title"
                value={newSourceTitle}
                onChange={(e) => setNewSourceTitle(e.target.value)}
                className="sm:col-span-2 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-xs text-white"
              />
              <input
                type="url"
                placeholder="https://..."
                value={newSourceUrl}
                onChange={(e) => setNewSourceUrl(e.target.value)}
                className="sm:col-span-2 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-xs text-white"
              />
              <button
                type="button"
                onClick={handleAddSource}
                className="inline-flex items-center justify-center gap-1 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs font-medium text-white"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Source
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
