"use client";

import { useState } from "react";
import { Brain, Star } from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";

/** The creator rates a finished video; the lessons go into Studio Memory and the used styles. */
export function CreativeFeedbackCard({ projectId }: { projectId: string }) {
  const [rating, setRating] = useState(0);
  const [worked, setWorked] = useState("");
  const [improve, setImprove] = useState("");
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (rating < 1) {
      setError("Pick a rating first.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const res = await studioApi.submitCreativeFeedback(projectId, {
        rating,
        what_worked: worked.trim(),
        what_to_improve: improve.trim(),
      });
      setResult(
        `Learned ${res.stored_lessons.length} lesson(s)` +
          (res.updated_skill_ids.length
            ? ` and updated ${res.updated_skill_ids.length} style(s).`
            : ".") +
          " The next videos will apply them."
      );
      setWorked("");
      setImprove("");
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not save feedback.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section
      aria-label="Teach the studio"
      className="rounded-xl border border-slate-800 bg-[#0b0f18] p-4 space-y-3"
    >
      <h3 className="text-sm font-semibold text-white flex items-center gap-2">
        <Brain className="h-4 w-4 text-indigo-400" />
        Teach the studio
      </h3>
      <p className="text-xs text-slate-400">
        Your verdict becomes memory for every future video and for the styles this video used.
      </p>
      <div className="flex items-center gap-1" role="radiogroup" aria-label="Rating">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={rating === n}
            aria-label={`${n} star${n > 1 ? "s" : ""}`}
            onClick={() => setRating(n)}
            className="p-0.5"
          >
            <Star
              className={`h-5 w-5 ${n <= rating ? "fill-amber-400 text-amber-400" : "text-slate-600"}`}
            />
          </button>
        ))}
      </div>
      <textarea
        aria-label="What worked"
        value={worked}
        onChange={(e) => setWorked(e.target.value)}
        rows={2}
        placeholder="What worked? (kept as rules when you rate 4-5 stars)"
        className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white placeholder:text-slate-500"
      />
      <textarea
        aria-label="What to improve"
        value={improve}
        onChange={(e) => setImprove(e.target.value)}
        rows={2}
        placeholder="What should be better next time? One point per line."
        className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white placeholder:text-slate-500"
      />
      {error ? <p className="text-xs text-rose-400">{error}</p> : null}
      {result ? <p className="text-xs text-emerald-400">{result}</p> : null}
      <button
        type="button"
        disabled={saving}
        onClick={() => void submit()}
        className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3.5 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
      >
        {saving ? "Saving..." : "Save feedback"}
      </button>
    </section>
  );
}
