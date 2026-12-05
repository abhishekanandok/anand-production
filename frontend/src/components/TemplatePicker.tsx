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
    return <div className="h-28 rounded-xl border border-border animate-pulse" />;
  }
  if (templates.length === 0) {
    return <p className="text-xs text-muted-foreground">Templates are unavailable right now.</p>;
  }

  return (
    <div
      role="radiogroup"
      aria-label="Video template"
      className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 max-h-80 overflow-y-auto pr-1"
    >
      <button
        type="button"
        role="radio"
        aria-checked={value === null}
        onClick={() => onChange(null)}
        className={`text-left rounded-xl border px-3 py-2.5 transition ${
          value === null ? "border-[#fe6e58] bg-[#fe6e58]/10" : "border-border bg-card/60 hover:border-[#fe6e58]/40"
        }`}
      >
        <div className="text-xs font-semibold text-foreground">Let the AI decide</div>
        <p className="mt-1 text-[11px] text-muted-foreground">
          No template: the director picks a style for the topic.
        </p>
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
            className={`text-left rounded-xl border px-3 py-2.5 transition ${
              selected ? "border-[#fe6e58] bg-[#fe6e58]/10" : "border-border bg-card/60 hover:border-[#fe6e58]/40"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <span className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full shrink-0" style={{ backgroundColor: t.accent }} />
                {t.name}
              </span>
              {selected ? <Check className="h-3.5 w-3.5 text-[#fe6e58] shrink-0" /> : null}
            </div>
            <p className="mt-1 text-[11px] text-muted-foreground line-clamp-2">{t.tagline}</p>
            <div className="mt-1.5 flex flex-wrap gap-1 text-[10px] text-muted-foreground">
              <span className="inline-flex items-center gap-1 rounded bg-muted/70 px-1.5 py-0.5">
                <EngineIcon engine={t.engine} />
                {ENGINE_LABEL[t.engine]}
              </span>
              <span className="rounded bg-muted/70 px-1.5 py-0.5">{t.category}</span>
            </div>
          </button>
        );
      })}
    </div>
  );
}
