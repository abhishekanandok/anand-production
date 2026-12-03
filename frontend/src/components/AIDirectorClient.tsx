"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Loader2,
  Rocket,
  Sparkles,
  Wand2,
} from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { CreativeSkill, DirectorPlan } from "@/types/studio";

export function AIDirectorClient() {
  const router = useRouter();
  const [skills, setSkills] = useState<CreativeSkill[]>([]);
  const [selectedSkillIds, setSelectedSkillIds] = useState<string[]>([]);
  const [topic, setTopic] = useState("");
  const [targetAudience, setTargetAudience] = useState("Curious YouTube viewers");
  const [language, setLanguage] = useState("English");
  const [outputFormat, setOutputFormat] = useState("YouTube 16:9");
  const [durationSeconds, setDurationSeconds] = useState(75);
  const [extraNotes, setExtraNotes] = useState("");

  const [plan, setPlan] = useState<DirectorPlan | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    studioApi
      .listSkills()
      .then((res) => setSkills(res))
      .catch(() => setSkills([]));
  }, []);

  const handleGeneratePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim()) {
      setError("Enter a video topic or creative brief for the AI Director.");
      return;
    }
    setBusy("plan");
    setError(null);
    try {
      const created = await studioApi.generateDirectorPlan({
        topic: topic.trim(),
        target_audience: targetAudience,
        language,
        output_format: outputFormat,
        target_duration_seconds: durationSeconds,
        selected_skill_ids: selectedSkillIds,
        allow_multi_skill_combination: true,
        additional_instructions: extraNotes,
      });
      setPlan(created);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to generate Director Plan."
      );
    } finally {
      setBusy(null);
    }
  };

  const handleApprovePlan = async (startAutopilot: boolean) => {
    if (!plan) return;
    setBusy(startAutopilot ? "produce" : "approve");
    setError(null);
    try {
      const approved = await studioApi.approveDirectorPlan(plan.id, {
        approve: true,
        start_autopilot: startAutopilot,
      });
      setPlan(approved);
      if (startAutopilot) {
        router.push(`/projects/${approved.project_id}`);
      }
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to approve Director Plan."
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-8 animate-fade-in-up">
      <header className="glass-surface p-6">
        <div className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-[11px] font-medium text-primary mb-2">
          <Wand2 className="h-3.5 w-3.5" />
          Autonomous AI Director
        </div>
        <h1 className="font-bricolage text-3xl font-bold text-foreground">
          Direct Original Videos Using Learned Skills
        </h1>
        <p className="text-sm text-muted-foreground mt-1">
          Combine multiple learned creative skills, generate an original creative direction
          and scene routing plan (Remotion, Blender 3D, AI Image, Ken Burns), and launch
          autonomous production on your approval.
        </p>
      </header>

      {error ? (
        <div
          role="alert"
          className="glass-surface border-rose-500/45 bg-rose-500/10 p-4 text-sm text-rose-500 dark:text-rose-200"
        >
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <form
          onSubmit={(e) => void handleGeneratePlan(e)}
          className="lg:col-span-5 glass-surface p-6 space-y-4"
        >
          <h2 className="font-bricolage text-base font-bold text-foreground">
            Brief &amp; Skill Composition
          </h2>

          <textarea
            aria-label="Director Topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            rows={3}
            placeholder="Describe your video topic or startup film concept..."
            className="w-full rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          />

          <div className="grid grid-cols-2 gap-3 text-xs">
            <input
              type="text"
              aria-label="Target Audience"
              value={targetAudience}
              onChange={(e) => setTargetAudience(e.target.value)}
              placeholder="Target Audience"
              className="rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            />
            <select
              aria-label="Language"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            >
              <option value="English">English</option>
              <option value="Hinglish">Hinglish</option>
              <option value="Hindi">Hindi</option>
            </select>
            <select
              aria-label="Output Format"
              value={outputFormat}
              onChange={(e) => setOutputFormat(e.target.value)}
              className="rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            >
              <option value="YouTube 16:9">YouTube 16:9</option>
              <option value="Shorts 9:16">Shorts 9:16</option>
              <option value="Reels 9:16">Reels 9:16</option>
              <option value="Square 1:1">Square 1:1</option>
            </select>
            <input
              type="number"
              aria-label="Duration Seconds"
              value={durationSeconds}
              min={15}
              max={1800}
              onChange={(e) => setDurationSeconds(Number(e.target.value) || 60)}
              className="rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3 py-2 text-foreground"
            />
          </div>

          <div className="space-y-2">
            <div className="text-xs font-medium text-foreground">
              Select Skills to Combine ({selectedSkillIds.length} selected; empty = AI auto-match)
            </div>
            <div className="max-h-40 overflow-y-auto space-y-1.5 pr-1">
              {skills.length === 0 ? (
                <div className="text-[11px] text-muted-foreground">
                  No saved skills yet — AI Director will still synthesize original direction.
                </div>
              ) : (
                skills.map((sk) => {
                  const checked = selectedSkillIds.includes(sk.id);
                  return (
                    <label
                      key={sk.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-white/50 dark:border-white/10 bg-white/50 dark:bg-white/5 px-3 py-2 text-xs cursor-pointer"
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setSelectedSkillIds((prev) =>
                              checked
                                ? prev.filter((id) => id !== sk.id)
                                : [...prev, sk.id]
                            )
                          }
                        />
                        <span className="truncate font-medium text-foreground">
                          {sk.name} (v{sk.version})
                        </span>
                      </span>
                      <span className="text-[10px] capitalize text-primary">
                        {sk.validation_status}
                      </span>
                    </label>
                  );
                })
              )}
            </div>
          </div>

          <textarea
            aria-label="Additional Creative Notes"
            value={extraNotes}
            onChange={(e) => setExtraNotes(e.target.value)}
            rows={2}
            placeholder="Optional brand colors, constraints, or tone..."
            className="w-full rounded-xl border border-white/60 dark:border-white/10 bg-white/70 dark:bg-black/25 px-3.5 py-2 text-xs text-foreground"
          />

          <button
            type="submit"
            disabled={busy === "plan"}
            className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-primary hover:opacity-95 px-4 py-2.5 text-xs font-semibold text-primary-foreground transition shadow-[0_8px_22px_-6px_hsl(var(--primary)/0.65)] disabled:opacity-50"
          >
            {busy === "plan" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            Generate Creative Direction &amp; Plan
          </button>
        </form>

        {/* Director Plan Review & Approval */}
        <div className="lg:col-span-7 glass-surface p-6 space-y-4">
          {!plan ? (
            <div className="h-full min-h-[260px] flex flex-col items-center justify-center text-center text-xs text-muted-foreground">
              <Wand2 className="h-8 w-8 text-primary mb-2" />
              Enter a topic and generate a Director Plan to review scenes, production engines,
              and combined skills before autonomous rendering begins.
            </div>
          ) : (
            <div className="space-y-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-bricolage text-lg font-bold text-foreground">
                    {plan.script_title}
                  </h2>
                  <div className="text-[11px] text-primary capitalize">
                    Status: {plan.status.replaceAll("_", " ")} ·{" "}
                    {plan.selected_skills.map((s) => `${s.name} v${s.version}`).join(", ") ||
                      "Original Direction"}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() => void handleApprovePlan(false)}
                    className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-1.5 font-semibold text-emerald-500 dark:text-emerald-300"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Approve Plan
                  </button>
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() => void handleApprovePlan(true)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-primary px-4 py-1.5 font-semibold text-primary-foreground shadow-md shadow-primary/30"
                  >
                    <Rocket className="h-3.5 w-3.5" />
                    Approve &amp; Produce Video
                  </button>
                </div>
              </div>

              <div className="glass-subtle p-4 space-y-1.5">
                <div>
                  <strong className="text-foreground">Creative Direction:</strong>{" "}
                  <span className="text-muted-foreground">{plan.creative_direction}</span>
                </div>
                <div>
                  <strong className="text-foreground">Hook:</strong>{" "}
                  <span className="text-muted-foreground">{plan.script_hook}</span>
                </div>
                <div>
                  <strong className="text-foreground">Audio &amp; Visual Language:</strong>{" "}
                  <span className="text-muted-foreground">
                    {plan.visual_language} · {plan.audio_and_music_direction}
                  </span>
                </div>
              </div>

              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {plan.scenes.map((sc) => (
                  <div
                    key={sc.order_index}
                    className="rounded-xl border border-white/50 dark:border-white/10 bg-white/55 dark:bg-white/5 p-3 space-y-1"
                  >
                    <div className="flex items-center justify-between font-semibold text-foreground">
                      <span>
                        Scene {sc.order_index}: {sc.title} ({sc.duration_seconds}s)
                      </span>
                      <span className="rounded-full bg-primary/15 text-primary px-2.5 py-0.5 text-[10px]">
                        {sc.production_engine} · {sc.camera_movement}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted-foreground">{sc.visual_prompt}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
