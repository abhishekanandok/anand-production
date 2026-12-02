import { MemesPanel } from "@/components/MemesPanel";
import { VisualAssetsPanel } from "@/components/VisualAssetsPanel";

export default function AssetsPage() {
  return (
    <div className="space-y-10">
      <div className="space-y-6">
        <header>
          <h1 className="text-2xl font-bold text-white">Asset &amp; Meme Library</h1>
          <p className="text-sm text-slate-400 mt-1">
            Browse cached AI visuals, Blender renders, uploaded media, and licensed
            reaction assets reusable across projects.
          </p>
        </header>
        <VisualAssetsPanel globalMode />
      </div>

      <div className="border-t border-slate-800 pt-8">
        <MemesPanel globalMode />
      </div>
    </div>
  );
}
