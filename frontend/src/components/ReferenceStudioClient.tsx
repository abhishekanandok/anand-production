"use client";
/* eslint-disable @next/next/no-img-element */

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  Film,
  GitCompare,
  History,
  Layers,
  Loader2,
  Palette,
  Pencil,
  Pin,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
  Wand2,
  XCircle,
} from "lucide-react";
import { ApiClientError, resolveBackendUrl, studioApi } from "@/lib/api";
import type {
  CreativeSkill,
  CreativeSkillVersion,
  ReferenceCollection,
  ReferenceScene,
  ReferenceVideo,
  SkillComparison,
  StudioLearning,
} from "@/types/studio";

const ACTIVE_STATUSES = new Set(["pending", "processing", "analyzing"]);
const TERMINAL_STATUSES = new Set(["ingested", "analyzed", "failed"]);

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiClientError ? err.message : fallback;
}

export function ReferenceStudioClient() {
  const [collections, setCollections] = useState<ReferenceCollection[]>([]);
  const [references, setReferences] = useState<ReferenceVideo[]>([]);
  const [selectedRef, setSelectedRef] = useState<ReferenceVideo | null>(null);
  const [scenes, setScenes] = useState<ReferenceScene[]>([]);
  const [skills, setSkills] = useState<CreativeSkill[]>([]);
  const [learnings, setLearnings] = useState<StudioLearning[]>([]);
  const [selectedCollection, setSelectedCollection] = useState<string>("");

  // Upload form (local files only)
  const [file, setFile] = useState<File | null>(null);
  const [refName, setRefName] = useState("");
  const [refDesc, setRefDesc] = useState("");
  const [newCollectionName, setNewCollectionName] = useState("");
  const [focusNotes, setFocusNotes] = useState("");
  const [newLesson, setNewLesson] = useState("");

  // Skill Library controls
  const [skillQuery, setSkillQuery] = useState("");
  const [skillStatusFilter, setSkillStatusFilter] = useState("");
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<SkillComparison | null>(null);
  const [expandedSkill, setExpandedSkill] = useState<string | null>(null);
  const [editingSkill, setEditingSkill] = useState<CreativeSkill | null>(null);
  const [editPromptsText, setEditPromptsText] = useState("");
  const [editCameraText, setEditCameraText] = useState("");
  const [editImageStyle, setEditImageStyle] = useState("");
  const [editHook, setEditHook] = useState("");
  const [editNote, setEditNote] = useState("");
  const [versionsForSkill, setVersionsForSkill] = useState<CreativeSkillVersion[] | null>(
    null
  );

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const replaceRef = useCallback((next: ReferenceVideo) => {
    setSelectedRef((cur) => (cur && cur.id === next.id ? next : cur));
    setReferences((prev) => prev.map((r) => (r.id === next.id ? next : r)));
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      studioApi.listReferenceCollections(),
      studioApi.listReferences(
        selectedCollection ? { collection_id: selectedCollection } : undefined
      ),
      studioApi.listSkills({
        status: skillStatusFilter || undefined,
        q: skillQuery || undefined,
      }),
      studioApi.listLearnings().catch(() => [] as StudioLearning[]),
    ])
      .then(([colsRes, refsRes, skillsRes, learningsRes]) => {
        if (!active) return;
        setCollections(colsRes);
        setReferences(refsRes.items);
        setSkills(skillsRes);
        setLearnings(learningsRes);
        setSelectedRef((cur) => cur ?? refsRes.items[0] ?? null);
      })
      .catch((err) => {
        if (active) setError(errorText(err, "Failed to load Style Studio."));
      });
    return () => {
      active = false;
    };
  }, [selectedCollection, skillStatusFilter, skillQuery]);

  const activeId = selectedRef?.id ?? null;
  const activeStatus = selectedRef?.status ?? null;
  const isWorking = activeStatus !== null && ACTIVE_STATUSES.has(activeStatus);

  // Load scenes when the selected reference changes or finishes a stage.
  useEffect(() => {
    if (!activeId || isWorking) return;
    let active = true;
    studioApi
      .listReferenceScenes(activeId)
      .then((res) => {
        if (active) setScenes(res.items);
      })
      .catch(() => {
        if (active) setScenes([]);
      });
    return () => {
      active = false;
    };
  }, [activeId, isWorking, activeStatus]);

  // One SSE connection per active job (keyed on id + working flag, not the object).
  useEffect(() => {
    if (!activeId || !isWorking || typeof EventSource === "undefined") return;
    const es = new EventSource(studioApi.getReferenceStreamUrl(activeId));
    es.onmessage = (evt) => {
      try {
        const next = JSON.parse(evt.data) as ReferenceVideo;
        replaceRef(next);
        if (TERMINAL_STATUSES.has(next.status)) es.close();
      } catch {
        // ignore malformed keep-alive payloads
      }
    };
    es.onerror = () => {
      // Stream dropped (e.g. backend restart): fall back to one fetch.
      es.close();
      studioApi.getReference(activeId).then(replaceRef).catch(() => {});
    };
    return () => es.close();
  }, [activeId, isWorking, replaceRef]);

  const handleCreateCollection = async () => {
    if (!newCollectionName.trim()) return;
    setBusyAction("collection");
    setError(null);
    try {
      const col = await studioApi.createReferenceCollection({ name: newCollectionName.trim() });
      setCollections((prev) => [col, ...prev]);
      setSelectedCollection(col.id);
      setNewCollectionName("");
    } catch (err) {
      setError(errorText(err, "Collection creation failed."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Choose a video file from your computer (.mp4, .mov, .webm, .mkv).");
      return;
    }
    const name = refName.trim() || file.name.replace(/\.[^.]+$/, "");
    setBusyAction("ingest");
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", name);
      fd.append("description", refDesc.trim());
      if (selectedCollection) fd.append("collection_id", selectedCollection);
      fd.append("auto_process", "true");
      const created = await studioApi.uploadReferenceVideo(fd);
      setReferences((prev) => [created, ...prev]);
      setSelectedRef(created);
      setScenes([]);
      setRefName("");
      setRefDesc("");
      setFile(null);
    } catch (err) {
      setError(errorText(err, "Failed to upload reference video."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleAnalyze = async (force = false) => {
    if (!selectedRef) return;
    setBusyAction("analyze");
    setError(null);
    setNotice(null);
    try {
      const started = await studioApi.startReferenceAnalysis(selectedRef.id, {
        force_reanalyze: force,
      });
      replaceRef(started);
    } catch (err) {
      setError(errorText(err, "Could not start AI analysis."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleExtractSkills = async () => {
    if (!selectedRef) return;
    setBusyAction("extract");
    setError(null);
    setNotice(null);
    try {
      const created = await studioApi.extractSkillsFromReference(selectedRef.id, {
        focus_notes: focusNotes.trim() || undefined,
      });
      setSkills((prev) => [...created, ...prev.filter((p) => !created.some((c) => c.id === p.id))]);
      const master = created.find((s) => s.skill_kind === "master_style");
      setNotice(
        master
          ? `Extracted ${created.length} skill(s). "${master.name}" is the full style; approve it, then use it on a new video.`
          : `Extracted ${created.length} skill(s).`
      );
      if (master) setExpandedSkill(master.id);
    } catch (err) {
      setError(errorText(err, "Skill extraction failed."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleDeleteReference = async (ref: ReferenceVideo) => {
    if (!window.confirm(`Delete reference "${ref.name}" and its frames?`)) return;
    try {
      await studioApi.deleteReference(ref.id);
      setReferences((prev) => prev.filter((r) => r.id !== ref.id));
      if (selectedRef?.id === ref.id) {
        setSelectedRef(null);
        setScenes([]);
      }
    } catch (err) {
      setError(errorText(err, "Delete failed."));
    }
  };

  const handleApproveSkill = async (skillId: string, status: "approved" | "rejected") => {
    setBusyAction(`approve-${skillId}`);
    setError(null);
    try {
      const updated = await studioApi.approveSkill(skillId, { status });
      setSkills((prev) => prev.map((s) => (s.id === skillId ? updated : s)));
    } catch (err) {
      setError(errorText(err, "Approval failed."));
    } finally {
      setBusyAction(null);
    }
  };

  const startEdit = (sk: CreativeSkill) => {
    setEditingSkill(sk);
    setEditCameraText(sk.camera_language);
    setEditPromptsText(sk.reusable_prompts.join("\n"));
    setEditImageStyle(sk.image_prompt_style ?? "");
    setEditHook(sk.hook_formula ?? "");
    setEditNote("");
  };

  const handleSaveSkillEdit = async () => {
    if (!editingSkill) return;
    setBusyAction("save-skill");
    setError(null);
    try {
      const updated = await studioApi.updateSkill(editingSkill.id, {
        camera_language: editCameraText,
        image_prompt_style: editImageStyle,
        hook_formula: editHook,
        reusable_prompts: editPromptsText
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean),
        edit_notes: editNote || "Creator refined instructions",
      });
      setSkills((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setEditingSkill(null);
    } catch (err) {
      setError(errorText(err, "Skill update failed."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleCompare = async () => {
    if (compareIds.length < 2) return;
    setBusyAction("compare");
    setError(null);
    try {
      setComparison(await studioApi.compareSkills(compareIds));
    } catch (err) {
      setError(errorText(err, "Comparison failed."));
    } finally {
      setBusyAction(null);
    }
  };

  const handleAddLesson = async () => {
    if (newLesson.trim().length < 8) return;
    try {
      const created = await studioApi.addLearning({ text: newLesson.trim() });
      setLearnings((prev) => [created, ...prev.filter((l) => l.id !== created.id)]);
      setNewLesson("");
    } catch (err) {
      setError(errorText(err, "Could not save lesson."));
    }
  };

  const handlePinLesson = async (lesson: StudioLearning) => {
    try {
      const updated = await studioApi.pinLearning(lesson.id, !lesson.pinned);
      setLearnings((prev) =>
        [...prev.map((l) => (l.id === updated.id ? updated : l))].sort(
          (a, b) => Number(b.pinned) - Number(a.pinned)
        )
      );
    } catch (err) {
      setError(errorText(err, "Could not update lesson."));
    }
  };

  const handleDeleteLesson = async (lesson: StudioLearning) => {
    try {
      await studioApi.deleteLearning(lesson.id);
      setLearnings((prev) => prev.filter((l) => l.id !== lesson.id));
    } catch (err) {
      setError(errorText(err, "Could not delete lesson."));
    }
  };

  const profile = selectedRef?.style_profile ?? null;
  const pacing = selectedRef?.pacing ?? null;
  const canAnalyze =
    !!selectedRef && selectedRef.scene_count > 0 && !isWorking && busyAction !== "analyze";
  const canExtract =
    !!selectedRef &&
    !isWorking &&
    busyAction !== "extract" &&
    (selectedRef.status === "analyzed" || (selectedRef.analyzed_scene_count ?? 0) > 0);

  return (
    <div className="space-y-8 animate-fade-in-up">
      {/* Header */}
      <header className="glass-surface p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-bricolage text-3xl font-bold text-foreground">Style Studio</h1>
          <p className="text-sm text-muted-foreground mt-1">
            1. Upload a video whose style you love &rarr; 2. AI watches every shot &amp; the whole
            film &rarr; 3. Extract its style &rarr; 4. Use that style on any new topic.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={newCollectionName}
            onChange={(e) => setNewCollectionName(e.target.value)}
            placeholder="New collection..."
            className="rounded-full border border-white/60 dark:border-white/10 bg-white/65 dark:bg-white/5 px-3.5 py-1.5 text-xs text-foreground"
          />
          <button
            type="button"
            disabled={busyAction === "collection"}
            onClick={() => void handleCreateCollection()}
            className="inline-flex items-center gap-1 rounded-full bg-white/75 dark:bg-white/10 border border-white/60 dark:border-white/15 px-3.5 py-1.5 text-xs font-medium text-foreground hover:bg-primary hover:text-primary-foreground transition"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Collection
          </button>
        </div>
      </header>

      {error ? (
        <div
          role="alert"
          className="glass-surface border-rose-500/45 bg-rose-500/10 p-4 text-sm text-rose-500 dark:text-rose-200"
        >
          {error}
        </div>
      ) : null}
      {notice ? (
        <div
          role="status"
          className="glass-surface border-emerald-500/45 bg-emerald-500/10 p-4 text-sm text-emerald-600 dark:text-emerald-200"
        >
          {notice}
        </div>
      ) : null}

      {/* Top Row: Upload + Reference Library */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form
          onSubmit={(e) => void handleIngest(e)}
          className="lg:col-span-5 glass-surface p-5 space-y-4"
        >
          <h2 className="font-bricolage text-base font-bold text-foreground">
            Upload Reference Video
          </h2>

          <label className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-primary/40 bg-primary/5 p-5 text-center cursor-pointer hover:bg-primary/10 transition">
            <Upload className="h-5 w-5 text-primary mb-1.5" />
            <span className="text-xs font-medium text-foreground">
              {file ? file.name : "Choose a video from your computer (MP4 / MOV / WebM / MKV)"}
            </span>
            <input
              type="file"
              aria-label="Reference video file"
              accept=".mp4,.mov,.webm,.mkv,.m4v,video/*"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="hidden"
            />
          </label>

          <input
            type="text"
            aria-label="Reference Name"
            value={refName}
            onChange={(e) => setRefName(e.target.value)}
            placeholder="Name (defaults to the file name)"
            className="w-full rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          />

          <textarea
            aria-label="Reference Description"
            value={refDesc}
            onChange={(e) => setRefDesc(e.target.value)}
            rows={2}
            placeholder="What do you like about it? (lighting, pacing, text style...) The AI pays extra attention to this."
            className="w-full rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          />

          <select
            aria-label="Collection Filter"
            value={selectedCollection}
            onChange={(e) => setSelectedCollection(e.target.value)}
            className="w-full rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          >
            <option value="">All Collections</option>
            {collections.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.reference_count})
              </option>
            ))}
          </select>

          <button
            type="submit"
            disabled={busyAction === "ingest" || !file}
            className="w-full rounded-full bg-primary hover:opacity-95 px-4 py-2.5 text-xs font-semibold text-primary-foreground transition shadow-[0_8px_22px_-6px_hsl(var(--primary)/0.65)] disabled:opacity-50"
          >
            {busyAction === "ingest" ? "Uploading..." : "Upload & Detect Scenes"}
          </button>
        </form>

        <div className="lg:col-span-7 glass-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-bricolage text-base font-bold text-foreground">
              Reference Library ({references.length})
            </h2>
            {selectedRef ? (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={!canAnalyze}
                  onClick={() => void handleAnalyze(false)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-primary/15 border border-primary/40 hover:bg-primary hover:text-primary-foreground px-3.5 py-1.5 text-xs font-semibold text-primary transition disabled:opacity-50"
                >
                  {isWorking && activeStatus === "analyzing" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Eye className="h-3.5 w-3.5" />
                  )}
                  {selectedRef.status === "analyzed" ? "Analyze Again" : "Analyze Style (AI)"}
                </button>
                <button
                  type="button"
                  disabled={!canExtract}
                  onClick={() => void handleExtractSkills()}
                  className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 border border-emerald-500/40 hover:bg-emerald-500 hover:text-white px-3.5 py-1.5 text-xs font-semibold text-emerald-500 dark:text-emerald-300 transition disabled:opacity-50"
                >
                  {busyAction === "extract" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Layers className="h-3.5 w-3.5" />
                  )}
                  Extract Style Skill
                </button>
              </div>
            ) : null}
          </div>

          {references.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-white/20 p-8 text-center text-xs text-muted-foreground">
              Upload a video on the left. Its scenes, keyframes and narration are extracted
              automatically.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-64 overflow-y-auto pr-1">
              {references.map((ref) => {
                const active = selectedRef?.id === ref.id;
                return (
                  <div
                    key={ref.id}
                    role="button"
                    tabIndex={0}
                    onClick={() => setSelectedRef(ref)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") setSelectedRef(ref);
                    }}
                    className={`cursor-pointer rounded-2xl border p-3.5 transition ${
                      active
                        ? "border-primary/60 bg-primary/10"
                        : "border-white/50 dark:border-white/10 bg-white/50 dark:bg-white/5 hover:border-primary/35"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-semibold text-xs text-foreground truncate">
                          {ref.name}
                        </div>
                        <div className="text-[11px] text-muted-foreground mt-0.5">
                          {ref.technical_metadata.width}x{ref.technical_metadata.height} ·{" "}
                          {ref.technical_metadata.duration_seconds.toFixed(1)}s ·{" "}
                          {ref.scene_count} scenes
                          {ref.analyzed_scene_count
                            ? ` · ${ref.analyzed_scene_count} analyzed`
                            : ""}
                        </div>
                      </div>
                      <button
                        type="button"
                        aria-label={`Delete reference ${ref.name}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleDeleteReference(ref);
                        }}
                        className="text-muted-foreground hover:text-rose-400 p-1"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[11px]">
                      <span
                        className={`capitalize font-medium ${
                          ref.status === "failed" ? "text-rose-400" : "text-primary"
                        }`}
                      >
                        {ref.status} ({ref.progress_pct}%)
                      </span>
                      <span className="text-muted-foreground truncate max-w-[140px]">
                        {ref.current_step}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {selectedRef ? (
            <div className="glass-subtle p-3.5 text-xs space-y-2">
              <div className="flex items-center justify-between gap-3 font-medium text-foreground">
                <span>{selectedRef.detail || "Ready."}</span>
                <span className="text-primary shrink-0">{selectedRef.progress_pct}%</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden">
                <div
                  className={`h-full transition-all ${
                    selectedRef.status === "failed"
                      ? "bg-rose-500"
                      : "bg-gradient-to-r from-primary to-amber-400"
                  }`}
                  style={{ width: `${selectedRef.progress_pct}%` }}
                />
              </div>
              {selectedRef.status === "failed" && selectedRef.error_message ? (
                <p className="text-rose-400">{selectedRef.error_message}</p>
              ) : null}
              {selectedRef.recent_logs.length > 0 ? (
                <ul className="text-[11px] text-muted-foreground space-y-0.5">
                  {selectedRef.recent_logs.slice(-3).map((l, i) => (
                    <li key={`${i}-${l}`}>{l}</li>
                  ))}
                </ul>
              ) : null}
              {canExtract ? (
                <input
                  type="text"
                  aria-label="Extraction focus"
                  value={focusNotes}
                  onChange={(e) => setFocusNotes(e.target.value)}
                  placeholder="Optional focus for extraction, e.g. 'the stamp reveals and warm lighting'"
                  className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-1.5 text-[11px] text-foreground"
                />
              ) : null}
            </div>
          ) : null}
        </div>
      </div>

      {/* Style DNA of the selected reference */}
      {selectedRef && (profile || pacing) ? (
        <section className="glass-surface p-6 space-y-4" aria-label="Style DNA">
          <h2 className="font-bricolage text-lg font-bold text-foreground flex items-center gap-2">
            <Palette className="h-4 w-4 text-primary" />
            Style DNA {profile?.style_name ? `· ${profile.style_name}` : ""}
          </h2>
          {profile?.one_line_summary ? (
            <p className="text-sm text-muted-foreground">{profile.one_line_summary}</p>
          ) : null}
          {pacing ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              {[
                ["Avg shot", `${pacing.avg_shot_seconds}s`],
                ["Cuts / min", String(pacing.cuts_per_minute)],
                ["Shots < 2s", `${pacing.pct_shots_under_2s}%`],
                ["Shots", String(pacing.scene_count)],
              ].map(([label, val]) => (
                <div key={label} className="glass-subtle p-3">
                  <div className="text-muted-foreground">{label}</div>
                  <div className="text-base font-bold text-foreground">{val}</div>
                </div>
              ))}
            </div>
          ) : null}
          {profile ? (
            <dl className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-2 text-xs">
              {(
                [
                  ["Look", profile.visual_look],
                  ["Hook", profile.hook_formula],
                  ["Narration", profile.narration_style],
                  ["Camera", profile.camera_language],
                  ["Lighting", profile.lighting],
                  ["Colour grade", `${profile.color_grade} (${profile.grade_preset})`],
                  ["Text & typography", profile.typography_and_text],
                  ["Music & sound", profile.music_and_sound],
                  ["Image prompt style", profile.image_prompt_style],
                  ["Signature moves", (profile.signature_moves || []).join(" · ")],
                ] as [string, string][]
              )
                .filter(([, v]) => v && v.trim() && v.trim() !== "()")
                .map(([k, v]) => (
                  <div key={k}>
                    <dt className="font-semibold text-foreground">{k}</dt>
                    <dd className="text-muted-foreground">{v}</dd>
                  </div>
                ))}
            </dl>
          ) : null}
        </section>
      ) : null}

      {/* Scene-by-Scene Breakdown */}
      {selectedRef && scenes.length > 0 ? (
        <section className="glass-surface p-6 space-y-4">
          <h2 className="font-bricolage text-lg font-bold text-foreground flex items-center gap-2">
            <Film className="h-4 w-4 text-primary" />
            Scene Breakdown ({scenes.length} scenes)
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 max-h-[720px] overflow-y-auto pr-1">
            {scenes.map((sc) => {
              const obs = (sc.analysis ?? {}) as Record<string, unknown>;
              const palette = Array.isArray(obs.color_palette)
                ? (obs.color_palette as string[])
                : [];
              return (
                <div
                  key={sc.id}
                  className="rounded-2xl border border-white/60 dark:border-white/10 bg-white/60 dark:bg-white/5 overflow-hidden flex flex-col"
                >
                  {sc.keyframe_url ? (
                    <img
                      src={resolveBackendUrl(sc.keyframe_url)}
                      alt={`Scene ${sc.scene_index} keyframe`}
                      loading="lazy"
                      className="w-full h-36 object-cover bg-black/20"
                    />
                  ) : null}
                  <div className="p-4 space-y-2 text-xs flex-1">
                    <div className="flex items-center justify-between font-semibold text-foreground">
                      <span>
                        Scene #{sc.scene_index} ({sc.start_seconds.toFixed(1)}s–
                        {sc.end_seconds.toFixed(1)}s)
                      </span>
                      <span className="text-[11px] text-primary">
                        {sc.duration_seconds.toFixed(1)}s
                      </span>
                    </div>
                    {sc.transcript_excerpt ? (
                      <p className="text-[11px] italic text-muted-foreground line-clamp-2">
                        &ldquo;{sc.transcript_excerpt}&rdquo;
                      </p>
                    ) : null}
                    {sc.analysis ? (
                      <div className="space-y-1 text-[11px] text-muted-foreground pt-1 border-t border-black/5 dark:border-white/10">
                        <div>{String(obs.scene_summary || "")}</div>
                        <div>
                          <strong className="text-foreground">Camera:</strong>{" "}
                          {String(obs.camera_angle || "")} · {String(obs.camera_movement || "")}
                        </div>
                        <div>
                          <strong className="text-foreground">Lighting:</strong>{" "}
                          {String(obs.lighting || "")}
                        </div>
                        {palette.length > 0 ? (
                          <div className="flex items-center gap-1 pt-1">
                            {palette.slice(0, 5).map((hex) => (
                              <span
                                key={hex}
                                title={hex}
                                className="h-4 w-4 rounded-full border border-white/40"
                                style={{ backgroundColor: hex }}
                              />
                            ))}
                          </div>
                        ) : null}
                      </div>
                    ) : (
                      <div className="text-[11px] text-muted-foreground">Not analyzed yet.</div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Skill Library */}
      <section className="glass-surface p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="font-bricolage text-xl font-bold text-foreground">
              Style &amp; Skill Library ({skills.length})
            </h2>
            <p className="text-xs text-muted-foreground">
              <Palette className="inline h-3 w-3 text-amber-500" /> Full styles drive the whole
              video. Techniques add one move. Every video you make teaches the styles it used.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="h-3.5 w-3.5 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={skillQuery}
                onChange={(e) => setSkillQuery(e.target.value)}
                placeholder="Search skills..."
                className="rounded-full border border-white/60 dark:border-white/10 bg-white/65 dark:bg-white/5 pl-8 pr-3.5 py-1.5 text-xs text-foreground"
              />
            </div>
            <select
              aria-label="Skill Status Filter"
              value={skillStatusFilter}
              onChange={(e) => setSkillStatusFilter(e.target.value)}
              className="rounded-full border border-white/60 dark:border-white/10 bg-white/65 dark:bg-white/5 px-3 py-1.5 text-xs text-foreground"
            >
              <option value="">All Statuses</option>
              <option value="draft">Draft</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
            {compareIds.length >= 2 ? (
              <button
                type="button"
                onClick={() => void handleCompare()}
                className="inline-flex items-center gap-1.5 rounded-full bg-primary px-3.5 py-1.5 text-xs font-semibold text-primary-foreground"
              >
                <GitCompare className="h-3.5 w-3.5" />
                Compare ({compareIds.length})
              </button>
            ) : null}
          </div>
        </div>

        {comparison ? (
          <div className="glass-subtle p-4 space-y-2 text-xs border-primary/35">
            <div className="flex items-center justify-between font-semibold text-foreground">
              <span>Comparison ({comparison.skills.map((s) => s.name).join(" vs ")})</span>
              <button
                type="button"
                onClick={() => setComparison(null)}
                className="text-muted-foreground hover:text-foreground"
              >
                Close
              </button>
            </div>
            <div className="text-muted-foreground">
              <strong>Shared:</strong> {comparison.shared_techniques.join(" · ") || "None"}
            </div>
            <div className="text-muted-foreground">
              <strong>Combinations:</strong> {comparison.complementary_combinations.join(" | ")}
            </div>
          </div>
        ) : null}

        {editingSkill ? (
          <div className="glass-subtle p-4 space-y-3 border-primary/40 text-xs">
            <div className="font-semibold text-foreground">
              Edit &ldquo;{editingSkill.name}&rdquo; (saves as v{editingSkill.version + 1})
            </div>
            <label className="block space-y-1">
              <span className="text-muted-foreground">Image look (added to every image prompt)</span>
              <textarea
                value={editImageStyle}
                onChange={(e) => setEditImageStyle(e.target.value)}
                rows={2}
                className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-muted-foreground">Hook formula</span>
              <input
                type="text"
                value={editHook}
                onChange={(e) => setEditHook(e.target.value)}
                className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-muted-foreground">Camera language</span>
              <input
                type="text"
                value={editCameraText}
                onChange={(e) => setEditCameraText(e.target.value)}
                className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-muted-foreground">Reusable prompts (one per line)</span>
              <textarea
                value={editPromptsText}
                onChange={(e) => setEditPromptsText(e.target.value)}
                rows={3}
                className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
              />
            </label>
            <input
              type="text"
              value={editNote}
              onChange={(e) => setEditNote(e.target.value)}
              placeholder="What changed? (version note)"
              className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditingSkill(null)}
                className="rounded-full border border-white/40 px-3.5 py-1.5 text-muted-foreground"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busyAction === "save-skill"}
                onClick={() => void handleSaveSkillEdit()}
                className="rounded-full bg-primary px-4 py-1.5 font-semibold text-primary-foreground disabled:opacity-50"
              >
                Save New Version
              </button>
            </div>
          </div>
        ) : null}

        {versionsForSkill ? (
          <div className="glass-subtle p-4 space-y-2 text-xs">
            <div className="flex items-center justify-between font-semibold text-foreground">
              <span>Version History</span>
              <button
                type="button"
                onClick={() => setVersionsForSkill(null)}
                className="text-muted-foreground"
              >
                Close
              </button>
            </div>
            {versionsForSkill.map((v) => (
              <div
                key={v.id}
                className="flex items-center justify-between border-t border-black/5 dark:border-white/10 pt-2"
              >
                <span className="font-semibold text-primary">v{v.version_number}</span>
                <span className="text-muted-foreground">{v.change_note}</span>
              </div>
            ))}
          </div>
        ) : null}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {skills.map((sk) => {
            const isChecked = compareIds.includes(sk.id);
            const isMaster = sk.skill_kind === "master_style";
            const expanded = expandedSkill === sk.id;
            const lessons = sk.learned_lessons ?? [];
            return (
              <article
                key={sk.id}
                className={`rounded-2xl border p-4 space-y-3 text-xs ${
                  isMaster
                    ? "border-amber-500/40 bg-amber-500/5"
                    : "border-white/60 dark:border-white/10 bg-white/60 dark:bg-white/5"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <input
                        type="checkbox"
                        aria-label={`Select ${sk.name} for comparison`}
                        checked={isChecked}
                        onChange={() =>
                          setCompareIds((prev) =>
                            isChecked ? prev.filter((id) => id !== sk.id) : [...prev.slice(-3), sk.id]
                          )
                        }
                      />
                      {isMaster ? <Palette className="h-3.5 w-3.5 text-amber-500" /> : null}
                      <h3 className="font-bricolage text-sm font-bold text-foreground">{sk.name}</h3>
                      <span className="rounded-full bg-primary/15 text-primary px-2 py-0.5 text-[10px] font-semibold">
                        v{sk.version}
                      </span>
                    </div>
                    <p className="text-muted-foreground mt-1">{sk.description}</p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold capitalize ${
                      sk.validation_status === "approved"
                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-500 dark:text-emerald-300"
                        : sk.validation_status === "rejected"
                          ? "border-rose-500/40 bg-rose-500/15 text-rose-400"
                          : "border-amber-500/40 bg-amber-500/15 text-amber-500 dark:text-amber-300"
                    }`}
                  >
                    {sk.validation_status}
                  </span>
                </div>

                <div className="flex flex-wrap gap-1.5 text-[10px]">
                  {isMaster ? (
                    <span className="rounded-full bg-amber-500/15 text-amber-600 dark:text-amber-300 px-2 py-0.5">
                      Full style
                    </span>
                  ) : null}
                  {sk.grade_preset && sk.grade_preset !== "none" ? (
                    <span className="rounded-full bg-black/5 dark:bg-white/10 px-2 py-0.5 text-muted-foreground">
                      grade: {sk.grade_preset}
                    </span>
                  ) : null}
                  {sk.target_shot_seconds ? (
                    <span className="rounded-full bg-black/5 dark:bg-white/10 px-2 py-0.5 text-muted-foreground">
                      ~{sk.target_shot_seconds}s shots
                    </span>
                  ) : null}
                  {lessons.length > 0 ? (
                    <span className="rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 px-2 py-0.5">
                      {lessons.length} lessons learned
                    </span>
                  ) : null}
                  {sk.usage_count ? (
                    <span className="rounded-full bg-black/5 dark:bg-white/10 px-2 py-0.5 text-muted-foreground">
                      used in {sk.usage_count} video(s)
                    </span>
                  ) : null}
                </div>

                {expanded ? (
                  <div className="space-y-1.5 text-[11px] text-muted-foreground">
                    {sk.hook_formula ? (
                      <div>
                        <strong className="text-foreground">Hook:</strong> {sk.hook_formula}
                      </div>
                    ) : null}
                    {sk.image_prompt_style ? (
                      <div>
                        <strong className="text-foreground">Image look:</strong>{" "}
                        {sk.image_prompt_style}
                      </div>
                    ) : null}
                    {sk.camera_language ? (
                      <div>
                        <strong className="text-foreground">Camera:</strong> {sk.camera_language}
                      </div>
                    ) : null}
                    {(sk.signature_moves ?? []).length > 0 ? (
                      <div>
                        <strong className="text-foreground">Signature moves:</strong>{" "}
                        {(sk.signature_moves ?? []).join(" · ")}
                      </div>
                    ) : null}
                    {(sk.preferred_transitions ?? []).length > 0 ? (
                      <div>
                        <strong className="text-foreground">Transitions:</strong>{" "}
                        {(sk.preferred_transitions ?? []).join(", ")}
                      </div>
                    ) : null}
                    {sk.observed_characteristics.length > 0 ? (
                      <div>
                        <span className="font-semibold text-cyan-500">Observed:</span>{" "}
                        {sk.observed_characteristics.join(" · ")}
                      </div>
                    ) : null}
                    {sk.inferred_techniques.length > 0 ? (
                      <div>
                        <span className="font-semibold text-amber-500">Inferred:</span>{" "}
                        {sk.inferred_techniques.join(" · ")}
                      </div>
                    ) : null}
                    {sk.verified_methods.length > 0 ? (
                      <div>
                        <span className="font-semibold text-emerald-500">Verified:</span>{" "}
                        {sk.verified_methods.join(" · ")}
                      </div>
                    ) : null}
                    {lessons.length > 0 ? (
                      <div>
                        <strong className="text-emerald-500">Learned from your videos:</strong>
                        <ul className="list-disc pl-4">
                          {lessons.slice(-6).map((l) => (
                            <li key={l}>{l}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                ) : null}

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-black/5 dark:border-white/10">
                  <div className="flex items-center gap-1.5">
                    {sk.validation_status !== "rejected" ? (
                      <Link
                        href={`/projects/new?style=${encodeURIComponent(sk.id)}`}
                        className="inline-flex items-center gap-1 rounded-full bg-primary px-2.5 py-1 text-[11px] font-semibold text-primary-foreground"
                      >
                        <Wand2 className="h-3 w-3" />
                        Use this style
                      </Link>
                    ) : null}
                    {sk.validation_status !== "approved" ? (
                      <button
                        type="button"
                        onClick={() => void handleApproveSkill(sk.id, "approved")}
                        className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 hover:bg-emerald-500 hover:text-white text-emerald-500 dark:text-emerald-300 px-2.5 py-1 text-[11px] font-medium transition"
                      >
                        <CheckCircle2 className="h-3 w-3" />
                        Approve
                      </button>
                    ) : null}
                    {sk.validation_status !== "rejected" ? (
                      <button
                        type="button"
                        onClick={() => void handleApproveSkill(sk.id, "rejected")}
                        className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 hover:bg-rose-500 hover:text-white text-rose-400 px-2.5 py-1 text-[11px] font-medium transition"
                      >
                        <XCircle className="h-3 w-3" />
                        Reject
                      </button>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => setExpandedSkill(expanded ? null : sk.id)}
                      className="inline-flex items-center gap-1 rounded-full border border-white/40 dark:border-white/15 px-2.5 py-1 text-[11px] text-foreground hover:bg-white/10"
                    >
                      {expanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                      Details
                    </button>
                    <button
                      type="button"
                      onClick={() => startEdit(sk)}
                      className="inline-flex items-center gap-1 rounded-full border border-white/40 dark:border-white/15 px-2.5 py-1 text-[11px] text-foreground hover:bg-white/10"
                    >
                      <Pencil className="h-3 w-3" />
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void studioApi.listSkillVersions(sk.id).then(setVersionsForSkill)
                      }
                      className="inline-flex items-center gap-1 rounded-full border border-white/40 dark:border-white/15 px-2.5 py-1 text-[11px] text-muted-foreground hover:text-foreground"
                    >
                      <History className="h-3 w-3" />
                      Versions
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      {/* Studio Memory */}
      <section className="glass-surface p-6 space-y-4" aria-label="Studio Memory">
        <div>
          <h2 className="font-bricolage text-xl font-bold text-foreground flex items-center gap-2">
            <Brain className="h-5 w-5 text-primary" />
            Studio Memory ({learnings.length})
          </h2>
          <p className="text-xs text-muted-foreground">
            Lessons your agents learned from quality reviews and your feedback. The newest and
            pinned lessons go into every script, storyboard and image prompt.
          </p>
        </div>
        <div className="flex gap-2">
          <input
            type="text"
            aria-label="New lesson"
            value={newLesson}
            onChange={(e) => setNewLesson(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void handleAddLesson();
            }}
            placeholder="Teach a rule, e.g. 'Always show the subject in the first second'"
            className="flex-1 rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          />
          <button
            type="button"
            disabled={newLesson.trim().length < 8}
            onClick={() => void handleAddLesson()}
            className="inline-flex items-center gap-1 rounded-full bg-primary px-3.5 py-1.5 text-xs font-semibold text-primary-foreground disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Teach
          </button>
        </div>
        {learnings.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            No lessons yet. They appear automatically after each video&apos;s quality review, or
            when you rate a finished video.
          </p>
        ) : (
          <ul className="space-y-2 max-h-80 overflow-y-auto pr-1">
            {learnings.map((l) => (
              <li
                key={l.id}
                className="flex items-start justify-between gap-3 rounded-xl border border-white/50 dark:border-white/10 bg-white/50 dark:bg-white/5 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <p className="text-foreground">{l.text}</p>
                  <p className="text-[10px] text-muted-foreground mt-0.5">
                    {l.source.replace(/_/g, " ")}
                    {l.score !== null && l.score !== undefined
                      ? ` · score ${Math.round(l.score * 100)}%`
                      : ""}
                  </p>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    aria-label={l.pinned ? "Unpin lesson" : "Pin lesson"}
                    onClick={() => void handlePinLesson(l)}
                    className={`p-1 ${l.pinned ? "text-amber-500" : "text-muted-foreground hover:text-foreground"}`}
                  >
                    <Pin className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Delete lesson"
                    onClick={() => void handleDeleteLesson(l)}
                    className="p-1 text-muted-foreground hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
