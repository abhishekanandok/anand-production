"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, RefreshCw, Wrench, XCircle } from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { ProviderCapabilityItem, ProvidersStatusResponse } from "@/types/studio";

export function SettingsClient() {
  const [status, setStatus] = useState<ProvidersStatusResponse | null>(null);
  const [capabilities, setCapabilities] = useState<ProviderCapabilityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSettings = useCallback(async () => {
    const [statusRes, capsRes] = await Promise.all([
      studioApi.getProvidersStatus(),
      studioApi.getProvidersCapabilities(),
    ]);
    return { statusRes, capsRes };
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { statusRes, capsRes } = await fetchSettings();
      setStatus(statusRes);
      setCapabilities(capsRes.providers);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to load provider status."
      );
    } finally {
      setLoading(false);
    }
  }, [fetchSettings]);

  useEffect(() => {
    let active = true;
    fetchSettings()
      .then(({ statusRes, capsRes }) => {
        if (!active) return;
        setStatus(statusRes);
        setCapabilities(capsRes.providers);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiClientError ? err.message : "Failed to load provider status."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [fetchSettings]);

  return (
    <div className="space-y-8">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Providers &amp; System Readiness</h1>
          <p className="text-sm text-slate-400 mt-1">
            Environment-configured AI routing and local media runtime status. API keys are
            never exposed to the frontend.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3.5 py-2 text-sm text-slate-200 transition"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </header>

      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 flex items-center gap-2.5 text-sm text-rose-200">
          <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {status ? (
        <>
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-white flex items-center gap-2">
                <Cpu className="h-5 w-5 text-indigo-400" />
                Task Provider Routing
              </h2>
              <span className="text-xs text-slate-400">
                Default provider: <strong className="text-slate-200">{status.default_provider}</strong>
              </span>
            </div>

            <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#0d121d]">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-800 bg-slate-900/60 text-xs uppercase text-slate-400">
                  <tr>
                    <th className="px-4 py-3">Task</th>
                    <th className="px-4 py-3">Provider</th>
                    <th className="px-4 py-3">Model</th>
                    <th className="px-4 py-3">API Key</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {status.tasks.map((task) => (
                    <tr key={task.task_type} className="hover:bg-slate-800/25">
                      <td className="px-4 py-3 font-medium capitalize text-white">
                        {task.task_type}
                      </td>
                      <td className="px-4 py-3 text-slate-200">{task.provider}</td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-300">
                        {task.model || "—"}
                      </td>
                      <td className="px-4 py-3">
                        {task.api_key_configured ? (
                          <span className="inline-flex items-center gap-1 text-xs text-emerald-300">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Configured
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-amber-300">
                            <XCircle className="h-3.5 w-3.5" />
                            Missing
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-300">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 border ${
                            task.is_valid
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                              : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                          }`}
                        >
                          {task.status.replaceAll("_", " ")}
                        </span>
                        <div className="mt-1 text-[11px] text-slate-400">{task.message}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Wrench className="h-5 w-5 text-cyan-400" />
              Local Media Runtimes
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {status.system_tools.map((tool) => (
                <div
                  key={tool.name}
                  className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 flex items-start justify-between gap-4"
                >
                  <div>
                    <div className="text-sm font-semibold text-white uppercase">{tool.name}</div>
                    <div className="text-xs text-slate-400 mt-1">{tool.note}</div>
                    <div className="text-[11px] text-slate-500 mt-2">
                      Required from: {tool.required_from_phase}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                      tool.installed
                        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                        : "border-slate-700 bg-slate-800 text-slate-300"
                    }`}
                  >
                    {tool.installed ? "Installed" : "Pending Install"}
                  </span>
                </div>
              ))}
            </div>
          </section>
        </>
      ) : null}

      {capabilities.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-white">Supported Provider Catalog</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {capabilities.map((cap) => (
              <div
                key={cap.provider}
                className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <div className="text-sm font-semibold text-white">{cap.display_name}</div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] border ${
                      cap.api_key_configured
                        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                        : "border-slate-700 bg-slate-800 text-slate-400"
                    }`}
                  >
                    {cap.api_key_configured ? "Key Set" : "Key Missing"}
                  </span>
                </div>
                <p className="text-xs text-slate-400">{cap.notes}</p>
                <div className="flex flex-wrap gap-1.5">
                  {cap.capabilities.map((c) => (
                    <span
                      key={c}
                      className="rounded bg-slate-800/80 px-2 py-0.5 text-[11px] text-slate-300"
                    >
                      {c.replaceAll("_", " ")}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
