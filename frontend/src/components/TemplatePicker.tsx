"use client";

import { useEffect, useState } from "react";
import { Check, Clapperboard, Film, Sparkles } from "lucide-react";
import { studioApi } from "@/lib/api";
import type { VideoTemplate } from "@/types/studio";

export const ENGINE_LABEL: Record<VideoTemplate["engine"], string> = {
  ai_video: "AI animation",
  hybrid: "AI animation + motion graphics",
  motion_graphics: "Motion graphics",
};

function EngineIcon({ engine }: { engine: VideoTemplate["engine"] }) {
  if (engine === "motion_graphics") return <Sparkles className="h-3 w-3" />;
  if (engine === "hybrid") return <Clapperboard className="h-3 w-3" />;
  return <Film className="h-3 w-3" />;
}

interface TemplatePickerProps {
  value: string | null;
  onChange: (template: VideoTemplate | null) => void;
  /** Called once templates load, so a preselected id can resolve to its template. */
  onLoaded?: (templates: VideoTemplate[]) => void;
}

/** Choose the recipe a new video is produced with. */
export function TemplatePicker({ value, onChange, onLoaded }: TemplatePickerProps) {
  const [templates, setTemplates] = useState<VideoTemplate[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    studioApi
      .listVideoTemplates()
      .then((items) => {
        if (!active) return;
        setTemplates(items);
        onLoaded?.(items);
      })
      .catch(() => {
        if (active) setTemplates([]);
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
    // onLoaded is intentionally read once per mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!loaded) {
    return <div className="h-48 rounded-2xl border border-border bg-card/50 animate-pulse" />;
  }
  if (templates.length === 0) {
    return <p className="text-xs text-muted-foreground">Templates are unavailable right now.</p>;
  }

  return (
    <div
      role="radiogroup"
      aria-label="Video template"
      className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3"
    >
      <button
        type="button"
        role="radio"
        aria-checked={value === null}
        onClick={() => onChange(null)}
        className={`group text-left rounded-2xl border overflow-hidden transition ${
          value === null
            ? "border-[#fe6e58] ring-2 ring-[#fe6e58]/40"
            : "border-border hover:border-[#fe6e58]/50"
        } bg-card/70`}
      >
        <div className="relative h-20 bg-[conic-gradient(from_200deg_at_30%_40%,#ff8a5b,#e0426a,#6366f1,#0ea5e9,#ff8a5b)] opacity-90">
          <Sparkles className="absolute left-4 bottom-3 h-6 w-6 text-white drop-shadow" />
          {value === null ? (
            <span className="absolute top-3 right-3 h-6 w-6 rounded-full bg-white text-[#fe6e58] flex items-center justify-center animate-pop-in">
              <Check className="h-3.5 w-3.5" />
            </span>
          ) : null}
        </div>
        <div className="p-3.5">
          <div className="text-sm font-semibold text-foreground">Let the AI decide</div>
          <p className="mt-1 text-xs text-muted-foreground">
            The director picks the look and pacing that fit your topic.
          </p>
        </div>
      </button>
      {templates.map((t) => {
        const selected = value === t.id;
        return (
          <button
            key={t.id}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-label={t.name}
            onClick={() => onChange(t)}
            className={`group text-left rounded-2xl border overflow-hidden transition ${
              selected
                ? "border-[#fe6e58] ring-2 ring-[#fe6e58]/40"
                : "border-border hover:border-[#fe6e58]/50"
            } bg-card/70`}
          >
            <div
              className="relative h-20"
              style={{ background: `linear-gradient(135deg, ${t.accent}, ${t.accent}55 60%, transparent)` }}
            >
              <span className="absolute left-4 bottom-3 inline-flex items-center gap-1 rounded-full bg-black/45 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur">
                <EngineIcon engine={t.engine} />
                {ENGINE_LABEL[t.engine]}
              </span>
              {selected ? (
                <span className="absolute top-3 right-3 h-6 w-6 rounded-full bg-white text-[#fe6e58] flex items-center justify-center animate-pop-in">
                  <Check className="h-3.5 w-3.5" />
                </span>
              ) : null}
            </div>
            <div className="p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-foreground">{t.name}</span>
                <span className="text-[10px] text-muted-foreground">{t.category}</span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{t.tagline}</p>
              <p className="mt-2 text-[10.5px] text-muted-foreground">
                {t.default_format} · {t.default_seconds}s
              </p>
            </div>
          </button>
        );
      })}
    </div>
  );
}
