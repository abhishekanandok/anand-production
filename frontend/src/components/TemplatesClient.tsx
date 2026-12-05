"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { BookOpen, Wand2 } from "lucide-react";
import { ApiClientError, formatDuration, studioApi } from "@/lib/api";
import { ENGINE_LABEL } from "@/components/TemplatePicker";
import { StudioMemoryPanel } from "@/components/StudioMemoryPanel";
import type { VideoTemplate } from "@/types/studio";

/** Template gallery: pick the recipe for a new video. */
export function TemplatesClient() {
  const [templates, setTemplates] = useState<VideoTemplate[]>([]);
  const [category, setCategory] = useState("All");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .listVideoTemplates()
      .then((items) => active && setTemplates(items))
      .catch((err) => {
        if (active) setError(err instanceof ApiClientError ? err.message : "Could not load templates.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const categories = useMemo(
    () => ["All", ...Array.from(new Set(templates.map((t) => t.category)))],
    [templates]
  );
  const shown = category === "All" ? templates : templates.filter((t) => t.category === category);

  return (
    <div className="space-y-8 animate-fade-in-up">
      <header className="glass-surface p-6 space-y-3">
        <h1 className="font-bricolage text-3xl font-bold text-foreground">Templates</h1>
        <p className="text-sm text-muted-foreground max-w-3xl">
          Each template is a complete production recipe: a visual style, how every shot is made
          (AI animation, code-animated motion graphics, or both) and professional motion-design
          craft skills that guide the script, shot plan and animation.
        </p>
        <div className="flex flex-wrap gap-2">
          {categories.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setCategory(c)}
              className={`rounded-full border px-3 py-1 text-xs transition ${
                category === c
                  ? "border-primary bg-primary/15 text-foreground font-semibold"
                  : "border-border text-muted-foreground hover:text-foreground"
              }`}
            >
              {c}
            </button>
          ))}
        </div>
      </header>

      {error ? (
        <div role="alert" className="glass-surface border-rose-500/45 bg-rose-500/10 p-4 text-sm text-rose-500">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-56 glass-surface animate-pulse" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {shown.map((t) => (
            <article key={t.id} className="glass-surface p-5 flex flex-col gap-3">
              <div className="h-1.5 rounded-full" style={{ backgroundColor: t.accent }} />
              <div>
                <div className="flex items-start justify-between gap-2">
                  <h2 className="font-bricolage text-base font-bold text-foreground">{t.name}</h2>
                  <span className="shrink-0 rounded-full bg-muted/70 px-2 py-0.5 text-[10px] text-muted-foreground">
                    {t.category}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-1">{t.description}</p>
              </div>
              <dl className="space-y-1.5 text-[11px]">
                <div>
                  <dt className="inline font-semibold text-foreground">Engine: </dt>
                  <dd className="inline text-muted-foreground">{ENGINE_LABEL[t.engine]}</dd>
                </div>
                <div>
                  <dt className="inline font-semibold text-foreground">Shots: </dt>
                  <dd className="inline text-muted-foreground">{t.shot_mix}</dd>
                </div>
                {t.motion_graphics_kinds.length > 0 ? (
                  <div>
                    <dt className="inline font-semibold text-foreground">Motion graphics: </dt>
                    <dd className="inline text-muted-foreground">{t.motion_graphics_kinds.join(", ")}</dd>
                  </div>
                ) : null}
                <div>
                  <dt className="inline font-semibold text-foreground">Defaults: </dt>
                  <dd className="inline text-muted-foreground">
                    {t.default_format} · {formatDuration(t.default_seconds)}
                  </dd>
                </div>
              </dl>
              <div className="flex flex-wrap gap-1">
                {t.craft_skills.map((sk) => (
                  <span
                    key={sk.id}
                    title={sk.description}
                    className="inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-[10px] text-muted-foreground"
                  >
                    <BookOpen className="h-2.5 w-2.5" />
                    {sk.name}
                  </span>
                ))}
              </div>
              {t.example_topics.length > 0 ? (
                <p className="text-[11px] text-muted-foreground italic">
                  e.g. &ldquo;{t.example_topics[0]}&rdquo;
                </p>
              ) : null}
              <Link
                href={`/projects/new?template=${encodeURIComponent(t.id)}`}
                className="mt-auto inline-flex items-center justify-center gap-1.5 rounded-full bg-primary px-4 py-2 text-xs font-semibold text-primary-foreground"
              >
                <Wand2 className="h-3.5 w-3.5" />
                Use this template
              </Link>
            </article>
          ))}
        </div>
      )}

      <StudioMemoryPanel />
    </div>
  );
}
