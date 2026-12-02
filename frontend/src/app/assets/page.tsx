import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";

export default function AssetsPage() {
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-white">Asset Library</h1>
        <p className="text-sm text-slate-400 mt-1">
          Browse cached AI-generated visuals, video clips, and uploaded media reusable
          across projects.
        </p>
      </header>
      <VisualAssetsPanel globalMode />
    </div>
  );
}
