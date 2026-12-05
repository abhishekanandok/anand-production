"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Clock,
  Film,
  Globe2,
  Loader2,
  Sparkles,
} from "lucide-react";
import { ApiClientError, formatDuration, studioApi } from "@/lib/api";
import { ENGINE_LABEL, TemplatePicker } from "@/components/TemplatePicker";
import { FormatIcon, primaryButton, secondaryButton } from "@/components/StudioUI";
import {
  LANGUAGES,
  OUTPUT_FORMATS,
  type OutputFormat,
  type ProjectLanguage,
  type VideoTemplate,
} from "@/types/studio";

const STEPS = [
  { id: 0, label: "Details", hint: "Title and description" },
  { id: 1, label: "Template", hint: "Look and pacing" },
  { id: 2, label: "Configuration", hint: "Format, length, language" },
] as const;

const LENGTHS = [30, 45, 60, 90, 120, 180, 300];

const FORMAT_HINT: Record<OutputFormat, string> = {
  "YouTube 16:9": "Landscape · 1920×1080",
  "Shorts 9:16": "Vertical · YouTube Shorts",
  "Reels 9:16": "Vertical · Instagram Reels",
  "Square 1:1": "Square · feeds",
};

/** Rough production plan for the summary panel (~4 s per shot, shots run in parallel). */
function estimate(seconds: number) {
  const shots = Math.max(3, Math.round(seconds / 4));
  const minutes = Math.round(4 + shots * 0.35 + seconds / 30);
  return { shots, minutes };
}

export function NewProjectForm({ initialTemplateId }: { initialTemplateId?: string } = {}) {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [template, setTemplate] = useState<VideoTemplate | null>(null);
  const [templateId, setTemplateId] = useState<string | null>(initialTemplateId ?? null);
  const [format, setFormat] = useState<OutputFormat>("Shorts 9:16");
  const [seconds, setSeconds] = useState(60);
  const [language, setLanguage] = useState<ProjectLanguage>("Hinglish");
  const [autoStart, setAutoStart] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const applyTemplate = (t: VideoTemplate | null) => {
    setTemplate(t);
    setTemplateId(t?.id ?? null);
    if (!t) return;
    setFormat(t.default_format);
    setSeconds(t.default_seconds);
  };

  // A template chosen elsewhere (?template=…) applies its defaults immediately.
  useEffect(() => {
    if (!initialTemplateId) return;
    let active = true;
    studioApi
      .getVideoTemplate(initialTemplateId)
      .then((t) => {
        if (!active) return;
        setTemplate(t);
        setFormat(t.default_format);
        setSeconds(t.default_seconds);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [initialTemplateId]);

  const validateDetails = (): boolean => {
    if (title.trim().length < 2) {
      setError("Give the video a title (at least 2 characters).");
      setStep(0);
      return false;
    }
    return true;
  };

  const next = () => {
    setError(null);
    if (step === 0 && !validateDetails()) return;
    setStep((s) => Math.min(2, s + 1));
  };

  const submit = async () => {
    setError(null);
    if (!validateDetails()) return;
    setSubmitting(true);
    try {
      const created = await studioApi.createProject({
        title: title.trim(),
        topic: title.trim(),
        additional_instructions: description.trim() || undefined,
        template_id: templateId ?? undefined,
        output_format: format,
        target_duration_seconds: seconds,
        language,
        autonomous_mode: true,
      });
      if (autoStart) {
        await studioApi
          .startProjectAutopilot(created.id, { youtube_trend_strategy: true, override_budget: true })
          .catch(() => undefined); // the editor offers "Produce video" if this fails
      }
      router.push(`/projects/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not create the video.");
      setSubmitting(false);
    }
  };

  const plan = estimate(seconds);
  const lengths = LENGTHS.includes(seconds) ? LENGTHS : [...LENGTHS, seconds].sort((a, b) => a - b);

  return (
    <div className="space-y-6 animate-fade-in-up">
      <div>
        <Link
          href="/projects"
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Videos
        </Link>
        <h1 className="mt-2 font-bricolage text-3xl font-bold tracking-tight text-foreground">New video</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Three quick steps. Everything else (research, script, cast, voices, shots, music and the
          edit) is produced automatically.
        </p>
      </div>

      {/* Stepper */}
      <ol className="grid grid-cols-3 gap-2" aria-label="Steps">
        {STEPS.map((s) => {
          const done = step > s.id;
          const current = step === s.id;
          return (
            <li key={s.id}>
              <button
                type="button"
                onClick={() => (s.id < step || (s.id > step && validateDetails()) ? setStep(s.id) : undefined)}
                aria-current={current ? "step" : undefined}
                className={`w-full text-left rounded-xl border px-3 py-2.5 transition ${
                  current
                    ? "border-[#fe6e58] bg-[#fe6e58]/10"
                    : done
                      ? "border-border bg-card/70 hover:border-[#fe6e58]/40"
                      : "border-border bg-card/40 hover:border-[#fe6e58]/30"
                }`}
              >
                <div className="flex items-center gap-2">
                  <span
                    className={`h-6 w-6 shrink-0 rounded-full flex items-center justify-center text-[11px] font-bold transition ${
                      done
                        ? "bg-emerald-500 text-white"
                        : current
                          ? "bg-[#fe6e58] text-white"
                          : "bg-muted text-muted-foreground"
                    }`}
                  >
                    {done ? <Check className="h-3.5 w-3.5" /> : s.id + 1}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold text-foreground">{s.label}</span>
                    <span className="hidden sm:block text-[11px] text-muted-foreground truncate">{s.hint}</span>
                  </span>
                </div>
              </button>
            </li>
          );
        })}
      </ol>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 flex items-center gap-2.5 text-sm text-rose-500 dark:text-rose-200"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-6 items-start">
        <section className="rounded-2xl border border-border bg-card/70 p-5 sm:p-6 min-h-[360px]">
          {step === 0 ? (
            <div key="details" className="space-y-5 animate-slide-in">
              <div>
                <label htmlFor="video-title" className="block text-sm font-semibold text-foreground">
                  Video title
                </label>
                <input
                  id="video-title"
                  type="text"
                  autoFocus
                  value={title}
                  maxLength={140}
                  onChange={(e) => setTitle(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      next();
                    }
                  }}
                  placeholder="e.g. Why do cats always land on their feet?"
                  className="mt-2 w-full h-12 rounded-xl border border-border bg-background/60 px-4 text-base text-foreground placeholder:text-muted-foreground focus:border-[#fe6e58] focus:outline-none focus:ring-2 focus:ring-[#fe6e58]/20"
                />
                <p className="mt-1.5 text-[11px] text-muted-foreground">
                  The title is also the topic the studio researches.
                </p>
              </div>
              <div>
                <label htmlFor="video-description" className="block text-sm font-semibold text-foreground">
                  Description <span className="font-normal text-muted-foreground">(optional)</span>
                </label>
                <textarea
                  id="video-description"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={6}
                  placeholder="What should the video cover? Key points, the story, who it is for, tone, a call to action…"
                  className="mt-2 w-full rounded-xl border border-border bg-background/60 px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-[#fe6e58] focus:outline-none focus:ring-2 focus:ring-[#fe6e58]/20 resize-y"
                />
                <p className="mt-1.5 text-[11px] text-muted-foreground">
                  The more specific you are, the closer the script follows your idea.
                </p>
              </div>
            </div>
          ) : step === 1 ? (
            <div key="template" className="space-y-4 animate-slide-in">
              <div>
                <h2 className="text-sm font-semibold text-foreground">Choose a template</h2>
                <p className="text-xs text-muted-foreground mt-0.5">
                  A template sets the visual style, the shot mix and sensible format defaults.
                </p>
              </div>
              <TemplatePicker
                value={templateId}
                onChange={applyTemplate}
                onLoaded={(items) => {
                  const pre = items.find((t) => t.id === initialTemplateId);
                  if (pre) applyTemplate(pre);
                }}
              />
            </div>
          ) : (
            <div key="config" className="space-y-6 animate-slide-in">
              <fieldset>
                <legend className="text-sm font-semibold text-foreground">Format</legend>
                <div className="mt-2 grid grid-cols-2 sm:grid-cols-4 gap-2" role="radiogroup" aria-label="Format">
                  {OUTPUT_FORMATS.map((f) => (
                    <button
                      key={f}
                      type="button"
                      role="radio"
                      aria-checked={format === f}
                      onClick={() => setFormat(f)}
                      className={`rounded-xl border p-3 text-left transition ${
                        format === f
                          ? "border-[#fe6e58] bg-[#fe6e58]/10"
                          : "border-border hover:border-[#fe6e58]/40"
                      }`}
                    >
                      <FormatIcon format={f} className={`h-5 w-5 ${format === f ? "text-[#fe6e58]" : "text-muted-foreground"}`} />
                      <div className="mt-2 text-xs font-semibold text-foreground">{f}</div>
                      <div className="text-[10.5px] text-muted-foreground">{FORMAT_HINT[f]}</div>
                    </button>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend className="text-sm font-semibold text-foreground">Length</legend>
                <div className="mt-2 flex flex-wrap gap-2" role="radiogroup" aria-label="Length">
                  {lengths.map((sec) => (
                    <button
                      key={sec}
                      type="button"
                      role="radio"
                      aria-checked={seconds === sec}
                      onClick={() => setSeconds(sec)}
                      className={`h-9 rounded-full border px-4 text-xs transition ${
                        seconds === sec
                          ? "border-[#fe6e58] bg-[#fe6e58]/12 text-foreground font-semibold"
                          : "border-border text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      {formatDuration(sec)}
                    </button>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend className="text-sm font-semibold text-foreground">Language</legend>
                <div className="mt-2 flex flex-wrap gap-2" role="radiogroup" aria-label="Language">
                  {LANGUAGES.map((l) => (
                    <button
                      key={l}
                      type="button"
                      role="radio"
                      aria-checked={language === l}
                      onClick={() => setLanguage(l)}
                      className={`h-9 rounded-full border px-4 text-xs transition ${
                        language === l
                          ? "border-[#fe6e58] bg-[#fe6e58]/12 text-foreground font-semibold"
                          : "border-border text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      {l}
                    </button>
                  ))}
                </div>
              </fieldset>
              <label className="flex items-start gap-3 rounded-xl border border-border p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoStart}
                  onChange={(e) => setAutoStart(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-[#fe6e58]"
                />
                <span>
                  <span className="block text-sm font-medium text-foreground">Start production right away</span>
                  <span className="block text-[11px] text-muted-foreground">
                    Opens the editor and starts producing. Turn off to review first and press Produce later.
                  </span>
                </span>
              </label>
            </div>
          )}

          <div className="mt-6 pt-5 border-t border-border flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => {
                setError(null);
                setStep((s) => Math.max(0, s - 1));
              }}
              disabled={step === 0 || submitting}
              className={secondaryButton}
            >
              <ArrowLeft className="h-4 w-4" /> Back
            </button>
            {step < 2 ? (
              <button type="button" onClick={next} className={primaryButton}>
                Continue <ArrowRight className="h-4 w-4" />
              </button>
            ) : (
              <button type="button" onClick={() => void submit()} disabled={submitting} className={primaryButton}>
                {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {submitting ? "Creating…" : autoStart ? "Create & produce" : "Create video"}
              </button>
            )}
          </div>
        </section>

        {/* Summary */}
        <aside className="rounded-2xl border border-border bg-card/70 p-5 space-y-4 lg:sticky lg:top-6" aria-label="Summary">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">Summary</p>
            <p className="mt-2 font-bricolage text-lg font-semibold text-foreground leading-snug">
              {title.trim() || "Untitled video"}
            </p>
            {description.trim() ? (
              <p className="mt-1 text-xs text-muted-foreground line-clamp-3">{description.trim()}</p>
            ) : null}
          </div>
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><Film className="h-3.5 w-3.5" /> Template</dt>
              <dd className="text-foreground font-medium text-right">
                {template ? `${template.name}` : templateId ? templateId : "AI decides"}
              </dd>
            </div>
            {template ? (
              <div className="flex justify-between gap-3">
                <dt className="text-muted-foreground pl-5">Engine</dt>
                <dd className="text-foreground text-right">{ENGINE_LABEL[template.engine]}</dd>
              </div>
            ) : null}
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><FormatIcon format={format} /> Format</dt>
              <dd className="text-foreground font-medium">{format}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><Clock className="h-3.5 w-3.5" /> Length</dt>
              <dd className="text-foreground font-medium">{formatDuration(seconds)}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><Globe2 className="h-3.5 w-3.5" /> Language</dt>
              <dd className="text-foreground font-medium">{language}</dd>
            </div>
          </dl>
          <div className="rounded-xl bg-foreground/[0.04] border border-border p-3 text-xs space-y-1">
            <div className="flex justify-between"><span className="text-muted-foreground">Shots (approx.)</span><span className="text-foreground font-semibold tabular-nums">~{plan.shots}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">Production time</span><span className="text-foreground font-semibold tabular-nums">~{plan.minutes} min</span></div>
            <p className="pt-1 text-[10.5px] text-muted-foreground">
              Shots are animated in parallel; the editor shows live progress, cost and ETA.
            </p>
          </div>
        </aside>
      </div>
    </div>
  );
}
