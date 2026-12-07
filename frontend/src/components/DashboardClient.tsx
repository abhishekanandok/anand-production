"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clapperboard,
  Film,
  Plus,
  Radio,
  Wallet,
} from "lucide-react";
import { ApiClientError, formatUsd, studioApi } from "@/lib/api";
import { useAutopilotWorker } from "@/lib/useAutopilotWorker";
import { ENGINE_LABEL } from "@/components/TemplatePicker";
import {
  EmptyState,
  VideoCard,
  primaryButton,
  secondaryButton,
  videoStatus,
} from "@/components/StudioUI";
import type {
  AutopilotStatusResponse,
  GlobalCostSummary,
  ProjectSummary,
  VideoTemplate,
} from "@/types/studio";

function errorInfo(err: unknown, fallback: string): { message: string; hint?: string | null } {
  return err instanceof ApiClientError
    ? { message: err.message, hint: err.recoveryHint }
    : { message: fallback };
}

function Kpi({
  icon,
  label,
  value,
  hint,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="rounded-2xl border border-border bg-card/70 p-4">
      <div className="flex items-center justify-between text-xs text-muted-foreground">
        {label}
        <span className="text-[#fe6e58]">{icon}</span>
      </div>
      <div className="mt-2 font-bricolage text-2xl font-bold text-foreground tabular-nums">{value}</div>
      {hint ? <div className="mt-0.5 text-[11px] text-muted-foreground">{hint}</div> : null}
    </div>
  );
}

/** Studio overview: what is in production, what is ready, and one way to start a new video. */
export function DashboardClient() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [costs, setCosts] = useState<GlobalCostSummary | null>(null);
  const [templates, setTemplates] = useState<VideoTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; hint?: string | null } | null>(null);
  const [live, setLive] = useState<Record<string, AutopilotStatusResponse>>({});

  useEffect(() => {
    let active = true;
    Promise.all([
      studioApi.listProjects(),
      studioApi.getCostSummary().catch(() => null),
      studioApi.listVideoTemplates().catch(() => [] as VideoTemplate[]),
    ])
      .then(([projRes, costRes, tpls]) => {
        if (!active) return;
        setProjects(projRes.items);
        setCosts(costRes);
        setTemplates(tpls);
      })
      .catch((err) => {
        if (active) setError(errorInfo(err, "Failed to load the studio."));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useAutopilotWorker({
    projectId: null,
    enabled: projects.length > 0,
    onSnapshot: (items) => {
      const next: Record<string, AutopilotStatusResponse> = {};
      for (const item of items) if (item.status !== "idle") next[item.project_id] = item;
      setLive(next);
    },
    onStatus: (item) => setLive((prev) => ({ ...prev, [item.project_id]: item })),
  });

  const sorted = [...projects].sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const inProduction = sorted.filter((p) => videoStatus(p, live[p.id]) === "running");
  const needsReview = sorted.filter((p) => videoStatus(p, live[p.id]) === "waiting_for_approval");
  const ready = projects.filter((p) => videoStatus(p, live[p.id]) === "completed").length;
  const recent = sorted.filter((p) => !inProduction.includes(p)).slice(0, 6);

  return (
    <div className="space-y-8 animate-fade-in-up">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-3xl border border-border bg-card/70 px-6 py-8 sm:px-10 sm:py-10">
        <div aria-hidden="true" className="absolute -right-24 -top-24 h-72 w-72 rounded-full bg-[#fe6e58]/20 blur-3xl" />
        <div aria-hidden="true" className="absolute right-10 bottom-0 h-40 w-40 rounded-full bg-[#e0426a]/15 blur-3xl" />
        <div className="relative max-w-2xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.22em] text-[#fe6e58]">
            Anand Film Production
          </p>
          <h1 className="mt-2 font-bricolage text-3xl sm:text-4xl font-bold tracking-tight text-foreground">
            From an idea to a finished film.
          </h1>
          <p className="mt-3 text-sm sm:text-base text-muted-foreground">
            Give a title and a short description. The studio researches, writes, casts, voices,
            animates every shot, scores the music and edits the final cut.
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link href="/projects/new" className={primaryButton}>
              <Plus className="h-4 w-4" /> Create video
            </Link>
            <Link href="/templates" className={secondaryButton}>
              <Clapperboard className="h-4 w-4" /> Browse templates
            </Link>
          </div>
        </div>
      </section>

      {error ? (
        <div
          role="alert"
          className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-500 dark:text-rose-200 flex gap-3"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold">{error.message}</div>
            {error.hint ? <div className="text-xs opacity-80 mt-0.5">{error.hint}</div> : null}
          </div>
        </div>
      ) : null}

      {/* KPIs */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-3" aria-label="Studio overview">
        <Kpi icon={<Film className="h-4 w-4" />} label="Videos" value={loading ? "–" : String(projects.length)} />
        <Kpi
          icon={<Radio className="h-4 w-4" />}
          label="In production"
          value={loading ? "–" : String(inProduction.length)}
          hint={inProduction.length ? "Live now" : "Nothing running"}
        />
        <Kpi icon={<CheckCircle2 className="h-4 w-4" />} label="Ready to publish" value={loading ? "–" : String(ready)} />
        <Kpi
          icon={<Wallet className="h-4 w-4" />}
          label="Spend this month"
          value={costs ? formatUsd(costs.current_month_estimated_usd) : "–"}
          hint={costs && costs.monthly_budget_usd > 0 ? `of ${formatUsd(costs.monthly_budget_usd)} budget` : undefined}
        />
      </section>

      {needsReview.length > 0 ? (
        <section className="space-y-3">
          <h2 className="font-bricolage text-lg font-semibold text-foreground">Waiting for your review</h2>
          <div className="space-y-2">
            {needsReview.map((p) => (
              <Link
                key={p.id}
                href={`/projects/${p.id}`}
                className="flex items-center justify-between gap-3 rounded-2xl border border-amber-400/40 bg-amber-400/[0.06] p-4 hover:border-amber-400/70 transition"
              >
                <div className="min-w-0">
                  <div className="font-semibold text-foreground truncate">{p.title}</div>
                  <div className="text-xs text-muted-foreground">The shot plan is ready: approve it or send feedback.</div>
                </div>
                <span className="shrink-0 text-xs font-semibold text-amber-500 inline-flex items-center gap-1">
                  Review <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </Link>
            ))}
          </div>
        </section>
      ) : null}

      {/* Live productions */}
      {inProduction.length > 0 ? (
        <section className="space-y-3">
          <h2 className="font-bricolage text-lg font-semibold text-foreground">In production</h2>
          <div className="space-y-2">
            {inProduction.map((p) => {
              const st = live[p.id];
              return (
                <Link
                  key={p.id}
                  href={`/projects/${p.id}`}
                  className="block rounded-2xl border border-[#fe6e58]/30 bg-card/70 p-4 hover:border-[#fe6e58]/60 transition"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="font-semibold text-foreground truncate">{p.title}</div>
                      <div className="text-xs text-muted-foreground truncate">
                        {st?.stage_label ?? "Working"}
                        {st?.detail ? ` · ${st.detail}` : ""}
                      </div>
                    </div>
                    <span className="font-bricolage text-lg font-bold text-[#fe6e58] tabular-nums">
                      {st?.progress_pct ?? 0}%
                    </span>
                  </div>
                  <div className="mt-3 h-1.5 rounded-full bg-foreground/10 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] transition-all duration-700"
                      style={{ width: `${st?.progress_pct ?? 0}%` }}
                    />
                  </div>
                </Link>
              );
            })}
          </div>
        </section>
      ) : null}

      {/* Recent */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-bricolage text-lg font-semibold text-foreground">Recent videos</h2>
          {projects.length > 0 ? (
            <Link href="/projects" className="text-xs font-semibold text-[#fe6e58] inline-flex items-center gap-1 hover:gap-1.5 transition-all">
              View all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          ) : null}
        </div>
        {loading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-60 rounded-2xl border border-border bg-card/50 animate-pulse" />
            ))}
          </div>
        ) : projects.length === 0 && !error ? (
          <EmptyState
            icon={<Film className="h-5 w-5" />}
            title="No videos yet"
            description="Create your first video: a title and a few lines about it are all the studio needs."
            action={
              <Link href="/projects/new" className={primaryButton}>
                <Plus className="h-4 w-4" /> Create video
              </Link>
            }
          />
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
            {recent.map((p) => (
              <VideoCard key={p.id} project={p} live={live[p.id]} />
            ))}
          </div>
        )}
      </section>

      {/* Templates */}
      {templates.length > 0 ? (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bricolage text-lg font-semibold text-foreground">Start from a template</h2>
            <Link href="/templates" className="text-xs font-semibold text-[#fe6e58] inline-flex items-center gap-1 hover:gap-1.5 transition-all">
              All templates <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
            {templates.slice(0, 4).map((t) => (
              <Link
                key={t.id}
                href={`/projects/new?template=${encodeURIComponent(t.id)}`}
                className="group rounded-2xl border border-border bg-card/70 p-4 hover:border-[#fe6e58]/50 transition"
              >
                <div className="h-1 w-10 rounded-full" style={{ background: t.accent }} />
                <div className="mt-3 font-semibold text-foreground">{t.name}</div>
                <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{t.tagline}</p>
                <div className="mt-3 text-[10.5px] text-muted-foreground">
                  {ENGINE_LABEL[t.engine]} · {t.default_format}
                </div>
              </Link>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
