"use client";
/* eslint-disable @next/next/no-img-element */

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clapperboard,
  Film,
  GitCompare,
  History,
  Layers,
  Link2,
  Loader2,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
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
} from "@/types/studio";

export function ReferenceStudioClient() {
  const [collections, setCollections] = useState<ReferenceCollection[]>([]);
  const [references, setReferences] = useState<ReferenceVideo[]>([]);
  const [selectedRef, setSelectedRef] = useState<ReferenceVideo | null>(null);
  const [scenes, setScenes] = useState<ReferenceScene[]>([]);
  const [skills, setSkills] = useState<CreativeSkill[]>([]);
  const [selectedCollection, setSelectedCollection] = useState<string>("");

  // Upload & URL forms
  const [ingestMode, setIngestMode] = useState<"upload" | "url">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [sourceUrl, setSourceUrl] = useState("");
  const [refName, setRefName] = useState("");
  const [refDesc, setRefDesc] = useState("");
  const [newCollectionName, setNewCollectionName] = useState("");

  // Skill Library controls
  const [skillQuery, setSkillQuery] = useState("");
  const [skillStatusFilter, setSkillStatusFilter] = useState("");
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [comparison, setComparison] = useState<SkillComparison | null>(null);
  const [editingSkill, setEditingSkill] = useState<CreativeSkill | null>(null);
  const [editPromptsText, setEditPromptsText] = useState("");
  const [editCameraText, setEditCameraText] = useState("");
  const [editNote, setEditNote] = useState("");
  const [versionsForSkill, setVersionsForSkill] = useState<CreativeSkillVersion[] | null>(
    null
  );

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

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
    ])
      .then(([colsRes, refsRes, skillsRes]) => {
        if (!active) return;
        setCollections(colsRes);
        setReferences(refsRes.items);
        setSkills(skillsRes);
        setSelectedRef((cur) => cur ?? refsRes.items[0] ?? null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiClientError
            ? err.message
            : "Failed to load Reference Learning Studio."
        );
      });
    return () => {
      active = false;
    };
  }, [selectedCollection, skillStatusFilter, skillQuery]);

  // Load scenes whenever selected reference changes
  useEffect(() => {
    if (!selectedRef) return;
    let active = true;
    studioApi
      .listReferenceScenes(selectedRef.id)
      .then((res) => {
        if (active) setScenes(res.items);
      })
      .catch(() => {
        if (active) setScenes([]);
      });
    return () => {
      active = false;
    };
  }, [selectedRef]);

  const visibleScenes = selectedRef ? scenes : [];

  // SSE subscription while active reference is processing or analyzing
  useEffect(() => {
    if (
      !selectedRef ||
      !["pending", "processing", "analyzing"].includes(selectedRef.status)
    ) {
      return;
    }
    if (typeof EventSource === "undefined") return;
    const es = new EventSource(studioApi.getReferenceStreamUrl(selectedRef.id));
    es.onmessage = (evt) => {
      try {
        const next = JSON.parse(evt.data) as ReferenceVideo;
        setSelectedRef(next);
        setReferences((prev) => prev.map((r) => (r.id === next.id ? next : r)));
        if (["ingested", "analyzed", "failed"].includes(next.status)) {
          es.close();
          studioApi
            .listReferenceScenes(next.id)
            .then((res) => setScenes(res.items))
            .catch(() => {});
        }
      } catch {
        // ignore parse errors
      }
    };
    return () => {
      es.close();
    };
  }, [selectedRef]);

  const handleCreateCollection = async () => {
    if (!newCollectionName.trim()) return;
    setBusyAction("collection");
    setError(null);
    try {
      const col = await studioApi.createReferenceCollection({
        name: newCollectionName.trim(),
      });
      setCollections((prev) => [col, ...prev]);
      setSelectedCollection(col.id);
      setNewCollectionName("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Collection creation failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!refName.trim()) {
      setError("Please provide a reference name.");
      return;
    }
    setBusyAction("ingest");
    setError(null);
    try {
      let created: ReferenceVideo;
      if (ingestMode === "upload") {
        if (!file) {
          setError("Please select a video file (.mp4, .mov, .webm, .mkv).");
          setBusyAction(null);
          return;
        }
        const fd = new FormData();
        fd.append("file", file);
        fd.append("name", refName.trim());
        fd.append("description", refDesc.trim());
        if (selectedCollection) fd.append("collection_id", selectedCollection);
        fd.append("auto_process", "true");
        created = await studioApi.uploadReferenceVideo(fd);
      } else {
        created = await studioApi.importReferenceUrl({
          url: sourceUrl.trim(),
          name: refName.trim(),
          description: refDesc.trim(),
          collection_id: selectedCollection || null,
          auto_process: true,
        });
      }
      setReferences((prev) => [created, ...prev]);
      setSelectedRef(created);
      setRefName("");
      setRefDesc("");
      setFile(null);
      setSourceUrl("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to ingest reference.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleAnalyzeScenes = async () => {
    if (!selectedRef) return;
    setBusyAction("analyze");
    setError(null);
    try {
      await studioApi.analyzeReference(selectedRef.id);
      const updated = await studioApi.getReference(selectedRef.id);
      setSelectedRef(updated);
      setReferences((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      const scRes = await studioApi.listReferenceScenes(updated.id);
      setScenes(scRes.items);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "AI scene analysis failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleExtractSkills = async () => {
    if (!selectedRef) return;
    setBusyAction("extract");
    setError(null);
    try {
      const created = await studioApi.extractSkillsFromReference(selectedRef.id);
      setSkills((prev) => [...created, ...prev]);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Skill extraction failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleApproveSkill = async (
    skillId: string,
    status: "approved" | "rejected"
  ) => {
    setBusyAction(`approve-${skillId}`);
    setError(null);
    try {
      const updated = await studioApi.approveSkill(skillId, { status });
      setSkills((prev) => prev.map((s) => (s.id === skillId ? updated : s)));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Approval failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleSaveSkillEdit = async () => {
    if (!editingSkill) return;
    setBusyAction("save-skill");
    setError(null);
    try {
      const updated = await studioApi.updateSkill(editingSkill.id, {
        camera_language: editCameraText,
        reusable_prompts: editPromptsText
          .split("\n")
          .map((l) => l.trim())
          .filter(Boolean),
        edit_notes: editNote || "Creator refined instructions",
      });
      setSkills((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setEditingSkill(null);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Skill update failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleCompare = async () => {
    if (compareIds.length < 2) return;
    setBusyAction("compare");
    setError(null);
    try {
      const res = await studioApi.compareSkills(compareIds);
      setComparison(res);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Comparison failed.");
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div className="space-y-8 animate-fade-in-up">
      {/* Header */}
      <header className="glass-surface p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-[11px] font-medium text-primary mb-2">
            <Clapperboard className="h-3.5 w-3.5" />
            Reference Video Learning Studio
          </div>
          <h1 className="font-bricolage text-3xl font-bold text-foreground">
            Learn &amp; Extract Creative Skills
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Ingest reference films, dissect scenes &amp; camera rhythms with vision AI, and
            curate versioned reusable production skills.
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

      {/* Top Row: Ingest Form + Reference Library Picker */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form
          onSubmit={(e) => void handleIngest(e)}
          className="lg:col-span-5 glass-surface p-5 space-y-4"
        >
          <div className="flex items-center justify-between">
            <h2 className="font-bricolage text-base font-bold text-foreground">
              Ingest Reference Video
            </h2>
            <div className="inline-flex rounded-full border border-white/60 dark:border-white/10 bg-black/5 dark:bg-white/5 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setIngestMode("upload")}
                className={`rounded-full px-3 py-1 transition ${
                  ingestMode === "upload"
                    ? "bg-primary text-primary-foreground font-medium"
                    : "text-muted-foreground"
                }`}
              >
                Upload File
              </button>
              <button
                type="button"
                onClick={() => setIngestMode("url")}
                className={`rounded-full px-3 py-1 transition ${
                  ingestMode === "url"
                    ? "bg-primary text-primary-foreground font-medium"
                    : "text-muted-foreground"
                }`}
              >
                Import URL
              </button>
            </div>
          </div>

          <input
            type="text"
            aria-label="Reference Name"
            value={refName}
            onChange={(e) => setRefName(e.target.value)}
            placeholder="Reference title (e.g. Apple Launch Commercial)"
            className="w-full rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          />

          <textarea
            aria-label="Reference Description"
            value={refDesc}
            onChange={(e) => setRefDesc(e.target.value)}
            rows={2}
            placeholder="Notes on style, lighting, or pacing to study..."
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

          {ingestMode === "upload" ? (
            <label className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-primary/40 bg-primary/5 p-5 text-center cursor-pointer hover:bg-primary/10 transition">
              <Upload className="h-5 w-5 text-primary mb-1.5" />
              <span className="text-xs font-medium text-foreground">
                {file ? file.name : "Choose MP4 / MOV / WebM / MKV"}
              </span>
              <input
                type="file"
                accept=".mp4,.mov,.webm,.mkv,.m4v,video/*"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="hidden"
              />
            </label>
          ) : (
            <div className="flex items-center gap-2 rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2">
              <Link2 className="h-4 w-4 text-primary shrink-0" />
              <input
                type="url"
                aria-label="Video URL"
                value={sourceUrl}
                onChange={(e) => setSourceUrl(e.target.value)}
                placeholder="https://example.com/reference.mp4"
                className="w-full bg-transparent text-xs text-foreground focus:outline-none"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={busyAction === "ingest"}
            className="w-full rounded-full bg-primary hover:opacity-95 px-4 py-2.5 text-xs font-semibold text-primary-foreground transition shadow-[0_8px_22px_-6px_hsl(var(--primary)/0.65)] disabled:opacity-50"
          >
            {busyAction === "ingest"
              ? "Ingesting & Extracting Scenes..."
              : "Ingest & Detect Scenes"}
          </button>
        </form>

        {/* Reference List & Live Progress */}
        <div className="lg:col-span-7 glass-surface p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bricolage text-base font-bold text-foreground">
              Reference Library ({references.length})
            </h2>
            {selectedRef ? (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busyAction === "analyze" || selectedRef.scene_count === 0}
                  onClick={() => void handleAnalyzeScenes()}
                  className="inline-flex items-center gap-1.5 rounded-full bg-primary/15 border border-primary/40 hover:bg-primary hover:text-primary-foreground px-3.5 py-1.5 text-xs font-semibold text-primary transition disabled:opacity-50"
                >
                  {busyAction === "analyze" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                  Analyze Scenes (AI Vision)
                </button>
                <button
                  type="button"
                  disabled={busyAction === "extract" || selectedRef.status !== "analyzed"}
                  onClick={() => void handleExtractSkills()}
                  className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 border border-emerald-500/40 hover:bg-emerald-500 hover:text-white px-3.5 py-1.5 text-xs font-semibold text-emerald-500 dark:text-emerald-300 transition disabled:opacity-50"
                >
                  <Layers className="h-3.5 w-3.5" />
                  Extract Skills
                </button>
              </div>
            ) : null}
          </div>

          {references.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-white/20 p-8 text-center text-xs text-muted-foreground">
              Upload a reference video on the left to extract scene cuts, keyframes, and
              creative production skills.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-64 overflow-y-auto pr-1">
              {references.map((ref) => {
                const active = selectedRef?.id === ref.id;
                return (
                  <div
                    key={ref.id}
                    onClick={() => setSelectedRef(ref)}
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
                        </div>
                      </div>
                      <button
                        type="button"
                        aria-label={`Delete reference ${ref.name}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          void studioApi.deleteReference(ref.id).then(() => {
                            setReferences((prev) => prev.filter((r) => r.id !== ref.id));
                            if (selectedRef?.id === ref.id) setSelectedRef(null);
                          });
                        }}
                        className="text-muted-foreground hover:text-rose-400 p-1"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[11px]">
                      <span className="capitalize text-primary font-medium">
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
              <div className="flex items-center justify-between font-medium text-foreground">
                <span>Worker Status: {selectedRef.detail}</span>
                <span className="text-primary">{selectedRef.progress_pct}%</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-black/10 dark:bg-white/10 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-primary to-amber-400 transition-all"
                  style={{ width: `${selectedRef.progress_pct}%` }}
                />
              </div>
            </div>
          ) : null}
        </div>
      </div>

      {/* Scene-by-Scene Breakdown & Keyframe Gallery */}
      {selectedRef && visibleScenes.length > 0 ? (
        <section className="glass-surface p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bricolage text-lg font-bold text-foreground flex items-center gap-2">
              <Film className="h-4 w-4 text-primary" />
              Scene Breakdown &amp; Keyframe Gallery ({visibleScenes.length} Scenes)
            </h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {visibleScenes.map((sc) => {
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
                        <div>
                          <strong className="text-foreground">Camera:</strong>{" "}
                          {String(obs.camera_angle || "")} ·{" "}
                          {String(obs.camera_movement || "")}
                        </div>
                        <div>
                          <strong className="text-foreground">Lighting:</strong>{" "}
                          {String(obs.lighting || "")}
                        </div>
                        <div>
                          <strong className="text-foreground">Motion / Rhythm:</strong>{" "}
                          {String(obs.editing_rhythm || "")}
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
                      <div className="text-[11px] text-muted-foreground">
                        Click &ldquo;Analyze Scenes (AI Vision)&rdquo; to extract camera,
                        lighting &amp; rhythm telemetry.
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Skill Library + Evidence Layers + Versioning + Comparison */}
      <section className="glass-surface p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="font-bricolage text-xl font-bold text-foreground">
              Reusable Skill Library ({skills.length})
            </h2>
            <p className="text-xs text-muted-foreground">
              Every skill separates Observed characteristics, Inferred principles, and Verified
              executable templates.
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
              <span>Skill Comparison ({comparison.skills.map((s) => s.name).join(" vs ")})</span>
              <button
                type="button"
                onClick={() => setComparison(null)}
                className="text-muted-foreground hover:text-foreground"
              >
                Close
              </button>
            </div>
            <div className="text-muted-foreground">
              <strong>Shared Techniques:</strong>{" "}
              {comparison.shared_techniques.join(" · ") || "None overlapping"}
            </div>
            <div className="text-muted-foreground">
              <strong>Director Combinations:</strong>{" "}
              {comparison.complementary_combinations.join(" | ")}
            </div>
          </div>
        ) : null}

        {editingSkill ? (
          <div className="glass-subtle p-4 space-y-3 border-primary/40 text-xs">
            <div className="font-semibold text-foreground">
              Edit Skill &ldquo;{editingSkill.name}&rdquo; (Creates Immutable Version v
              {editingSkill.version + 1})
            </div>
            <input
              type="text"
              value={editCameraText}
              onChange={(e) => setEditCameraText(e.target.value)}
              placeholder="Camera language..."
              className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            />
            <textarea
              value={editPromptsText}
              onChange={(e) => setEditPromptsText(e.target.value)}
              rows={3}
              placeholder="Reusable prompts (one per line)..."
              className="w-full rounded-xl border border-white/50 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            />
            <input
              type="text"
              value={editNote}
              onChange={(e) => setEditNote(e.target.value)}
              placeholder="Version change note..."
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
                onClick={() => void handleSaveSkillEdit()}
                className="rounded-full bg-primary px-4 py-1.5 font-semibold text-primary-foreground"
              >
                Save New Version
              </button>
            </div>
          </div>
        ) : null}

        {versionsForSkill ? (
          <div className="glass-subtle p-4 space-y-2 text-xs">
            <div className="flex items-center justify-between font-semibold text-foreground">
              <span>Skill Version History</span>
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
            return (
              <article
                key={sk.id}
                className="rounded-2xl border border-white/60 dark:border-white/10 bg-white/60 dark:bg-white/5 p-4 space-y-3 text-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        aria-label={`Select ${sk.name} for comparison`}
                        checked={isChecked}
                        onChange={() =>
                          setCompareIds((prev) =>
                            isChecked
                              ? prev.filter((id) => id !== sk.id)
                              : [...prev.slice(-3), sk.id]
                          )
                        }
                      />
                      <h3 className="font-bricolage text-sm font-bold text-foreground">
                        {sk.name}
                      </h3>
                      <span className="rounded-full bg-primary/15 text-primary px-2 py-0.5 text-[10px] font-semibold">
                        v{sk.version}
                      </span>
                    </div>
                    <p className="text-muted-foreground mt-1">{sk.description}</p>
                  </div>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold capitalize ${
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

                {/* 3-tier evidence separation */}
                <div className="space-y-1.5 text-[11px]">
                  {sk.observed_characteristics.length > 0 ? (
                    <div className="text-muted-foreground">
                      <span className="font-semibold text-cyan-500">Observed:</span>{" "}
                      {sk.observed_characteristics[0]}
                    </div>
                  ) : null}
                  {sk.inferred_techniques.length > 0 ? (
                    <div className="text-muted-foreground">
                      <span className="font-semibold text-amber-500">Inferred:</span>{" "}
                      {sk.inferred_techniques[0]}
                    </div>
                  ) : null}
                  {sk.verified_methods.length > 0 ? (
                    <div className="text-muted-foreground">
                      <span className="font-semibold text-emerald-500">Verified:</span>{" "}
                      {sk.verified_methods.join(" · ")}
                    </div>
                  ) : null}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-black/5 dark:border-white/10">
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => void handleApproveSkill(sk.id, "approved")}
                      className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 hover:bg-emerald-500 hover:text-white text-emerald-500 dark:text-emerald-300 px-2.5 py-1 text-[11px] font-medium transition"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleApproveSkill(sk.id, "rejected")}
                      className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 hover:bg-rose-500 hover:text-white text-rose-400 px-2.5 py-1 text-[11px] font-medium transition"
                    >
                      <XCircle className="h-3 w-3" />
                      Reject
                    </button>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setEditingSkill(sk);
                        setEditCameraText(sk.camera_language);
                        setEditPromptsText(sk.reusable_prompts.join("\n"));
                        setEditNote("");
                      }}
                      className="inline-flex items-center gap-1 rounded-full border border-white/40 dark:border-white/15 px-2.5 py-1 text-[11px] text-foreground hover:bg-white/10"
                    >
                      <Pencil className="h-3 w-3" />
                      Edit
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void studioApi
                          .listSkillVersions(sk.id)
                          .then(setVersionsForSkill)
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
    </div>
  );
}
