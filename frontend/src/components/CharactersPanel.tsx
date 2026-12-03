"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Download,
  ImageIcon,
  Mic,
  Play,
  Plus,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { ApiClientError, resolveBackendUrl, studioApi } from "@/lib/api";
import type {
  CharacterItem,
  GenderPresentation,
  VoiceProfile,
} from "@/types/studio";

const SPEAKER_COLORS = [
  "border-indigo-500/40 bg-indigo-500/10 text-indigo-300",
  "border-cyan-500/40 bg-cyan-500/10 text-cyan-300",
  "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  "border-amber-500/40 bg-amber-500/10 text-amber-300",
  "border-rose-500/40 bg-rose-500/10 text-rose-300",
];

export function speakerBadgeColor(speakerKey: string): string {
  let sum = 0;
  for (let i = 0; i < speakerKey.length; i++) sum += speakerKey.charCodeAt(i);
  return SPEAKER_COLORS[sum % SPEAKER_COLORS.length];
}

export function CharactersPanel({
  projectId,
  language,
  globalMode = false,
}: {
  projectId?: string;
  language?: string;
  globalMode?: boolean;
}) {
  const [characters, setCharacters] = useState<CharacterItem[]>([]);
  const [reusableLibrary, setReusableLibrary] = useState<CharacterItem[]>([]);
  const [voices, setVoices] = useState<VoiceProfile[]>([]);

  const [speakerKey, setSpeakerKey] = useState("narrator");
  const [name, setName] = useState("");
  const [role, setRole] = useState("Narrator");
  const [gender, setGender] = useState<GenderPresentation>("male");
  const [voiceProvider, setVoiceProvider] = useState("gemini");
  const [voiceId, setVoiceId] = useState("");
  const [consistencyNotes, setConsistencyNotes] = useState("");

  const [previewAudioUrl, setPreviewAudioUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loadChars = globalMode || !projectId
      ? studioApi.listReusableCharacters()
      : studioApi.listProjectCharacters(projectId);

    Promise.all([
      loadChars,
      studioApi.listReusableCharacters(),
      studioApi.listVoices("gemini"),
    ])
      .then(([charRes, libRes, voiceRes]) => {
        if (!active) return;
        setCharacters(charRes.items);
        setReusableLibrary(libRes.items);
        setVoices(voiceRes.voices);
        if (voiceRes.voices[0]) setVoiceId(voiceRes.voices[0].voice_id);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load characters.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, globalMode]);

  const handleProviderChange = async (nextProvider: string) => {
    setVoiceProvider(nextProvider);
    try {
      const res = await studioApi.listVoices(nextProvider);
      setVoices(res.voices);
      setVoiceId(res.voices[0]?.voice_id ?? "");
    } catch {
      setVoices([]);
      setVoiceId("");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !speakerKey.trim()) {
      setError("Character name and speaker key are required.");
      return;
    }
    setWorking(true);
    setError(null);
    try {
      const payload = {
        speaker_key: speakerKey.trim(),
        name: name.trim(),
        role: role.trim() || "Character",
        gender_presentation: gender,
        language: language || "Hinglish",
        voice_provider: voiceProvider || null,
        voice_id: voiceId || null,
        consistency_instructions: consistencyNotes.trim(),
        is_reusable: true,
      };
      const created =
        globalMode || !projectId
          ? await studioApi.createReusableCharacter(payload)
          : await studioApi.createProjectCharacter(projectId, payload);
      setCharacters((prev) => [...prev, created]);
      setName("");
      setConsistencyNotes("");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to create character."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleImport = async (charId: string) => {
    if (!projectId) return;
    setWorking(true);
    setError(null);
    try {
      const imported = await studioApi.importCharacterToProject(projectId, charId);
      setCharacters((prev) => [...prev, imported]);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to import character."
      );
    } finally {
      setWorking(false);
    }
  };

  const handleDelete = async (charId: string) => {
    try {
      await studioApi.deleteCharacter(charId);
      setCharacters((prev) => prev.filter((c) => c.id !== charId));
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Failed to delete character."
      );
    }
  };

  const handlePreviewVoice = async (provider: string, vId: string) => {
    setError(null);
    try {
      const res = await studioApi.previewVoice({
        provider,
        voice_id: vId,
        language: language || "Hinglish",
      });
      setPreviewAudioUrl(`data:${res.mime_type};base64,${res.audio_base64}`);
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Voice preview failed."
      );
    }
  };

  const handleGenerateReference = async (charId: string) => {
    setWorking(true);
    setError(null);
    try {
      const asset = await studioApi.generateCharacterReference(charId);
      setCharacters((prev) =>
        prev.map((c) =>
          c.id === charId ? { ...c, visual_reference: asset.file_url } : c
        )
      );
    } catch (err) {
      setError(
        err instanceof ApiClientError
          ? err.message
          : "Failed to generate character reference."
      );
    } finally {
      setWorking(false);
    }
  };

  if (loading) {
    return (
      <div className="h-48 rounded-xl border border-slate-800 bg-[#0d121d] animate-pulse" />
    );
  }

  return (
    <div className="space-y-6">
      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3.5 flex items-center gap-2.5 text-sm text-rose-200"
        >
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {previewAudioUrl ? (
        <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-3 flex items-center justify-between gap-3">
          <span className="text-xs text-cyan-200 flex items-center gap-2">
            <Mic className="h-4 w-4" /> Voice Preview
          </span>
          <audio controls autoPlay src={previewAudioUrl} className="h-8" />
        </div>
      ) : null}

      {/* Create Character Form */}
      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-slate-800 bg-[#0d121d] p-5 space-y-4"
      >
        <h2 className="text-sm font-semibold text-white flex items-center gap-2">
          <UserPlus className="h-4 w-4 text-indigo-400" />
          {globalMode ? "Create Reusable Character" : "Add Cast Character"}
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <input
            type="text"
            placeholder="Speaker key (e.g. scientist_female)"
            value={speakerKey}
            onChange={(e) => setSpeakerKey(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          />
          <input
            type="text"
            placeholder="Character name (e.g. Dr. Meera)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          />
          <input
            type="text"
            placeholder="Role (e.g. Female scientist)"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          />
          <select
            aria-label="Gender presentation"
            value={gender}
            onChange={(e) => setGender(e.target.value as GenderPresentation)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          >
            <option value="male">Male</option>
            <option value="female">Female</option>
            <option value="non_binary">Non-binary</option>
            <option value="unspecified">Unspecified</option>
          </select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <select
            aria-label="Voice provider"
            value={voiceProvider}
            onChange={(e) => void handleProviderChange(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          >
            <option value="gemini">Google Gemini TTS</option>
            <option value="elevenlabs">ElevenLabs</option>
            <option value="openai_tts">OpenAI TTS</option>
            <option value="google_tts">Google Cloud TTS</option>
            <option value="mock">Mock Voice (Offline Test)</option>
          </select>

          <select
            aria-label="Voice selection"
            value={voiceId}
            onChange={(e) => setVoiceId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
          >
            {voices.map((v) => (
              <option key={v.voice_id} value={v.voice_id}>
                {v.name}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={!voiceId}
              onClick={() => void handlePreviewVoice(voiceProvider, voiceId)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-2 text-xs text-slate-200"
            >
              <Play className="h-3.5 w-3.5" />
              Preview Voice
            </button>
            <button
              type="submit"
              disabled={working}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-medium text-white"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Character
            </button>
          </div>
        </div>

        <input
          type="text"
          placeholder="Visual & consistency notes (clothing, glasses, hairstyle, animation cues)"
          value={consistencyNotes}
          onChange={(e) => setConsistencyNotes(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white placeholder:text-slate-500"
        />
      </form>

      {/* Character Roster */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-white flex items-center gap-2">
          <Users className="h-4 w-4 text-cyan-400" />
          Characters ({characters.length})
        </h3>
        {characters.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-700 bg-[#0d121d]/50 p-8 text-center text-xs text-slate-400">
            No characters added yet. Add characters above or convert your Script into
            multi-speaker dialogues to seed a starter cast automatically.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {characters.map((ch) => (
              <div
                key={ch.id}
                className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 flex items-start justify-between gap-3"
              >
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-white">{ch.name}</span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-mono ${speakerBadgeColor(
                        ch.speaker_key
                      )}`}
                    >
                      {ch.speaker_key}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400">
                    {ch.role} · {ch.gender_presentation} · {ch.language}
                  </div>
                  <div className="text-xs text-slate-300">
                    Voice:{" "}
                    <span className="font-mono text-cyan-300">
                      {ch.voice_provider || "unassigned"} / {ch.voice_id || "—"}
                    </span>
                  </div>
                  {ch.consistency_instructions ? (
                    <div className="text-[11px] text-slate-400">
                      {ch.consistency_instructions}
                    </div>
                  ) : null}
                  {ch.visual_reference ? (
                    <div className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                      Reference Sheet Locked
                    </div>
                  ) : null}
                  {ch.visual_reference && ch.visual_reference.startsWith("/api/") ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={resolveBackendUrl(ch.visual_reference)}
                      alt={`${ch.name} reference`}
                      className="mt-2 h-20 w-20 rounded-lg object-cover border border-slate-700"
                    />
                  ) : null}
                  <button
                    type="button"
                    disabled={working}
                    onClick={() => void handleGenerateReference(ch.id)}
                    className="mt-1 inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 hover:bg-slate-800 px-2.5 py-1 text-[11px] text-slate-200"
                  >
                    <ImageIcon className="h-3 w-3 text-indigo-400" />
                    Generate Reference Sheet
                  </button>
                </div>
                <button
                  type="button"
                  aria-label={`Delete ${ch.name}`}
                  onClick={() => void handleDelete(ch.id)}
                  className="text-slate-400 hover:text-rose-300 p-1"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Reusable Library Import (Project mode) */}
      {!globalMode && projectId && reusableLibrary.length > 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Import from Reusable Character Library
          </h3>
          <div className="flex flex-wrap gap-2">
            {reusableLibrary.map((lib) => (
              <button
                key={lib.id}
                type="button"
                disabled={working}
                onClick={() => void handleImport(lib.id)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 hover:bg-slate-800 px-3 py-1.5 text-xs text-slate-200"
              >
                <Download className="h-3.5 w-3.5 text-indigo-400" />
                {lib.name} ({lib.role})
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
