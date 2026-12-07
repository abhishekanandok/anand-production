"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  DollarSign,
  RefreshCw,
  Wrench,
  XCircle,
} from "lucide-react";
import { PageHeader } from "@/components/StudioUI";
import { ApiClientError, formatUsd, studioApi } from "@/lib/api";
import type {
  GlobalCostSummary,
  ProviderCapabilityItem,
  ProvidersStatusResponse,
} from "@/types/studio";

export function SettingsClient() {
  const [status, setStatus] = useState<ProvidersStatusResponse | null>(null);
  const [capabilities, setCapabilities] = useState<ProviderCapabilityItem[]>([]);
  const [costs, setCosts] = useState<GlobalCostSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSettings = useCallback(async () => {
    const [statusRes, capsRes, costRes] = await Promise.all([
      studioApi.getProvidersStatus(),
      studioApi.getProvidersCapabilities(),
      studioApi.getCostSummary().catch(() => null),
    ]);
    return { statusRes, capsRes, costRes };
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { statusRes, capsRes, costRes } = await fetchSettings();
      setStatus(statusRes);
      setCapabilities(capsRes.providers);
      setCosts(costRes);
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
      .then(({ statusRes, capsRes, costRes }) => {
        if (!active) return;
        setStatus(statusRes);
        setCapabilities(capsRes.providers);
        setCosts(costRes);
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
    <div className="space-y-8 animate-fade-in-up">
      <PageHeader
        eyebrow="System"
        title="Settings"
        description="AI model routing and local media tools. API keys stay on the server and are never sent to the browser."
        actions={
        <button
          type="button"
          onClick={() => void load()}
          className="inline-flex items-center gap-2 rounded-lg border border-border bg-card/70 hover:bg-foreground/[0.08] px-3.5 py-2 text-sm text-foreground/85 transition"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
        }
      />

      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 flex items-center gap-2.5 text-sm text-rose-500 dark:text-rose-200">
          <AlertTriangle className="h-5 w-5 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {status ? (
        <>
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
                <Cpu className="h-5 w-5 text-indigo-400" />
                Task Provider Routing
              </h2>
              <span className="text-xs text-muted-foreground">
                Default provider: <strong className="text-foreground/85">{status.default_provider}</strong>
              </span>
            </div>

            <div className="overflow-hidden rounded-xl border border-border bg-card/70">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border bg-card/70/60 text-xs uppercase text-muted-foreground">
                  <tr>
                    <th className="px-4 py-3">Task</th>
                    <th className="px-4 py-3">Provider</th>
                    <th className="px-4 py-3">Model</th>
                    <th className="px-4 py-3">API Key</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {status.tasks.map((task) => (
                    <tr key={task.task_type} className="hover:bg-foreground/[0.08]/25">
                      <td className="px-4 py-3 font-medium capitalize text-foreground">
                        {task.task_type}
                      </td>
                      <td className="px-4 py-3 text-foreground/85">{task.provider}</td>
                      <td className="px-4 py-3 font-mono text-xs text-foreground/85">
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
                      <td className="px-4 py-3 text-xs text-foreground/85">
                        <span
                          className={`inline-block rounded-full px-2 py-0.5 border ${
                            task.is_valid
                              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                              : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                          }`}
                        >
                          {task.status.replaceAll("_", " ")}
                        </span>
                        <div className="mt-1 text-[11px] text-muted-foreground">{task.message}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
              <Wrench className="h-5 w-5 text-cyan-400" />
              Local Media Runtimes
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {status.system_tools.map((tool) => (
                <div
                  key={tool.name}
                  className="rounded-xl border border-border bg-card/70 p-5 flex items-start justify-between gap-4"
                >
                  <div>
                    <div className="text-sm font-semibold text-foreground uppercase">{tool.name}</div>
                    <div className="text-xs text-muted-foreground mt-1">{tool.note}</div>
                    <div className="text-[11px] text-muted-foreground mt-2">
                      Required from: {tool.required_from_phase}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                      tool.installed
                        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                        : "border-border bg-foreground/[0.06] text-foreground/85"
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
          <h2 className="text-lg font-semibold text-foreground">Supported Provider Catalog</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {capabilities.map((cap) => (
              <div
                key={cap.provider}
                className="rounded-xl border border-border bg-card/70 p-5 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <div className="text-sm font-semibold text-foreground">{cap.display_name}</div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] border ${
                      cap.api_key_configured
                        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
                        : "border-border bg-foreground/[0.06] text-muted-foreground"
                    }`}
                  >
                    {cap.api_key_configured ? "Key Set" : "Key Missing"}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">{cap.notes}</p>
                <div className="flex flex-wrap gap-1.5">
                  {cap.capabilities.map((c) => (
                    <span
                      key={c}
                      className="rounded bg-foreground/[0.06]/80 px-2 py-0.5 text-[11px] text-foreground/85"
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

      {costs ? (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-foreground flex items-center gap-2">
            <DollarSign className="h-5 w-5 text-emerald-400" />
            Monthly Cost &amp; Budget Analytics
          </h2>
          <div className="rounded-xl border border-border bg-card/70 p-5 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
              <div className="rounded-lg border border-border bg-background/60 p-3">
                <div className="text-muted-foreground">Actual Monthly Spend</div>
                <div className="text-lg font-semibold text-foreground mt-0.5">
                  {formatUsd(costs.current_month_actual_usd)}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-background/60 p-3">
                <div className="text-muted-foreground">Monthly Budget Limit</div>
                <div className="text-lg font-semibold text-foreground mt-0.5">
                  {costs.monthly_budget_usd > 0 ? formatUsd(costs.monthly_budget_usd) : "No limit"}
                </div>
              </div>
              <div className="rounded-lg border border-border bg-background/60 p-3">
                <div className="text-muted-foreground">Remaining Budget</div>
                <div
                  className={`text-lg font-semibold mt-0.5 ${
                    costs.budget_exceeded ? "text-rose-400" : "text-emerald-400"
                  }`}
                >
                  {costs.monthly_budget_usd > 0 ? formatUsd(costs.remaining_budget_usd) : "Unlimited"}
                </div>
              </div>
            </div>

            {costs.budget_exceeded ? (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-500 dark:text-rose-200 flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                Monthly AI budget limit exceeded. Expensive generation requires explicit override.
              </div>
            ) : null}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="rounded-lg border border-border bg-background/60 p-3 space-y-2">
                <div className="font-semibold text-foreground/85">Spend by Provider</div>
                {Object.keys(costs.by_provider).length === 0 ? (
                  <div className="text-muted-foreground">No provider usage recorded yet.</div>
                ) : (
                  Object.entries(costs.by_provider).map(([prov, usd]) => (
                    <div key={prov} className="flex justify-between text-foreground/85">
                      <span className="capitalize">{prov}</span>
                      <span>{formatUsd(usd)}</span>
                    </div>
                  ))
                )}
              </div>
              <div className="rounded-lg border border-border bg-background/60 p-3 space-y-2">
                <div className="font-semibold text-foreground/85">Spend by Model</div>
                {Object.keys(costs.by_model).length === 0 ? (
                  <div className="text-muted-foreground">No model usage recorded yet.</div>
                ) : (
                  Object.entries(costs.by_model).map(([model, usd]) => (
                    <div key={model} className="flex justify-between text-foreground/85">
                      <span className="font-mono text-[11px]">{model}</span>
                      <span>{formatUsd(usd)}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </section>
      ) : null}
    </div>
  );
}
