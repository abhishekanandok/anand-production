"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Mic, Play } from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { VoiceProfile } from "@/types/studio";

export function VoiceLibraryClient() {
  const [provider, setProvider] = useState("gemini");
  const [languageFilter, setLanguageFilter] = useState("");
  const [voices, setVoices] = useState<VoiceProfile[]>([]);
  const [apiKeyOk, setApiKeyOk] = useState(false);
  const [sampleText, setSampleText] = useState(
    "Namaste! Aaj hum black holes ke sabse bade rahasya ko samjhenge."
  );
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    studioApi
      .listVoices(provider, languageFilter || undefined)
      .then((res) => {
        if (!active) return;
        setVoices(res.voices);
        setApiKeyOk(res.api_key_configured);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load voices.");
      });
    return () => {
      active = false;
    };
  }, [provider, languageFilter]);

  const handlePreview = async (voiceId: string) => {
    setError(null);
    try {
      const res = await studioApi.previewVoice({
        provider,
        voice_id: voiceId,
        text: sampleText,
        language: languageFilter || "Hinglish",
      });
      setAudioUrl(`data:${res.mime_type};base64,${res.audio_base64}`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Voice preview failed.");
    }
  };

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <Mic className="h-6 w-6 text-indigo-400" />
          Voice Library
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Browse and test authorized multilingual narrator and character voices across
          providers.
        </p>
      </header>

      <div className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
        <select
          value={provider}
          onChange={(e) => setProvider(e.target.value)}
          className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
        >
          <option value="gemini">Google Gemini TTS</option>
          <option value="elevenlabs">ElevenLabs</option>
          <option value="openai_tts">OpenAI TTS</option>
          <option value="google_tts">Google Cloud TTS</option>
          <option value="mock">Mock Voice (Offline)</option>
        </select>
        <select
          value={languageFilter}
          onChange={(e) => setLanguageFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-[#07090f] px-3 py-2 text-xs text-white"
        >
          <option value="">All Languages</option>
          <option value="Hinglish">Hinglish</option>
          <option value="Hindi">Hindi</option>
          <option value="English">English</option>
        </select>
        <div className="flex items-center text-xs">
          <span
            className={`rounded-full border px-2.5 py-1 ${
              apiKeyOk
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            {apiKeyOk ? "API Key Configured" : "API Key Missing (Catalog View)"}
          </span>
        </div>
      </div>

      <input
        type="text"
        value={sampleText}
        onChange={(e) => setSampleText(e.target.value)}
        placeholder="Preview sentence..."
        className="w-full rounded-lg border border-slate-700 bg-[#0d121d] px-3.5 py-2.5 text-sm text-white"
      />

      {error ? (
        <div role="alert" className="rounded-xl border border-rose-500/40 bg-rose-950/30 p-3 text-sm text-rose-200 flex items-center gap-2">
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0" />
          {error}
        </div>
      ) : null}

      {audioUrl ? (
        <div className="rounded-xl border border-cyan-500/30 bg-cyan-950/20 p-3">
          <audio controls autoPlay src={audioUrl} className="w-full h-9" />
        </div>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {voices.map((v) => (
          <div
            key={v.voice_id}
            className="rounded-xl border border-slate-800 bg-[#0d121d] p-4 flex items-center justify-between gap-4"
          >
            <div>
              <div className="text-sm font-semibold text-white">{v.name}</div>
              <div className="text-xs text-slate-400 mt-0.5">
                {v.gender} · {v.languages.join(", ")}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {v.sample_description}
              </div>
            </div>
            <button
              type="button"
              onClick={() => void handlePreview(v.voice_id)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs font-medium text-white shrink-0"
            >
              <Play className="h-3.5 w-3.5" />
              Test
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
