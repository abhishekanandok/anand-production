"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { AlertCircle, ArrowLeft, Sparkles } from "lucide-react";
import Link from "next/link";
import { ApiClientError, studioApi } from "@/lib/api";
import { TemplatePicker } from "@/components/TemplatePicker";
import {
  CATEGORIES,
  CONTENT_STYLES,
  DURATION_PRESETS,
  LANGUAGES,
  NARRATION_PREFERENCES,
  OUTPUT_FORMATS,
  PRODUCTION_MODES,
  type ContentStyle,
  type NarrationPreference,
  type OutputFormat,
  type ProductionMode,
  type ProjectCategory,
  type ProjectLanguage,
  type VideoTemplate,
} from "@/types/studio";

export function NewProjectForm({ initialTemplateId }: { initialTemplateId?: string } = {}) {
  const router = useRouter();
  const [topic, setTopic] = useState("");
  const [title, setTitle] = useState("");
  const [productionMode, setProductionMode] = useState<ProductionMode>("documentary");
  const [category, setCategory] = useState<ProjectCategory>("Science");
  const [language, setLanguage] = useState<ProjectLanguage>("Hinglish");
  const [durationPreset, setDurationPreset] = useState<string>("60");
  const [customSeconds, setCustomSeconds] = useState<string>("420");
  const [contentStyle, setContentStyle] = useState<ContentStyle>("Documentary");
  const [visualStyle, setVisualStyle] = useState("3D animation + cinematic AI video");
  const [narrationPreference, setNarrationPreference] =
    useState<NarrationPreference>("Multiple speakers");
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("Shorts 9:16");
  const [humorLevel, setHumorLevel] = useState("Moderate");
  const [memeUsageEnabled, setMemeUsageEnabled] = useState(true);
  const [autonomousMode, setAutonomousMode] = useState(true);
  const [additionalInstructions, setAdditionalInstructions] = useState("");
  const [targetAudience, setTargetAudience] = useState(
    "General Indian & global YouTube audience"
  );
  const [tone, setTone] = useState("Engaging & informative");
  const [maxBudgetUsd, setMaxBudgetUsd] = useState("");
  const [templateId, setTemplateId] = useState<string | null>(initialTemplateId ?? null);

  const applyTemplate = (t: VideoTemplate | null) => {
    setTemplateId(t?.id ?? null);
    if (!t) return;
    setOutputFormat(t.default_format);
    const preset = DURATION_PRESETS.find((d) => d.seconds === t.default_seconds);
    if (preset) {
      setDurationPreset(String(preset.seconds));
    } else {
      setDurationPreset("custom");
      setCustomSeconds(String(t.default_seconds));
    }
  };

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const resolvedDuration =
    durationPreset === "custom" ? Number(customSeconds) : Number(durationPreset);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (topic.trim().length < 2) {
      setError("Please enter a video topic (at least 2 characters).");
      return;
    }
    if (!Number.isFinite(resolvedDuration) || resolvedDuration < 15 || resolvedDuration > 7200) {
      setError("Target duration must be between 15 seconds and 7200 seconds (2 hours).");
      return;
    }

    setSubmitting(true);
    try {
      const parsedBudget = maxBudgetUsd.trim() ? Number(maxBudgetUsd) : undefined;
      const created = await studioApi.createProject({
        topic: topic.trim(),
        title: title.trim() || undefined,
        production_mode: productionMode,
        category,
        language,
        target_duration_seconds: Math.round(resolvedDuration),
        content_style: contentStyle,
        visual_style: visualStyle.trim() || "3D animation + cinematic AI video",
        narration_preference: narrationPreference,
        output_format: outputFormat,
        humor_level: humorLevel,
        meme_usage_enabled: memeUsageEnabled,
        autonomous_mode: autonomousMode,
        target_audience: targetAudience.trim() || undefined,
        tone: tone.trim() || undefined,
        additional_instructions: additionalInstructions.trim() || undefined,
        template_id: templateId ?? undefined,
        max_budget_usd:
          parsedBudget !== undefined && Number.isFinite(parsedBudget) ? parsedBudget : undefined,
      });
      router.push(`/projects/${created.id}`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError("Failed to create project.");
      }
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Dashboard
        </Link>
        <h1 className="text-2xl font-bold text-white mt-2">Create New Video Project</h1>
        <p className="text-sm text-slate-400 mt-1">
          Define your topic, language, storytelling format, and visual direction.
        </p>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5 flex items-center gap-2.5 text-sm text-rose-200"
        >
          <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-slate-800 bg-[#0d121d] p-6 space-y-6"
      >
        <div className="space-y-4">
          <div>
            <label htmlFor="topic" className="block text-sm font-medium text-slate-200">
              Topic or Paste Full Prompt <span className="text-rose-400">*</span>
            </label>
            <input
              id="topic"
              type="text"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder='e.g. "The Mystery of Black Holes" or paste your full film brief'
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="additionalInstructions"
              className="block text-sm font-medium text-slate-200"
            >
              Master Creative Prompt / Full Script &amp; Brand Brief{" "}
              <span className="text-xs text-slate-500">(optional, up to 30,000 chars)</span>
            </label>
            <textarea
              id="additionalInstructions"
              rows={4}
              value={additionalInstructions}
              onChange={(e) => setAdditionalInstructions(e.target.value)}
              placeholder="Paste scene-by-scene storyboard, brand colors, character voices, sound design, or strict guidelines here..."
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3.5 py-2.5 text-xs text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <span className="block text-sm font-medium text-slate-200 mb-1.5">
              Template{" "}
              <span className="text-xs text-slate-500">
                (style, how shots are made, and the motion-design craft to follow)
              </span>
            </span>
            <TemplatePicker
              value={templateId}
              onChange={applyTemplate}
              onLoaded={(items) => {
                const pre = items.find((t) => t.id === initialTemplateId);
                if (pre) applyTemplate(pre);
              }}
            />
          </div>

          <div>
            <label htmlFor="title" className="block text-sm font-medium text-slate-200">
              Project Title <span className="text-xs text-slate-500">(optional)</span>
            </label>
            <input
              id="title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Defaults to your topic if left blank"
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3.5 py-2.5 text-sm text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <span className="block text-sm font-medium text-slate-200 mb-1.5">
              Production Mode
            </span>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {PRODUCTION_MODES.map((m) => {
                const selected = productionMode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setProductionMode(m.id)}
                    className={`rounded-xl border p-3 text-left transition ${
                      selected
                        ? "border-indigo-500 bg-indigo-500/15 text-white"
                        : "border-slate-800 bg-[#07090f] text-slate-300 hover:border-slate-700"
                    }`}
                  >
                    <div className="text-xs font-semibold">{m.label}</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">{m.description}</div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="category" className="block text-sm font-medium text-slate-200">
              Category
            </label>
            <select
              id="category"
              value={category}
              onChange={(e) => setCategory(e.target.value as ProjectCategory)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="language" className="block text-sm font-medium text-slate-200">
              Language
            </label>
            <select
              id="language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as ProjectLanguage)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {LANGUAGES.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="duration" className="block text-sm font-medium text-slate-200">
              Target Duration
            </label>
            <select
              id="duration"
              value={durationPreset}
              onChange={(e) => setDurationPreset(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {DURATION_PRESETS.map((d) => (
                <option key={d.seconds} value={String(d.seconds)}>
                  {d.label}
                </option>
              ))}
              <option value="custom">Custom (seconds)</option>
            </select>
            {durationPreset === "custom" ? (
              <input
                aria-label="Custom duration seconds"
                type="number"
                min={15}
                max={7200}
                value={customSeconds}
                onChange={(e) => setCustomSeconds(e.target.value)}
                className="mt-2 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
              />
            ) : null}
          </div>

          <div>
            <label htmlFor="outputFormat" className="block text-sm font-medium text-slate-200">
              Output Format
            </label>
            <select
              id="outputFormat"
              value={outputFormat}
              onChange={(e) => setOutputFormat(e.target.value as OutputFormat)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {OUTPUT_FORMATS.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="contentStyle" className="block text-sm font-medium text-slate-200">
              Content Style
            </label>
            <select
              id="contentStyle"
              value={contentStyle}
              onChange={(e) => setContentStyle(e.target.value as ContentStyle)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {CONTENT_STYLES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="narration" className="block text-sm font-medium text-slate-200">
              Narration Preference
            </label>
            <select
              id="narration"
              value={narrationPreference}
              onChange={(e) =>
                setNarrationPreference(e.target.value as NarrationPreference)
              }
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            >
              {NARRATION_PREFERENCES.map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="visualStyle" className="block text-sm font-medium text-slate-200">
              Visual Style
            </label>
            <input
              id="visualStyle"
              type="text"
              value={visualStyle}
              onChange={(e) => setVisualStyle(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3.5 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="humorLevel" className="block text-sm font-medium text-slate-200">
              Humor &amp; Memes
            </label>
            <div className="mt-1.5 flex items-center gap-3">
              <select
                id="humorLevel"
                value={humorLevel}
                onChange={(e) => setHumorLevel(e.target.value)}
                className="flex-1 rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2.5 text-sm text-white focus:border-indigo-500 focus:outline-none"
              >
                <option value="None">None</option>
                <option value="Subtle">Subtle</option>
                <option value="Moderate">Moderate</option>
                <option value="High">High</option>
              </select>
              <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={memeUsageEnabled}
                  onChange={(e) => setMemeUsageEnabled(e.target.checked)}
                  className="rounded border-slate-600 bg-slate-900 text-indigo-500"
                />
                Memes enabled
              </label>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label htmlFor="targetAudience" className="block text-sm font-medium text-slate-200">
              Target Audience
            </label>
            <input
              id="targetAudience"
              type="text"
              value={targetAudience}
              onChange={(e) => setTargetAudience(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="tone" className="block text-sm font-medium text-slate-200">
              Tone
            </label>
            <input
              id="tone"
              type="text"
              value={tone}
              onChange={(e) => setTone(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="maxBudget" className="block text-sm font-medium text-slate-200">
              Max Budget (USD)
            </label>
            <input
              id="maxBudget"
              type="number"
              min={0}
              step="0.5"
              placeholder="Optional (e.g. 5.00)"
              value={maxBudgetUsd}
              onChange={(e) => setMaxBudgetUsd(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-4 flex items-start justify-between gap-4">
          <label className="flex items-start gap-3 text-xs text-slate-200 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={autonomousMode}
              onChange={(e) => setAutonomousMode(e.target.checked)}
              className="mt-0.5 rounded border-slate-600 bg-slate-900 text-indigo-500"
            />
            <span>
              <span className="block font-semibold text-white">
                YouTube-Trending Autonomous Autopilot (Recommended)
              </span>
              <span className="text-slate-400">
                No manual stage-by-stage approvals. AI automatically picks trending hooks,
                pacing, motion graphics/3D/Ken Burns visuals, subtitles, transitions, and
                renders your finished video end-to-end.
              </span>
            </span>
          </label>
        </div>

        <div className="pt-2 flex items-center justify-end gap-3 border-t border-slate-800">
          <Link
            href="/"
            className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:bg-slate-800 transition"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-60 px-5 py-2 text-sm font-medium text-white transition"
          >
            <Sparkles className="h-4 w-4" />
            {submitting
              ? "Creating..."
              : autonomousMode
                ? "Create Project (Auto-Produce)"
                : "Create Project"}
          </button>
        </div>
      </form>
    </div>
  );
}
