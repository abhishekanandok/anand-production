"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  AudioLines,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  Trash2,
  Volume2,
} from "lucide-react";
import { ApiClientError, resolveBackendUrl, studioApi } from "@/lib/api";
import { speakerBadgeColor } from "@/components/CharactersPanel";
import type { CharacterItem, DialogueItem } from "@/types/studio";

const EMOTIONS = [
  "neutral",
  "mysterious",
  "curious",
  "explaining",
  "excited",
  "dramatic",
  "humorous",
];

export function AudioDialoguePanel({ projectId }: { projectId: string }) {
  const [dialogues, setDialogues] = useState<DialogueItem[]>([]);
  const [characters, setCharacters] = useState<CharacterItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [newSectionId, setNewSectionId] = useState("intro");
  const [newSpeakerId, setNewSpeakerId] = useState("");
  const [newText, setNewText] = useState("");
  const [newEmotion, setNewEmotion] = useState("neutral");

  useEffect(() => {
    let active = true;
    Promise.all([
      studioApi.listDialogues(projectId),
      studioApi.listProjectCharacters(projectId),
    ])
      .then(([dRes, cRes]) => {
        if (!active) return;
        setDialogues(dRes.items);
        setCharacters(cRes.items);
        if (cRes.items[0]) setNewSpeakerId(cRes.items[0].id);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load dialogues.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId]);

  const handleConvertFromScript = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const [dRes, cRes] = await Promise.all([
        studioApi.convertScriptToDialogues(projectId),
        studioApi.listProjectCharacters(projectId),
      ]);
      setDialogues(dRes.items);
      setCharacters(cRes.items);
      if (cRes.items[0] && !newSpeakerId) setNewSpeakerId(cRes.items[0].id);
      setNotice(`Converted script into ${dRes.total} multi-speaker dialogue lines.`);
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to convert script into dialogues."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleAddDialogue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSpeakerId || !newText.trim()) {
      setError("Select a speaker and enter dialogue text.");
      return;
    }
    setWorking(true);
    setError(null);
    try {
      const created = await studioApi.createDialogue(projectId, {
        section_id: newSectionId.trim() || "intro",
        speaker_id: newSpeakerId,
        text: newText.trim(),
        emotion: newEmotion,
      });
      setDialogues((prev) => [...prev, created]);
      setNewText("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to add dialogue.");
    } finally {
      setWorking(false);
    }
  };

  const handleSaveDialogue = async (d: DialogueItem) => {
    setBusyId(d.id);
    setError(null);
    try {
      const updated = await studioApi.updateDialogue(d.id, {
        speaker_id: d.speaker_id,
        text: d.text,
        emotion: d.emotion,
        pause_after_ms: d.pause_after_ms,
      });
      setDialogues((prev) => prev.map((x) => (x.id === d.id ? updated : x)));
      setNotice("Dialogue updated.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to update dialogue."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleMove = async (index: number, delta: -1 | 1) => {
    const target = index + delta;
    if (target < 0 || target >= dialogues.length) return;
    const copy = [...dialogues];
    const [moved] = copy.splice(index, 1);
    copy.splice(target, 0, moved);
    setDialogues(copy);
    try {
      const res = await studioApi.reorderDialogues(
        projectId,
        copy.map((d) => d.id)
      );
      setDialogues(res.items);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Failed to reorder.");
    }
  };

  const handleGenerateSingle = async (dialogueId: string) => {
    setBusyId(dialogueId);
    setError(null);
    setNotice(null);
    try {
      const updated = await studioApi.generateDialogueAudio(dialogueId);
      setDialogues((prev) => prev.map((d) => (d.id === dialogueId ? updated : d)));
      setNotice("Dialogue audio generated.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Audio generation failed."
      );
      // Refresh list to reflect failed status
      const latest = await studioApi.listDialogues(projectId).catch(() => null);
      if (latest) setDialogues(latest.items);
    } finally {
      setBusyId(null);
    }
  };

  const handleGenerateAll = async () => {
    setWorking(true);
    setError(null);
    setNotice(null);
    try {
      const res = await studioApi.generateAllDialogueAudio(projectId);
      const latest = await studioApi.listDialogues(projectId);
      setDialogues(latest.items);
      setNotice(
        `Batch voice synthesis finished: ${res.succeeded} succeeded, ${res.failed} failed.`
      );
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Batch audio generation failed."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleDelete = async (dialogueId: string) => {
    try {
      await studioApi.deleteDialogue(dialogueId);
      setDialogues((prev) => prev.filter((d) => d.id !== dialogueId));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Delete failed.");
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {/* Control Header */}
      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <AudioLines className="h-4 w-4 text-indigo-400" />
            Multi-Speaker Dialogues &amp; Voice Audio
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Convert your script into character dialogues and generate per-line voiceovers
            independently.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={working}
            onClick={() => void handleConvertFromScript()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3.5 py-2 text-xs font-medium text-white"
          >
            <Sparkles className="h-3.5 w-3.5 text-indigo-400" />
            Convert Script to Dialogues
          </button>
          <button
            type="button"
            disabled={working || dialogues.length === 0}
            onClick={() => void handleGenerateAll()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-xs font-medium text-white"
          >
            <Volume2 className="h-3.5 w-3.5" />
            Generate Pending Audio
          </button>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5 flex items-center gap-2.5 text-sm text-rose-200"
        >
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {notice ? (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 px-4 py-3 text-xs text-emerald-200">
          {notice}
        </div>
      ) : null}

      {/* Add Manual Dialogue */}
      {characters.length > 0 ? (
        <form
          onSubmit={handleAddDialogue}
          className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 grid grid-cols-1 sm:grid-cols-6 gap-2"
        >
          <input
            type="text"
            value={newSectionId}
            onChange={(e) => setNewSectionId(e.target.value)}
            placeholder="Section ID"
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          />
          <select
            aria-label="New dialogue speaker"
            value={newSpeakerId}
            onChange={(e) => setNewSpeakerId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          >
            {characters.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            aria-label="New dialogue emotion"
            value={newEmotion}
            onChange={(e) => setNewEmotion(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          >
            {EMOTIONS.map((em) => (
              <option key={em} value={em}>
                {em}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={newText}
            onChange={(e) => setNewText(e.target.value)}
            placeholder="Enter dialogue line..."
            className="sm:col-span-2 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          />
          <button
            type="submit"
            disabled={working}
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-2 text-xs font-medium text-white"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Line
          </button>
        </form>
      ) : null}

      {/* Dialogue Timeline List */}
      {dialogues.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/60 p-10 text-center text-sm text-slate-400">
          No dialogues yet. Add characters or click{" "}
          <strong>Convert Script to Dialogues</strong> above.
        </div>
      ) : (
        <div className="space-y-3">
          {dialogues.map((d, index) => (
            <div
              key={d.id}
              className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-mono text-slate-500">#{index + 1}</span>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${speakerBadgeColor(
                      d.speaker_key
                    )}`}
                  >
                    {d.speaker_name}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
                    {d.section_id}
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {d.voice_provider || "unassigned"} · {d.voice_id || "—"}
                  </span>
                </div>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    aria-label="Move up"
                    onClick={() => void handleMove(index, -1)}
                    className="p-1 text-slate-400 hover:text-white"
                  >
                    <ArrowUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Move down"
                    onClick={() => void handleMove(index, 1)}
                    className="p-1 text-slate-400 hover:text-white"
                  >
                    <ArrowDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Save dialogue"
                    disabled={busyId === d.id}
                    onClick={() => void handleSaveDialogue(d)}
                    className="p-1 text-slate-400 hover:text-cyan-300"
                  >
                    <Save className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    aria-label="Delete dialogue"
                    onClick={() => void handleDelete(d.id)}
                    className="p-1 text-slate-400 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                {characters.length > 0 ? (
                  <select
                    value={d.speaker_id}
                    onChange={(e) => {
                      const val = e.target.value;
                      setDialogues((prev) =>
                        prev.map((x) =>
                          x.id === d.id ? { ...x, speaker_id: val } : x
                        )
                      );
                    }}
                    className="rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-xs text-white"
                  >
                    {characters.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                ) : null}

                <select
                  value={d.emotion}
                  onChange={(e) => {
                    const val = e.target.value;
                    setDialogues((prev) =>
                      prev.map((x) => (x.id === d.id ? { ...x, emotion: val } : x))
                    );
                  }}
                  className="rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-xs text-white"
                >
                  {EMOTIONS.map((em) => (
                    <option key={em} value={em}>
                      {em}
                    </option>
                  ))}
                </select>

                <input
                  type="number"
                  min={0}
                  max={5000}
                  value={d.pause_after_ms}
                  onChange={(e) => {
                    const val = Number(e.target.value);
                    setDialogues((prev) =>
                      prev.map((x) =>
                        x.id === d.id ? { ...x, pause_after_ms: val } : x
                      )
                    );
                  }}
                  className="rounded-lg border border-slate-700 bg-[#07090f] px-2.5 py-1.5 text-xs text-white"
                  title="Pause after dialogue (ms)"
                />

                <button
                  type="button"
                  disabled={busyId === d.id || working}
                  onClick={() => void handleGenerateSingle(d.id)}
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600/90 hover:bg-indigo-500 disabled:opacity-50 px-3 py-1.5 text-xs font-medium text-white"
                >
                  <RefreshCw
                    className={`h-3.5 w-3.5 ${busyId === d.id ? "animate-spin" : ""}`}
                  />
                  {d.audio_status === "completed" ? "Regenerate Audio" : "Generate Audio"}
                </button>
              </div>

              <textarea
                rows={2}
                value={d.text}
                onChange={(e) => {
                  const val = e.target.value;
                  setDialogues((prev) =>
                    prev.map((x) => (x.id === d.id ? { ...x, text: val } : x))
                  );
                }}
                className="w-full rounded-lg border border-slate-700 bg-[#07090f] p-2.5 text-sm text-slate-100"
              />

              {d.audio_status === "failed" && d.last_error ? (
                <div className="text-xs text-rose-300 bg-rose-950/30 border border-rose-500/30 rounded-lg px-3 py-1.5">
                  Audio failed: {d.last_error}
                </div>
              ) : null}

              {d.audio_url ? (
                <div className="flex items-center justify-between gap-3 pt-1">
                  <audio
                    controls
                    src={resolveBackendUrl(d.audio_url)}
                    className="h-8 flex-1"
                  />
                  <span className="text-[11px] text-slate-400">
                    {d.duration_seconds ? `${d.duration_seconds}s` : ""}
                  </span>
                </div>
              ) : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
