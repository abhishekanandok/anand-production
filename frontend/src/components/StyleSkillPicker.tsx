"use client";

import { useEffect, useState } from "react";
import { Check, Palette } from "lucide-react";
import { studioApi } from "@/lib/api";
import type { CreativeSkill } from "@/types/studio";

const MAX_STYLES = 3;

interface StyleSkillPickerProps {
  value: string[];
  onChange: (ids: string[]) => void;
}

/** Lets the creator copy a learned style (from Style Studio) onto a new video. */
export function StyleSkillPicker({ value, onChange }: StyleSkillPickerProps) {
  const [skills, setSkills] = useState<CreativeSkill[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    studioApi
      .listSkills()
      .then((items) => {
        if (!active) return;
        const usable = items.filter((s) => s.validation_status !== "rejected");
        usable.sort((a, b) => {
          const am = a.skill_kind === "master_style" ? 0 : 1;
          const bm = b.skill_kind === "master_style" ? 0 : 1;
          return am - bm || (b.usage_count ?? 0) - (a.usage_count ?? 0);
        });
        setSkills(usable);
      })
      .catch(() => {
        if (active) setSkills([]);
      })
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const toggle = (id: string) => {
    if (value.includes(id)) {
      onChange(value.filter((x) => x !== id));
    } else {
      onChange([...value, id].slice(-MAX_STYLES));
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between">
        <span className="block text-sm font-medium text-slate-200">
          Copy a Style{" "}
          <span className="text-xs text-slate-500">
            (optional, up to {MAX_STYLES}; drives script, shots, look, motion &amp; colour)
          </span>
        </span>
        {value.length > 0 ? (
          <button
            type="button"
            onClick={() => onChange([])}
            className="text-xs text-slate-400 hover:text-slate-200"
          >
            Clear
          </button>
        ) : null}
      </div>
      {!loaded ? (
        <div className="mt-2 h-16 rounded-lg border border-slate-800 animate-pulse" />
      ) : skills.length === 0 ? (
        <p className="mt-2 text-xs text-slate-500">
          No styles yet. Upload a reference video in Style Studio and extract its style.
        </p>
      ) : (
        <div
          role="group"
          aria-label="Style skills"
          className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-72 overflow-y-auto pr-1"
        >
          {skills.map((sk) => {
            const selected = value.includes(sk.id);
            const isMaster = sk.skill_kind === "master_style";
            return (
              <button
                key={sk.id}
                type="button"
                aria-pressed={selected}
                onClick={() => toggle(sk.id)}
                className={`text-left rounded-lg border px-3 py-2.5 transition ${
                  selected
                    ? "border-indigo-500 bg-indigo-500/15"
                    : "border-slate-700 bg-[#07090f] hover:border-slate-500"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-xs font-semibold text-white flex items-center gap-1.5">
                    {isMaster ? <Palette className="h-3.5 w-3.5 text-amber-400" /> : null}
                    {sk.name}
                  </span>
                  {selected ? <Check className="h-3.5 w-3.5 text-indigo-400 shrink-0" /> : null}
                </div>
                <p className="mt-1 text-[11px] text-slate-400 line-clamp-2">{sk.description}</p>
                <div className="mt-1.5 flex flex-wrap gap-1 text-[10px]">
                  <span
                    className={`rounded px-1.5 py-0.5 ${
                      isMaster ? "bg-amber-500/15 text-amber-300" : "bg-slate-700/60 text-slate-300"
                    }`}
                  >
                    {isMaster ? "Full style" : "Technique"}
                  </span>
                  {sk.validation_status === "draft" ? (
                    <span className="rounded px-1.5 py-0.5 bg-slate-700/60 text-slate-300">
                      draft
                    </span>
                  ) : null}
                  {(sk.learned_lessons?.length ?? 0) > 0 ? (
                    <span className="rounded px-1.5 py-0.5 bg-emerald-500/15 text-emerald-300">
                      {sk.learned_lessons?.length} lessons learned
                    </span>
                  ) : null}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
