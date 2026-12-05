"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Clock,
  Film,
  Globe2,
  ImagePlus,
  Link2,
  Loader2,
  Mic2,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { ApiClientError, formatDuration, studioApi } from "@/lib/api";
import { ENGINE_LABEL, TemplatePicker } from "@/components/TemplatePicker";
import { FormatIcon, primaryButton, secondaryButton } from "@/components/StudioUI";
import {
  LANGUAGES,
  OUTPUT_FORMATS,
  type LiveWebMode,
  type OutputFormat,
  type ProjectLanguage,
  type VideoTemplate,
  type VoiceClone,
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

const MAX_IMAGES = 6;
const MAX_IMAGE_MB = 12;
const MAX_WEBSITES = 5;
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];

interface PendingImage {
  file: File;
  preview: string;
}

/** Accepts "example.com/page" or a full http(s) URL; returns a normalised URL or null. */
function normaliseWebsite(raw: string): string | null {
  const text = raw.trim();
  if (!text) return null;
  const withScheme = /^https?:\/\//i.test(text) ? text : `https://${text}`;
  try {
    const u = new URL(withScheme);
    if (!["http:", "https:"].includes(u.protocol) || !u.hostname.includes(".")) return null;
    return u.toString();
  } catch {
    return null;
  }
}

/** Rough production plan for the summary panel (~4 s per shot, shots run in parallel). */
function estimate(seconds: number) {
  const shots = Math.max(3, Math.round(seconds / 4));
  const minutes = Math.round(4 + shots * 0.35 + seconds / 30);
  return { shots, minutes };
}


const LIVE_WEB_OPTIONS: { value: LiveWebMode; label: string; hint: string }[] = [
  { value: "auto", label: "Auto", hint: "Searches the web only when your topic is about current events (today, news, markets, this year)." },
  { value: "always", label: "Always", hint: "Always checks the live web first, so every fact is current as of today." },
  { value: "off", label: "Off", hint: "Uses research only; nothing about today's news." },
];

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
  const [faceless, setFaceless] = useState(true);
  const [reviewPlan, setReviewPlan] = useState(true);
  const [liveWeb, setLiveWeb] = useState<LiveWebMode>("auto");
  const [clones, setClones] = useState<VoiceClone[]>([]);
  const [cloneId, setCloneId] = useState<string>("");

  useEffect(() => {
    let active = true;
    studioApi
      .listVoiceClones()
      .then((c) => {
        if (active && c.configured) setClones(c.voices);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  const [websites, setWebsites] = useState<string[]>([]);
  const [websiteDraft, setWebsiteDraft] = useState("");
  const [images, setImages] = useState<PendingImage[]>([]);
  const [progressNote, setProgressNote] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement | null>(null);
  const previews = useRef<string[]>([]);

  // Free the image previews when the page closes.
  useEffect(() => () => previews.current.forEach((u) => URL.revokeObjectURL(u)), []);

  const addWebsite = () => {
    const url = normaliseWebsite(websiteDraft);
    if (!url) {
      setError("Enter a website address such as example.com or https://example.com/page.");
      return;
    }
    setError(null);
    setWebsites((w) => (w.includes(url) || w.length >= MAX_WEBSITES ? w : [...w, url]));
    setWebsiteDraft("");
  };

  const addImages = (files: FileList | null) => {
    if (!files) return;
    const accepted: PendingImage[] = [];
    const problems: string[] = [];
    for (const file of Array.from(files)) {
      if (images.length + accepted.length >= MAX_IMAGES) {
        problems.push(`Only ${MAX_IMAGES} images per video.`);
        break;
      }
      if (!IMAGE_TYPES.includes(file.type)) {
        problems.push(`${file.name}: use PNG, JPEG or WEBP.`);
        continue;
      }
      if (file.size > MAX_IMAGE_MB * 1024 * 1024) {
        problems.push(`${file.name}: larger than ${MAX_IMAGE_MB} MB.`);
        continue;
      }
      const preview = URL.createObjectURL(file);
      previews.current.push(preview);
      accepted.push({ file, preview });
    }
    setImages((cur) => [...cur, ...accepted]);
    setError(problems.length ? problems.join(" ") : null);
  };

  const removeImage = (i: number) =>
    setImages((cur) => {
      URL.revokeObjectURL(cur[i].preview);
      return cur.filter((_, j) => j !== i);
    });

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
        faceless,
        reference_urls: websites,
        review_storyboard: reviewPlan,
        live_web: liveWeb,
        voice_clone_id: cloneId || undefined,
      });
      let failedUploads = 0;
      for (const [i, img] of images.entries()) {
        setProgressNote(`Uploading reference image ${i + 1} of ${images.length}…`);
        await studioApi.uploadReferenceImage(created.id, img.file).catch(() => {
          failedUploads += 1;
        });
      }
      if (failedUploads) {
        setProgressNote(`${failedUploads} image(s) could not be uploaded; continuing without them.`);
      }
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
                  The more specific you are, the closer the script follows your idea. If you write
                  the exact voice-over lines and on-screen text, they are used word for word.
                </p>
              </div>

              <div>
                <span className="block text-sm font-semibold text-foreground">
                  Reference images <span className="font-normal text-muted-foreground">(optional, up to {MAX_IMAGES})</span>
                </span>
                <p className="mt-0.5 text-[11px] text-muted-foreground">
                  Your product, logo, mascot, a place, or a look to copy. The studio studies them and
                  keeps every frame on-brief. Photos of people are described, never copied.
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {images.map((img, i) => (
                    <div key={img.preview} className="group relative h-20 w-20 overflow-hidden rounded-xl border border-border animate-pop-in">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={img.preview} alt={img.file.name} className="h-full w-full object-cover" />
                      <button
                        type="button"
                        onClick={() => removeImage(i)}
                        aria-label={`Remove ${img.file.name}`}
                        className="absolute top-1 right-1 h-6 w-6 rounded-full bg-black/70 text-white flex items-center justify-center opacity-0 group-hover:opacity-100 focus:opacity-100"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                  {images.length < MAX_IMAGES ? (
                    <button
                      type="button"
                      onClick={() => fileInput.current?.click()}
                      className="h-20 w-20 rounded-xl border border-dashed border-border text-muted-foreground hover:border-[#fe6e58]/60 hover:text-foreground flex flex-col items-center justify-center gap-1 text-[10.5px] transition"
                    >
                      <ImagePlus className="h-5 w-5" />
                      Add image
                    </button>
                  ) : null}
                  <input
                    ref={fileInput}
                    type="file"
                    accept={IMAGE_TYPES.join(",")}
                    multiple
                    aria-label="Reference images"
                    className="hidden"
                    onChange={(e) => {
                      addImages(e.target.files);
                      e.target.value = "";
                    }}
                  />
                </div>
              </div>

              <div>
                <label htmlFor="video-website" className="block text-sm font-semibold text-foreground">
                  Websites <span className="font-normal text-muted-foreground">(optional, up to {MAX_WEBSITES})</span>
                </label>
                <p className="mt-0.5 text-[11px] text-muted-foreground">
                  Your site, product page or an article. The studio reads it and uses the facts,
                  names and brand colours.
                </p>
                <div className="mt-2 flex gap-2">
                  <div className="relative flex-1">
                    <Link2 className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                    <input
                      id="video-website"
                      type="url"
                      inputMode="url"
                      value={websiteDraft}
                      onChange={(e) => setWebsiteDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          addWebsite();
                        }
                      }}
                      disabled={websites.length >= MAX_WEBSITES}
                      placeholder="yourbrand.com/product"
                      className="w-full h-10 rounded-xl border border-border bg-background/60 pl-9 pr-3 text-sm text-foreground placeholder:text-muted-foreground focus:border-[#fe6e58] focus:outline-none disabled:opacity-50"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={addWebsite}
                    disabled={!websiteDraft.trim() || websites.length >= MAX_WEBSITES}
                    className={secondaryButton}
                  >
                    Add
                  </button>
                </div>
                {websites.length ? (
                  <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Websites">
                    {websites.map((w) => (
                      <li key={w} className="inline-flex items-center gap-1.5 rounded-full border border-border bg-foreground/[0.04] pl-2.5 pr-1 h-7 text-xs text-foreground animate-pop-in">
                        <Globe2 className="h-3 w-3 text-[#fe6e58]" />
                        <span className="max-w-[260px] truncate">{w.replace(/^https?:\/\//, "")}</span>
                        <button
                          type="button"
                          aria-label={`Remove ${w}`}
                          onClick={() => setWebsites((cur) => cur.filter((x) => x !== w))}
                          className="h-5 w-5 rounded-full hover:bg-foreground/10 flex items-center justify-center"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : null}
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
                <legend className="text-sm font-semibold text-foreground">Presentation</legend>
                <div className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-2" role="radiogroup" aria-label="Presentation">
                  {[
                    {
                      value: true,
                      label: "Faceless narration",
                      badge: "Recommended",
                      hint: "An off-screen voice tells the story over visuals of the subject. Nobody talks on camera, so there is no lip-sync to get wrong.",
                      icon: <Mic2 className="h-5 w-5" />,
                    },
                    {
                      value: false,
                      label: "On-camera characters",
                      badge: null,
                      hint: "Characters appear and speak their lines on screen. Lip-sync is approximate.",
                      icon: <Users className="h-5 w-5" />,
                    },
                  ].map((opt) => (
                    <button
                      key={opt.label}
                      type="button"
                      role="radio"
                      aria-checked={faceless === opt.value}
                      onClick={() => setFaceless(opt.value)}
                      className={`rounded-xl border p-3 text-left transition ${
                        faceless === opt.value ? "border-[#fe6e58] bg-[#fe6e58]/10" : "border-border hover:border-[#fe6e58]/40"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={faceless === opt.value ? "text-[#fe6e58]" : "text-muted-foreground"}>{opt.icon}</span>
                        {opt.badge ? (
                          <span className="rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-500">{opt.badge}</span>
                        ) : null}
                      </div>
                      <div className="mt-2 text-xs font-semibold text-foreground">{opt.label}</div>
                      <div className="text-[10.5px] text-muted-foreground">{opt.hint}</div>
                    </button>
                  ))}
                </div>
              </fieldset>
              {clones.length > 0 ? (
                <fieldset>
                  <legend className="text-sm font-semibold text-foreground">Narrator voice</legend>
                  <select
                    value={cloneId}
                    onChange={(e) => setCloneId(e.target.value)}
                    aria-label="Narrator voice"
                    className="mt-2 w-full h-10 rounded-xl border border-border bg-background/60 px-3 text-sm text-foreground"
                  >
                    <option value="">AI picks a voice for each character</option>
                    {clones.map((c) => (
                      <option key={c.id} value={c.id}>
                        My cloned voice: {c.name}
                      </option>
                    ))}
                  </select>
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    A cloned voice narrates the whole video; other characters keep AI voices.
                  </p>
                </fieldset>
              ) : null}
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
              <fieldset>
                <legend className="mb-1.5 text-sm font-medium text-foreground">Live internet knowledge</legend>
                <p className="mb-2 text-[11px] text-muted-foreground">
                  Searches Google for today&apos;s news, papers, stats and trending meme formats, with dates and
                  sources. Facts used in a shot get a small source card on screen.
                </p>
                <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Live internet knowledge">
                  {LIVE_WEB_OPTIONS.map((opt) => (
                    <button
                      key={opt.value}
                      type="button"
                      role="radio"
                      aria-checked={liveWeb === opt.value}
                      title={opt.hint}
                      onClick={() => setLiveWeb(opt.value)}
                      className={`h-9 rounded-full border px-4 text-xs transition ${
                        liveWeb === opt.value
                          ? "border-[#fe6e58] bg-[#fe6e58]/12 text-foreground font-semibold"
                          : "border-border text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
                <p className="mt-1.5 text-[11px] text-muted-foreground">
                  {LIVE_WEB_OPTIONS.find((o) => o.value === liveWeb)?.hint}
                </p>
              </fieldset>
              <label className="flex items-start gap-3 rounded-xl border border-border p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={reviewPlan}
                  onChange={(e) => setReviewPlan(e.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-[#fe6e58]"
                />
                <span>
                  <span className="block text-sm font-medium text-foreground">Let me review the shot plan first</span>
                  <span className="block text-[11px] text-muted-foreground">
                    Production pauses after the script and shot plan so you can check the facts and lines
                    before animation starts. Recommended.
                  </span>
                </span>
              </label>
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
          {submitting && progressNote ? (
            <p className="mt-2 text-right text-[11px] text-muted-foreground" aria-live="polite">{progressNote}</p>
          ) : null}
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
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><Mic2 className="h-3.5 w-3.5" /> Presentation</dt>
              <dd className="text-foreground font-medium">{faceless ? "Faceless narration" : "On-camera characters"}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><Globe2 className="h-3.5 w-3.5" /> Live web</dt>
              <dd className="text-foreground font-medium">{LIVE_WEB_OPTIONS.find((o) => o.value === liveWeb)?.label}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-muted-foreground inline-flex items-center gap-1.5"><ImagePlus className="h-3.5 w-3.5" /> References</dt>
              <dd className="text-foreground font-medium text-right">
                {images.length || websites.length
                  ? `${images.length} image${images.length === 1 ? "" : "s"} · ${websites.length} site${websites.length === 1 ? "" : "s"}`
                  : "None"}
              </dd>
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
