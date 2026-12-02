import Link from "next/link";
import { ArrowLeft, Layers } from "lucide-react";

export function PhasePlaceholder({
  title,
  phase,
  description,
}: {
  title: string;
  phase: string;
  description: string;
}) {
  return (
    <div className="space-y-6">
      <div>
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-slate-200"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Dashboard
        </Link>
        <h1 className="text-2xl font-bold text-white mt-2">{title}</h1>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-700 bg-[#0d121d]/70 p-12 text-center space-y-3">
        <Layers className="h-9 w-9 text-indigo-400 mx-auto" />
        <div className="inline-block rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-0.5 text-xs font-medium text-indigo-300">
          Scheduled for {phase}
        </div>
        <p className="text-sm text-slate-400 max-w-md mx-auto">{description}</p>
      </div>
    </div>
  );
}
