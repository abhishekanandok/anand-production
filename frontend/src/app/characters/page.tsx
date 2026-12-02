import { CharactersPanel } from "@/components/CharactersPanel";

export default function CharactersPage() {
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-white">Reusable Character Library</h1>
        <p className="text-sm text-slate-400 mt-1">
          Create recurring characters with consistent identities and voices that can be
          imported into any project.
        </p>
      </header>
      <CharactersPanel globalMode />
    </div>
  );
}
