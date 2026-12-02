"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  History,
  RotateCcw,
  Save,
  Sparkles,
  Wand2,
} from "lucide-react";
import { ApiClientError, formatDuration, formatUsd, studioApi } from "@/lib/api";
import type {
  HinglishScriptStyle,
  ScriptDocument,
  ScriptSection,
  ScriptVersion,
  SectionTransformAction,
} from "@/types/studio";

const SECTION_ACTIONS: { action: SectionTransformAction; label: string }[] = [
  { action: "regenerate", label: "Regenerate" },
  { action: "expand", label: "Expand" },
  { action: "shorten", label: "Shorten" },
  { action: "improve_hook", label: "Improve Hook" },
  { action: "improve_storytelling", label: "Improve Storytelling" },
  { action: "change_tone", label: "Change Tone" },
];

export function ScriptPanel({
  projectId,
  language,
  onScriptApproved,
}: {
  projectId: string;
  language: string;
  onScriptApproved?: () => void;
}) {
  const [script, setScript] = useState<ScriptDocument | null>(null);
  const [versions, setVersions] = useState<ScriptVersion[]>([]);
  const [showVersions, setShowVersions] = useState(false);

  const [hinglishStyle, setHinglishStyle] = useState<HinglishScriptStyle>("roman");
  const [extraNotes, setExtraNotes] = useState("");
  const [toneInput, setToneInput] = useState("dramatic documentary");

  const [titleDraft, setTitleDraft] = useState("");
  const [hookDraft, setHookDraft] = useState("");
  const [sectionsDraft, setSectionsDraft] = useState<ScriptSection[]>([]);

  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [busySection, setBusySection] = useState<string | null>(null);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(
    null
  );
  const [notice, setNotice] = useState<string | null>(null);

  const syncFromScript = (doc: ScriptDocument) => {
    setScript(doc);
    setTitleDraft(doc.title);
    setHookDraft(doc.hook);
    setSectionsDraft(doc.sections);
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      studioApi.getScript(projectId).catch((err) => {
        if (err instanceof ApiClientError && err.statusCode === 404) return null;
        throw err;
      }),
      studioApi.listScriptVersions(projectId).catch(() => ({ items: [], total: 0 })),
    ])
      .then(([doc, vers]) => {
        if (!active) return;
        if (doc) syncFromScript(doc);
        setVersions(vers.items);
      })
      .catch((err) => {
        if (!active) return;
        setError({
          message: err instanceof Error ? err.message : "Failed to load script.",
        });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  const refreshVersions = async () => {
    try {
      const res = await studioApi.listScriptVersions(projectId);
      setVersions(res.items);
    } catch {
      // ignore non-fatal history refresh failure
    }
  };

  const handleGenerate = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const doc = await studioApi.generateScript(projectId, {
        hinglish_script_style: hinglishStyle,
        additional_instructions: extraNotes.trim() || undefined,
      });
      syncFromScript(doc);
      await refreshVersions();
      setNotice("Script generated! Edit sections below or transform individual parts.");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      } else {
        setError({ message: "Failed to generate script." });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleSave = async () => {
    if (!script) return;
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await studioApi.updateScript(projectId, {
        title: titleDraft,
        hook: hookDraft,
        sections: sectionsDraft,
        change_summary: "Manual script editor save",
      });
      syncFromScript(updated);
      await refreshVersions();
      setNotice(`Saved as version v${updated.current_version}.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      } else {
        setError({ message: "Failed to save script." });
      }
    } finally {
      setWorking(false);
    }
  };

  const handleTransformSection = async (
    sectionId: string,
    action: SectionTransformAction
  ) => {
    setBusySection(sectionId);
    setError(null);
    setNotice(null);
    try {
      const updated = await studioApi.transformScriptSection(projectId, sectionId, {
        action,
        tone: action === "change_tone" ? toneInput : undefined,
      });
      syncFromScript(updated);
      await refreshVersions();
      setNotice(
        `Updated section '${sectionId}' (${action.replaceAll("_", " ")}) — v${updated.current_version}.`
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setBusySection(null);
    }
  };

  const handleRestoreVersion = async (versionNumber: number) => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const restored = await studioApi.restoreScriptVersion(projectId, versionNumber);
      syncFromScript(restored);
      await refreshVersions();
      setNotice(`Restored version v${versionNumber} as v${restored.current_version}.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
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
      const approved = await studioApi.approveScript(projectId);
      syncFromScript(approved);
      await refreshVersions();
      setNotice("Script approved! Project is ready for Phase 3 (Characters & Voices).");
      onScriptApproved?.();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.recoveryHint });
      }
    } finally {
      setWorking(false);
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {/* Script Controls */}
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <FileText className="h-4 w-4 text-indigo-400" />
              Script Generation &amp; Section Editor
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Requires approved Research. Edit sections independently without overwriting
              unrelated parts.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {script ? (
              <button
                type="button"
                onClick={() => setShowVersions((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-2 text-xs text-slate-200"
              >
                <History className="h-3.5 w-3.5" />
                Versions ({versions.length})
              </button>
            ) : null}
            <button
              type="button"
              disabled={working}
              onClick={() => void handleGenerate()}
              className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white transition"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {working ? "Generating..." : script ? "Regenerate Script" : "Generate Script"}
            </button>
            {script && script.status !== "approved" ? (
              <button
                type="button"
                disabled={working}
                onClick={() => void handleApprove()}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 px-4 py-2 text-xs font-medium text-white transition"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Approve Script
              </button>
            ) : null}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {language === "Hinglish" ? (
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">
                Hinglish Script Preference
              </label>
              <select
                aria-label="Hinglish script style"
                value={hinglishStyle}
                onChange={(e) => setHinglishStyle(e.target.value as HinglishScriptStyle)}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
              >
                <option value="roman">Roman (e.g., Imagine karo...)</option>
                <option value="devanagari">Devanagari (देवनागरी + English)</option>
              </select>
            </div>
          ) : null}
          <div className={language === "Hinglish" ? "sm:col-span-2" : "sm:col-span-3"}>
            <label className="block text-[11px] text-slate-400 mb-1">
              Optional Script Instructions
            </label>
            <input
              type="text"
              value={extraNotes}
              onChange={(e) => setExtraNotes(e.target.value)}
              placeholder="e.g., Add a curiosity cliffhanger before explaining Hawking radiation"
              className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white placeholder:text-slate-500"
            />
          </div>
        </div>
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

      {showVersions && versions.length > 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Version History
          </h3>
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {versions.map((ver) => (
              <div
                key={ver.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#07090f]/70 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-semibold text-white">v{ver.version_number}</span>{" "}
                  <span className="text-slate-300">— {ver.change_summary}</span>
                  <div className="text-[11px] text-slate-500">
                    {ver.word_count} words · ~{formatDuration(ver.estimated_duration_seconds)}
                  </div>
                </div>
                <button
                  type="button"
                  disabled={working}
                  onClick={() => void handleRestoreVersion(ver.version_number)}
                  className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                >
                  <RotateCcw className="h-3 w-3" />
                  Restore
                </button>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      {!script ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
          No script generated yet. Approve your Research first, then click{" "}
          <strong>Generate Script</strong>.
        </div>
      ) : (
        <div className="space-y-5">
          {/* Script Metrics Banner */}
          <div className="rounded-xl border border-slate-800 bg-[#0d121d] px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-4 text-slate-300">
              <span>
                Version: <strong className="text-white">v{script.current_version}</strong>
              </span>
              <span>
                Words: <strong className="text-white">{script.word_count}</strong>
              </span>
              <span>
                Pacing:{" "}
                <strong className="text-cyan-300">{script.duration_fit_note}</strong>
              </span>
              <span>
                Provider:{" "}
                <strong className="text-white">
                  {script.provider} / {script.model}
                </strong>
              </span>
              <span>
                Cost:{" "}
                <strong className="text-white">
                  {formatUsd(script.estimated_cost_usd)}
                </strong>
              </span>
            </div>
            <button
              type="button"
              disabled={working}
              onClick={() => void handleSave()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs font-medium text-white"
            >
              <Save className="h-3.5 w-3.5" />
              Save Script Edits
            </button>
          </div>

          {script.fallback_used ? (
            <div className="rounded-xl border border-amber-500/40 bg-amber-950/20 px-4 py-2.5 text-xs text-amber-200">
              Fallback provider was used ({script.original_provider}/{script.original_model}{" "}
              → {script.provider}/{script.model}). Original error: {script.original_error}
            </div>
          ) : null}

          {/* Title & Hook */}
          <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4">
            <div>
              <label className="block text-xs text-slate-400 mb-1">Script Title</label>
              <input
                type="text"
                value={titleDraft}
                onChange={(e) => setTitleDraft(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-sm font-medium text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Opening Hook</label>
              <textarea
                rows={2}
                value={hookDraft}
                onChange={(e) => setHookDraft(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-sm text-slate-100"
              />
            </div>
          </div>

          {script.video_premise ||
          (script.story_outline && script.story_outline.length > 0) ||
          (script.music_cues && script.music_cues.length > 0) ? (
            <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-2 text-xs">
              {script.video_premise ? (
                <div>
                  <span className="font-semibold text-indigo-300">Premise: </span>
                  <span className="text-slate-200">{script.video_premise}</span>
                </div>
              ) : null}
              {script.story_outline && script.story_outline.length > 0 ? (
                <div>
                  <span className="font-semibold text-cyan-300">Story Outline: </span>
                  <span className="text-slate-300">{script.story_outline.join(" -> ")}</span>
                </div>
              ) : null}
              {(script.music_cues && script.music_cues.length > 0) ||
              (script.sfx_cues && script.sfx_cues.length > 0) ? (
                <div className="text-slate-400">
                  Music: {(script.music_cues ?? []).join(", ") || "Ambient"} • SFX:{" "}
                  {(script.sfx_cues ?? []).join(", ") || "Subtle transitions"}
                </div>
              ) : null}
            </div>
          ) : null}

          {/* Tone input for Change Tone button */}
          <div className="flex items-center justify-end gap-2 text-xs text-slate-400">
            <span>Tone preset for &ldquo;Change Tone&rdquo;:</span>
            <input
              type="text"
              value={toneInput}
              onChange={(e) => setToneInput(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1 text-xs text-white w-48"
            />
          </div>

          {/* Section-by-Section Editor */}
          <div className="space-y-4">
            {sectionsDraft.map((sec, idx) => (
              <div
                key={sec.section_id}
                className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3"
              >
                <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
                  <div className="flex items-center gap-2 flex-1">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
                      {sec.section_id}
                    </span>
                    <input
                      type="text"
                      value={sec.title}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSectionsDraft((prev) =>
                          prev.map((item, i) =>
                            i === idx ? { ...item, title: val } : item
                          )
                        );
                      }}
                      className="flex-1 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-1.5 text-sm font-semibold text-white"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    {SECTION_ACTIONS.map((act) => (
                      <button
                        key={act.action}
                        type="button"
                        disabled={busySection === sec.section_id || working}
                        onClick={() =>
                          void handleTransformSection(sec.section_id, act.action)
                        }
                        className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 px-2.5 py-1 text-[11px] text-slate-200 transition"
                      >
                        <Wand2 className="h-3 w-3 text-indigo-400" />
                        {act.label}
                      </button>
                    ))}
                  </div>
                </div>

                {sec.purpose ? (
                  <div className="text-[11px] text-slate-400">Purpose: {sec.purpose}</div>
                ) : null}

                <textarea
                  rows={4}
                  value={sec.narration_text}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSectionsDraft((prev) =>
                      prev.map((item, i) =>
                        i === idx ? { ...item, narration_text: val } : item
                      )
                    );
                  }}
                  className="w-full rounded-lg border border-slate-700 bg-[#07090f] p-3 text-sm text-slate-100 leading-relaxed focus:border-indigo-500 focus:outline-none"
                />

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                  <span>
                    Curiosity moment:{" "}
                    <span className="text-slate-300">
                      {sec.curiosity_moment || "—"}
                    </span>
                  </span>
                  <span>Est. {formatDuration(sec.estimated_duration_seconds)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
