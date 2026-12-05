"use client";

import { useState } from "react";
import { ExternalLink, Loader2, Newspaper, RefreshCw, ShieldCheck } from "lucide-react";
import type { WebKnowledge, WebKnowledgeItem } from "@/types/studio";

const KIND_STYLE: Record<string, string> = {
  news: "bg-sky-500/15 text-sky-300",
  paper: "bg-violet-500/15 text-violet-300",
  stat: "bg-emerald-500/15 text-emerald-300",
  quote: "bg-amber-500/15 text-amber-300",
  meme: "bg-pink-500/15 text-pink-300",
  trend: "bg-slate-500/20 text-slate-300",
};

function prettyDate(iso: string): string {
  if (!iso) return "date unknown";
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

function hostOf(url: string): string {
  try {
    return url ? new URL(url).hostname.replace(/^www\./, "") : "";
  } catch {
    return "";
  }
}

function ItemRow({ item }: { item: WebKnowledgeItem }) {
  const who = item.publisher || hostOf(item.url);
  return (
    <li className={`py-1.5 text-[11px] ${item.stale ? "opacity-50" : ""}`}>
      <div className="flex items-center gap-1.5">
        <span className="font-mono text-[9.5px] text-slate-500">{item.id}</span>
        <span className={`rounded px-1.5 py-px text-[9.5px] font-semibold uppercase tracking-wide ${KIND_STYLE[item.kind] ?? KIND_STYLE.trend}`}>
          {item.kind}
        </span>
        {item.verified ? (
          <ShieldCheck className="h-3 w-3 text-emerald-400" aria-label="Source returned by Google Search" />
        ) : null}
        <span className="ml-auto shrink-0 text-[10px] text-slate-500 tabular-nums">{prettyDate(item.published)}</span>
      </div>
      {item.url ? (
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-0.5 flex items-start gap-1 text-slate-200 hover:text-white hover:underline"
        >
          <span className="line-clamp-2">{item.title}</span>
          <ExternalLink className="mt-0.5 h-2.5 w-2.5 shrink-0 text-slate-500" />
        </a>
      ) : (
        <p className="mt-0.5 line-clamp-2 text-slate-200">{item.title}</p>
      )}
      {who ? <p className="text-[10px] text-slate-500">{who}{item.stale ? " · older, used as background only" : ""}</p> : null}
      {item.summary ? <p className="mt-0.5 line-clamp-3 text-slate-400">{item.summary}</p> : null}
    </li>
  );
}

export function LiveWebPanel({
  knowledge,
  onRefresh,
}: {
  knowledge: WebKnowledge;
  onRefresh: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fresh = knowledge.items.filter((k) => !k.stale);
  const stale = knowledge.items.length - fresh.length;

  const refresh = async () => {
    setBusy(true);
    setError(null);
    try {
      await onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="border-t border-white/[0.06] pt-3" aria-label="Live web knowledge">
      <h3 className="mb-1.5 flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">
        <Newspaper className="h-3 w-3" />
        Live web
        <button
          type="button"
          onClick={refresh}
          disabled={busy}
          className="ml-auto inline-flex items-center gap-1 rounded-md border border-white/10 px-1.5 py-0.5 text-[10px] font-medium normal-case tracking-normal text-slate-300 hover:bg-white/5 disabled:opacity-50"
        >
          {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
          {knowledge.items.length ? "Search again" : "Search now"}
        </button>
      </h3>
      <p className="text-[10.5px] text-slate-500">
        {knowledge.gathered_on
          ? `Found ${prettyDate(knowledge.gathered_on)} · today is ${prettyDate(knowledge.today)}`
          : knowledge.wanted
            ? "Searched when production starts (topic is about current events)."
            : `Off for this video (mode: ${knowledge.mode}). Search now to add fresh facts.`}
        {stale ? ` · ${stale} older item${stale === 1 ? "" : "s"} not presented as news` : ""}
      </p>
      {error ? <p className="mt-1 text-[10.5px] text-rose-400">{error}</p> : null}
      {knowledge.items.length ? (
        <ul className="mt-1 divide-y divide-white/[0.05]">
          {[...fresh, ...knowledge.items.filter((k) => k.stale)].map((item) => (
            <ItemRow key={item.id} item={item} />
          ))}
        </ul>
      ) : null}
    </section>
  );
}
