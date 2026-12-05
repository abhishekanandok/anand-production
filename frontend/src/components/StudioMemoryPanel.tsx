"use client";

import { useEffect, useState } from "react";
import { Brain, Pin, Sparkles, Trash2 } from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { StudioLearning } from "@/types/studio";

/** Lessons the agents learned from quality reviews and creator feedback. */
export function StudioMemoryPanel() {
  const [learnings, setLearnings] = useState<StudioLearning[]>([]);
  const [newLesson, setNewLesson] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .listLearnings()
      .then((items) => active && setLearnings(items))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const fail = (err: unknown, fallback: string) =>
    setError(err instanceof ApiClientError ? err.message : fallback);

  const add = async () => {
    if (newLesson.trim().length < 8) return;
    try {
      const created = await studioApi.addLearning({ text: newLesson.trim() });
      setLearnings((prev) => [created, ...prev.filter((l) => l.id !== created.id)]);
      setNewLesson("");
    } catch (err) {
      fail(err, "Could not save lesson.");
    }
  };

  const togglePin = async (l: StudioLearning) => {
    try {
      const updated = await studioApi.pinLearning(l.id, !l.pinned);
      setLearnings((prev) =>
        prev
          .map((x) => (x.id === updated.id ? updated : x))
          .sort((a, b) => Number(b.pinned) - Number(a.pinned))
      );
    } catch (err) {
      fail(err, "Could not update lesson.");
    }
  };

  const remove = async (l: StudioLearning) => {
    try {
      await studioApi.deleteLearning(l.id);
      setLearnings((prev) => prev.filter((x) => x.id !== l.id));
    } catch (err) {
      fail(err, "Could not delete lesson.");
    }
  };

  return (
    <section className="glass-surface p-6 space-y-4" aria-label="Studio Memory">
      <div>
        <h2 className="font-bricolage text-xl font-bold text-foreground flex items-center gap-2">
          <Brain className="h-5 w-5 text-primary" />
          Studio Memory ({learnings.length})
        </h2>
        <p className="text-xs text-muted-foreground">
          Lessons learned from every video&apos;s quality review and your feedback. Pinned and
          recent lessons go into every new script, shot plan and image prompt.
        </p>
      </div>
      {error ? <p className="text-xs text-rose-500">{error}</p> : null}
      <div className="flex gap-2">
        <input
          type="text"
          aria-label="New lesson"
          value={newLesson}
          onChange={(e) => setNewLesson(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void add();
          }}
          placeholder="Teach a rule, e.g. 'Always show the subject in the first second'"
          className="flex-1 rounded-xl border border-border bg-card/70 px-3.5 py-2 text-xs text-foreground"
        />
        <button
          type="button"
          disabled={newLesson.trim().length < 8}
          onClick={() => void add()}
          className="inline-flex items-center gap-1 rounded-full bg-primary px-3.5 py-1.5 text-xs font-semibold text-primary-foreground disabled:opacity-50"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Teach
        </button>
      </div>
      {learnings.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          No lessons yet. They appear after each video&apos;s quality review or when you rate a
          finished video.
        </p>
      ) : (
        <ul className="space-y-2 max-h-80 overflow-y-auto pr-1">
          {learnings.map((l) => (
            <li
              key={l.id}
              className="flex items-start justify-between gap-3 rounded-xl border border-border bg-card/50 px-3 py-2 text-xs"
            >
              <div className="min-w-0">
                <p className="text-foreground">{l.text}</p>
                <p className="text-[10px] text-muted-foreground mt-0.5">
                  {l.source.replace(/_/g, " ")}
                  {l.score !== null && l.score !== undefined ? ` · score ${Math.round(l.score * 100)}%` : ""}
                </p>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                <button
                  type="button"
                  aria-label={l.pinned ? "Unpin lesson" : "Pin lesson"}
                  onClick={() => void togglePin(l)}
                  className={`p-1 ${l.pinned ? "text-amber-500" : "text-muted-foreground hover:text-foreground"}`}
                >
                  <Pin className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Delete lesson"
                  onClick={() => void remove(l)}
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
  );
}
