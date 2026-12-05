"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Mic,
  Play,
  ShieldCheck,
  Square,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import { ApiClientError, studioApi } from "@/lib/api";
import type { VoiceClone, VoiceCloneCatalog } from "@/types/studio";

const MAX_SECONDS = 10;
const LANGUAGE_LABEL: Record<string, string> = {
  "hi-IN": "Hindi (also voices Bhojpuri & Hinglish)",
  "en-IN": "English (India)",
  "en-US": "English (US)",
};

/** Record up to 10 s from the microphone, or pick an audio file. */
function AudioCapture({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint: string;
  value: Blob | null;
  onChange: (b: Blob | null) => void;
}) {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);
  const fileInput = useRef<HTMLInputElement | null>(null);

  const url = useMemo(() => (value ? URL.createObjectURL(value) : null), [value]);
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url]
  );

  const stop = () => {
    recorder.current?.stop();
    if (timer.current) window.clearInterval(timer.current);
    setRecording(false);
  };

  const start = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        onChange(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
      };
      recorder.current = rec;
      rec.start();
      setSeconds(0);
      setRecording(true);
      const began = Date.now();
      timer.current = window.setInterval(() => {
        const s = (Date.now() - began) / 1000;
        setSeconds(s);
        if (s >= MAX_SECONDS) stop();
      }, 200);
    } catch {
      setError("Microphone not available. Allow microphone access, or upload a recording.");
    }
  };

  return (
    <div className="rounded-xl border border-border p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-foreground">{label}</div>
          <div className="text-[11px] text-muted-foreground">{hint}</div>
        </div>
        {value ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : null}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {recording ? (
          <button type="button" onClick={stop} className="inline-flex items-center gap-1.5 rounded-lg bg-rose-500 px-3 h-9 text-xs font-semibold text-white">
            <Square className="h-3 w-3 fill-current" /> Stop · {seconds.toFixed(1)}s / {MAX_SECONDS}s
          </button>
        ) : (
          <button type="button" onClick={() => void start()} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 h-9 text-xs font-semibold text-foreground hover:border-[#fe6e58]/60">
            <Mic className="h-3.5 w-3.5 text-[#fe6e58]" /> {value ? "Record again" : "Record"}
          </button>
        )}
        <button type="button" onClick={() => fileInput.current?.click()} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 h-9 text-xs text-muted-foreground hover:text-foreground">
          <Upload className="h-3.5 w-3.5" /> Upload
        </button>
        <input
          ref={fileInput}
          type="file"
          accept="audio/*"
          aria-label={`${label} file`}
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onChange(f);
            e.target.value = "";
          }}
        />
        {url ? <audio controls src={url} className="h-8 max-w-[220px]" /> : null}
      </div>
      {recording ? (
        <div className="h-1 rounded-full bg-foreground/10 overflow-hidden">
          <div className="h-full bg-rose-500 transition-all" style={{ width: `${(seconds / MAX_SECONDS) * 100}%` }} />
        </div>
      ) : null}
      {error ? <p className="text-[11px] text-rose-500">{error}</p> : null}
    </div>
  );
}

export function VoiceClonePanel() {
  const [catalog, setCatalog] = useState<VoiceCloneCatalog | null>(null);
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("hi-IN");
  const [reference, setReference] = useState<Blob | null>(null);
  const [consent, setConsent] = useState<Blob | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [previewText, setPreviewText] = useState("नमस्ते! ई हमार आवाज बा।");
  const [previewing, setPreviewing] = useState<string | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);

  const load = () =>
    studioApi
      .listVoiceClones()
      .then(setCatalog)
      .catch((err) => setError(err instanceof ApiClientError ? err.message : "Could not load cloned voices."));

  useEffect(() => {
    void load();
  }, []);

  const create = async () => {
    if (!reference || !consent) return;
    setBusy(true);
    setError(null);
    try {
      await studioApi.createVoiceClone({
        name,
        languageCode: language,
        ownerConfirmed: confirmed,
        reference,
        consent,
      });
      setName("");
      setReference(null);
      setConsent(null);
      setConfirmed(false);
      await load();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not clone the voice.");
    } finally {
      setBusy(false);
    }
  };

  const preview = async (v: VoiceClone) => {
    setPreviewing(v.id);
    setError(null);
    try {
      const res = await studioApi.previewVoiceClone(v.id, previewText);
      setAudioUrl(`data:${res.mime_type};base64,${res.audio_base64}`);
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Preview failed.");
    } finally {
      setPreviewing(null);
    }
  };

  const remove = async (v: VoiceClone) => {
    if (!window.confirm(`Delete the cloned voice "${v.name}"?`)) return;
    await studioApi.deleteVoiceClone(v.id).catch(() => undefined);
    await load();
  };

  const consentScript = catalog?.consent_scripts[language] ?? "";
  const canCreate = !!catalog?.configured && name.trim().length >= 2 && !!reference && !!consent && confirmed && !busy;

  return (
    <section aria-label="Cloned voices" className="rounded-2xl border border-border bg-card/70 p-5 space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-bricolage text-lg font-semibold text-foreground flex items-center gap-2">
            <Wand2 className="h-5 w-5 text-[#fe6e58]" /> My cloned voices
          </h2>
          <p className="text-xs text-muted-foreground max-w-2xl">
            Clone your own voice (or a voice whose owner agreed) with Google Chirp 3 Instant Custom Voice,
            then pick it as the narrator of any video.
            {catalog ? ` About $${catalog.price_per_million_chars_usd} per million characters spoken.` : ""}
          </p>
        </div>
      </div>

      {catalog && !catalog.configured ? (
        <div role="status" className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-700 dark:text-amber-200 flex gap-2">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold">Voice cloning is not set up yet</div>
            <div className="mt-0.5">{catalog.detail}</div>
            <div className="mt-1 opacity-80">
              Google allow-lists this feature per Google Cloud project (request access via Google Cloud sales),
              and it uses a service account, not the Gemini API key.
            </div>
          </div>
        </div>
      ) : null}

      {error ? <p role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2 text-xs text-rose-500">{error}</p> : null}

      {catalog && catalog.voices.length > 0 ? (
        <div className="space-y-2">
          <div className="flex gap-2">
            <input
              value={previewText}
              onChange={(e) => setPreviewText(e.target.value)}
              aria-label="Preview text"
              className="flex-1 h-9 rounded-lg border border-border bg-background/60 px-3 text-sm text-foreground"
            />
            {audioUrl ? <audio controls autoPlay src={audioUrl} className="h-9" /> : null}
          </div>
          <ul className="divide-y divide-border rounded-xl border border-border">
            {catalog.voices.map((v) => (
              <li key={v.id} className="flex items-center justify-between gap-3 px-3 py-2">
                <div>
                  <div className="text-sm font-semibold text-foreground">{v.name}</div>
                  <div className="text-[11px] text-muted-foreground">
                    {LANGUAGE_LABEL[v.language_code] ?? v.language_code} · {v.reference_seconds}s sample
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <button type="button" onClick={() => void preview(v)} disabled={previewing !== null} className="inline-flex items-center gap-1 rounded-lg border border-border px-2.5 h-8 text-xs text-foreground hover:border-[#fe6e58]/60">
                    {previewing === v.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />} Preview
                  </button>
                  <button type="button" onClick={() => void remove(v)} aria-label={`Delete ${v.name}`} className="h-8 w-8 rounded-lg border border-border text-muted-foreground hover:text-rose-500 flex items-center justify-center">
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <details className="rounded-xl border border-border p-3" open={!!catalog?.configured && (catalog?.voices.length ?? 0) === 0}>
        <summary className="cursor-pointer text-sm font-semibold text-foreground">Clone a new voice</summary>
        <div className="mt-3 grid grid-cols-1 lg:grid-cols-2 gap-3">
          <label className="block">
            <span className="text-xs font-semibold text-foreground">Voice name</span>
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Anand – narrator" className="mt-1 w-full h-9 rounded-lg border border-border bg-background/60 px-3 text-sm text-foreground" />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-foreground">Language</span>
            <select value={language} onChange={(e) => setLanguage(e.target.value)} className="mt-1 w-full h-9 rounded-lg border border-border bg-background/60 px-2 text-sm text-foreground">
              {(catalog?.languages ?? ["hi-IN"]).map((l) => (
                <option key={l} value={l}>{LANGUAGE_LABEL[l] ?? l}</option>
              ))}
            </select>
          </label>
          <AudioCapture
            label="1. Voice sample"
            hint="Read anything naturally for close to 10 seconds, in a quiet room, with expression and pauses."
            value={reference}
            onChange={setReference}
          />
          <AudioCapture
            label="2. Consent statement"
            hint="The voice's owner reads Google's consent sentence below, word for word, in the same room."
            value={consent}
            onChange={setConsent}
          />
        </div>
        {consentScript ? (
          <blockquote className="mt-3 rounded-lg border-l-4 border-[#fe6e58] bg-foreground/[0.04] px-3 py-2 text-sm text-foreground">
            {consentScript}
          </blockquote>
        ) : null}
        <label className="mt-3 flex items-start gap-2 text-xs text-foreground cursor-pointer">
          <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[#fe6e58]" />
          <span className="inline-flex items-start gap-1.5">
            <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-500" />
            This is my own voice, or its owner recorded the consent statement and agreed to this clone.
          </span>
        </label>
        <button type="button" onClick={() => void create()} disabled={!canCreate} className="mt-3 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#ff8a5b] to-[#fe6e58] px-4 h-10 text-sm font-semibold text-white disabled:opacity-50">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}
          {busy ? "Cloning…" : "Create cloned voice"}
        </button>
      </details>
    </section>
  );
}
