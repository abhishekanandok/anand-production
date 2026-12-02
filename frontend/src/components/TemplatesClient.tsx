"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Box, CheckCircle2, Layers } from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { TemplateCatalogResponse } from "@/types/studio";

export function TemplatesClient() {
  const [catalog, setCatalog] = useState<TemplateCatalogResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    studioApi
      .list3DTemplates()
      .then((res) => {
        if (!active) return;
        setCatalog(res);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiClientError ? err.message : "Failed to load 3D templates."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <Layers className="h-6 w-6 text-indigo-400" />
            Blender 3D Scene Templates
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Controllable, reusable 3D environments and character stages rendered via
            Blender CLI.
          </p>
        </div>

        {catalog ? (
          <div
            className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-xs font-medium ${
              catalog.blender_installed
                ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                : "border-amber-500/30 bg-amber-500/15 text-amber-300"
            }`}
          >
            {catalog.blender_installed ? (
              <>
                <CheckCircle2 className="h-4 w-4" />
                Blender Ready ({catalog.blender_executable})
              </>
            ) : (
              <>
                <AlertTriangle className="h-4 w-4" />
                Blender Not Installed Yet
              </>
            )}
          </div>
        ) : null}
      </header>

      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      {catalog ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {catalog.templates.map((tpl) => (
            <div
              key={tpl.template_id}
              className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-white flex items-center gap-2">
                    <Box className="h-4 w-4 text-indigo-400" />
                    {tpl.name}
                  </div>
                  <div className="text-[11px] text-cyan-300 mt-0.5">{tpl.category}</div>
                </div>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-mono text-slate-300">
                  {tpl.template_id}
                </span>
              </div>

              <p className="text-xs text-slate-300">{tpl.description}</p>

              <div className="flex flex-wrap gap-1.5">
                {tpl.supported_aspect_ratios.map((ar) => (
                  <span
                    key={ar}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-slate-300"
                  >
                    {ar}
                  </span>
                ))}
              </div>

              <div className="rounded-lg bg-[#07090f] p-2.5 text-[11px] font-mono text-slate-400">
                Defaults:{" "}
                {Object.entries(tpl.default_parameters)
                  .map(([k, v]) => `${k}=${String(v)}`)
                  .join(", ")}
              </div>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
