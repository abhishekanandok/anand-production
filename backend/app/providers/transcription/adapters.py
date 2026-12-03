"""Speech transcription and word-level audio alignment adapters (Whisper / Mock)."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import openai
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from openai import AsyncOpenAI

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.gemini.debug_log import (
    log_gemini_error,
    log_gemini_request,
    log_gemini_response,
)


@dataclass
class WordTiming:
    word: str
    start: float
    end: float


@dataclass
class TranscriptionSegment:
    start: float
    end: float
    text: str
    words: list[WordTiming] = field(default_factory=list)


@dataclass
class TranscriptionResult:
    text: str
    language: str
    duration_seconds: float
    segments: list[TranscriptionSegment]
    words: list[WordTiming]
    provider: str
    model: str
    estimated_cost_usd: float


class TranscriptionAdapter(Protocol):
    provider_name: str

    async def transcribe_with_words(
        self,
        *,
        audio_path: Path,
        model: str,
        language_hint: str | None = None,
        text_hint: str | None = None,
        duration_hint: float | None = None,
        timeout_seconds: int = 120,
    ) -> TranscriptionResult: ...


def build_even_word_timings(
    text: str, duration_seconds: float, offset: float = 0.0
) -> list[WordTiming]:
    """Derive clean non-overlapping word timings when only clip duration + text are available."""
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    total_dur = max(0.4, float(duration_seconds or len(words) * 0.42))
    step = total_dur / len(words)
    timings: list[WordTiming] = []
    for idx, word in enumerate(words):
        start = round(offset + idx * step, 3)
        end = round(offset + (idx + 1) * step, 3)
        timings.append(WordTiming(word=word, start=start, end=end))
    return timings


class MockTranscriptionAdapter:
    """Deterministic offline word-level alignment adapter for automated CI tests."""

    provider_name = "mock"

    async def transcribe_with_words(
        self,
        *,
        audio_path: Path,
        model: str,
        language_hint: str | None = None,
        text_hint: str | None = None,
        duration_hint: float | None = None,
        timeout_seconds: int = 120,
    ) -> TranscriptionResult:
        if not audio_path.exists():
            raise ProviderExecutionError(
                f"Audio file missing for transcription: {audio_path.name}",
                code="MISSING_AUDIO_FILE",
                status_code=404,
            )
        text = (text_hint or "Welcome to AI Creator Studio documentary production.").strip()
        dur = float(duration_hint or max(2.0, len(text.split()) * 0.42))
        words = build_even_word_timings(text, dur, offset=0.0)
        seg = TranscriptionSegment(start=0.0, end=round(dur, 3), text=text, words=words)
        return TranscriptionResult(
            text=text,
            language=language_hint or "Hinglish",
            duration_seconds=round(dur, 3),
            segments=[seg],
            words=words,
            provider=self.provider_name,
            model=model or "mock-whisper-v1",
            estimated_cost_usd=0.0,
        )


class OpenAIWhisperAdapter:
    """OpenAI Whisper transcription adapter extracting word-level timestamps."""

    provider_name = "whisper"

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is required for Whisper word-level audio alignment.",
                code="MISSING_API_KEY",
                recovery_hint="Set OPENAI_API_KEY in .env or switch TRANSCRIPTION_PROVIDER.",
            )
        self._api_key = api_key.strip()

    async def transcribe_with_words(
        self,
        *,
        audio_path: Path,
        model: str,
        language_hint: str | None = None,
        text_hint: str | None = None,
        duration_hint: float | None = None,
        timeout_seconds: int = 120,
    ) -> TranscriptionResult:
        if not audio_path.exists():
            raise ProviderExecutionError(
                f"Audio file missing for Whisper alignment: {audio_path.name}",
                code="MISSING_AUDIO_FILE",
                status_code=404,
            )
        lang_code = None
        if language_hint:
            low = language_hint.lower()
            if low == "english":
                lang_code = "en"
            elif low == "hindi":
                lang_code = "hi"

        client = AsyncOpenAI(api_key=self._api_key, timeout=float(timeout_seconds))
        try:
            with open(audio_path, "rb") as fh:
                kwargs: dict[str, Any] = {
                    "model": model or "whisper-1",
                    "file": fh,
                    "response_format": "verbose_json",
                    "timestamp_granularities": ["word", "segment"],
                }
                if lang_code:
                    kwargs["language"] = lang_code
                if text_hint:
                    kwargs["prompt"] = text_hint[:200]
                resp = await client.audio.transcriptions.create(**kwargs)
        except openai.APITimeoutError as exc:
            raise ProviderExecutionError(
                f"Whisper alignment timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except openai.AuthenticationError as exc:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY was rejected by Whisper API.",
                code="INVALID_API_KEY",
            ) from exc
        except Exception as exc:
            raise ProviderExecutionError(
                f"Whisper transcription failed: {exc}",
                code="TRANSCRIPTION_FAILED",
                status_code=502,
            ) from exc
        finally:
            await client.close()

        raw_words = getattr(resp, "words", None) or []
        words = [
            WordTiming(
                word=str(
                    getattr(w, "word", "") or (w.get("word") if isinstance(w, dict) else "")
                ).strip(),
                start=round(
                    float(
                        getattr(w, "start", 0.0) if not isinstance(w, dict) else w.get("start", 0.0)
                    ),
                    3,
                ),
                end=round(
                    float(getattr(w, "end", 0.0) if not isinstance(w, dict) else w.get("end", 0.0)),
                    3,
                ),
            )
            for w in raw_words
            if str(getattr(w, "word", "") or (w.get("word") if isinstance(w, dict) else "")).strip()
        ]

        raw_segments = getattr(resp, "segments", None) or []
        segments: list[TranscriptionSegment] = []
        for s in raw_segments:
            st = float(getattr(s, "start", 0.0) if not isinstance(s, dict) else s.get("start", 0.0))
            en = float(getattr(s, "end", 0.0) if not isinstance(s, dict) else s.get("end", 0.0))
            tx = str(
                getattr(s, "text", "") if not isinstance(s, dict) else s.get("text", "")
            ).strip()
            seg_words = [w for w in words if st - 0.05 <= w.start <= en + 0.05]
            segments.append(
                TranscriptionSegment(start=round(st, 3), end=round(en, 3), text=tx, words=seg_words)
            )

        text_out = str(getattr(resp, "text", "") or text_hint or "").strip()
        dur = float(
            getattr(resp, "duration", 0.0) or duration_hint or (words[-1].end if words else 2.0)
        )
        if not words and text_out:
            words = build_even_word_timings(text_out, dur)
        if not segments and text_out:
            segments = [
                TranscriptionSegment(start=0.0, end=round(dur, 3), text=text_out, words=words)
            ]

        # Whisper API costs $0.006 per minute
        est_cost = round((dur / 60.0) * 0.006, 6)
        return TranscriptionResult(
            text=text_out,
            language=str(getattr(resp, "language", "") or language_hint or "Hinglish"),
            duration_seconds=round(dur, 3),
            segments=segments,
            words=words,
            provider=self.provider_name,
            model=model or "whisper-1",
            estimated_cost_usd=est_cost,
        )


class GeminiTranscriptionAdapter:
    """Google Gemini audio transcription and word-level timing adapter using GEMINI_API_KEY."""

    provider_name = "gemini"

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError(
                "GEMINI_API_KEY is required for Gemini audio alignment.",
                code="MISSING_API_KEY",
                recovery_hint="Set GEMINI_API_KEY in .env or switch TRANSCRIPTION_PROVIDER.",
            )
        self._client = genai.Client(api_key=api_key.strip())

    async def transcribe_with_words(
        self,
        *,
        audio_path: Path,
        model: str,
        language_hint: str | None = None,
        text_hint: str | None = None,
        duration_hint: float | None = None,
        timeout_seconds: int = 120,
    ) -> TranscriptionResult:
        if not audio_path.exists():
            raise ProviderExecutionError(
                f"Audio file missing for Gemini alignment: {audio_path.name}",
                code="MISSING_AUDIO_FILE",
                status_code=404,
            )
        ext = audio_path.suffix.lower()
        mime = (
            "audio/wav"
            if ext == ".wav"
            else (
                "audio/mp4" if ext == ".m4a" else ("audio/ogg" if ext == ".ogg" else "audio/mpeg")
            )
        )
        prompt = (
            "Transcribe this spoken audio accurately and return ONLY JSON matching "
            '{"text": string, "duration": number, "words": [{"word": string, "start": number, "end": number}]}. '
            f"Language hint: {language_hint or 'Hinglish'}. "
            + (f"Transcript hint: {text_hint[:300]}" if text_hint else "")
        )
        chosen_model = model or "gemini-3.8-flash"
        config = types.GenerateContentConfig(response_mime_type="application/json")
        audio_bytes = audio_path.read_bytes()
        audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=mime)
        start_time = log_gemini_request(
            operation="models.generate_content (transcription)",
            model=chosen_model,
            payload={"contents": [prompt, audio_part], "config": config},
        )
        try:
            resp = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=chosen_model,
                    contents=[prompt, audio_part],
                    config=config,
                ),
                timeout=timeout_seconds,
            )
            log_gemini_response(
                operation="models.generate_content (transcription)",
                model=chosen_model,
                start_time=start_time,
                delivered={"text": getattr(resp, "text", None)},
            )
        except TimeoutError as exc:
            log_gemini_error(
                operation="models.generate_content (transcription)",
                model=chosen_model,
                start_time=start_time,
                error=exc,
            )
            raise ProviderExecutionError(
                f"Gemini audio alignment timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except genai_errors.APIError as exc:
            log_gemini_error(
                operation="models.generate_content (transcription)",
                model=chosen_model,
                start_time=start_time,
                error=exc,
            )
            code = getattr(exc, "code", 500) or 500
            if code in (401, 403):
                raise ProviderConfigurationError(
                    "GEMINI_API_KEY was rejected.", code="INVALID_API_KEY"
                ) from exc
            if code == 402:
                raise ProviderExecutionError(
                    "Google AI Studio prepayment credits are depleted (402 RESOURCE_EXHAUSTED).",
                    code="QUOTA_EXCEEDED",
                    status_code=402,
                    retryable=False,
                    recovery_hint="Top up Google AI Studio billing/credits for GEMINI_API_KEY.",
                ) from exc
            raise ProviderExecutionError(
                f"Gemini audio alignment failed ({code}): {exc}",
                code="TRANSCRIPTION_FAILED",
                status_code=502,
            ) from exc

        payload: dict[str, Any] = {}
        try:
            payload = json.loads(getattr(resp, "text", "") or "{}")
        except Exception:
            payload = {}
        text_out = str(payload.get("text") or text_hint or "").strip()
        raw_words = payload.get("words") or []
        words = [
            WordTiming(
                word=str(w.get("word") or "").strip(),
                start=round(float(w.get("start") or 0.0), 3),
                end=round(float(w.get("end") or 0.0), 3),
            )
            for w in raw_words
            if isinstance(w, dict) and str(w.get("word") or "").strip()
        ]
        dur = float(payload.get("duration") or duration_hint or (words[-1].end if words else 2.0))
        if not words and text_out:
            words = build_even_word_timings(text_out, dur)
        segments = (
            [TranscriptionSegment(start=0.0, end=round(dur, 3), text=text_out, words=words)]
            if text_out
            else []
        )
        return TranscriptionResult(
            text=text_out,
            language=language_hint or "Hinglish",
            duration_seconds=round(dur, 3),
            segments=segments,
            words=words,
            provider=self.provider_name,
            model=chosen_model,
            estimated_cost_usd=0.001,
        )


def build_transcription_adapter(
    settings: Settings, provider: str | None = None
) -> TranscriptionAdapter:
    norm = (provider or settings.transcription_provider or "whisper").strip().lower()
    if norm == "mock":
        return MockTranscriptionAdapter()
    if norm == "gemini":
        return GeminiTranscriptionAdapter(settings.get_provider_api_key("gemini") or "")
    if norm in {"whisper", "openai_whisper", "openai"}:
        return OpenAIWhisperAdapter(settings.get_provider_api_key("openai") or "")
    raise ProviderConfigurationError(
        f"Transcription provider '{norm}' is not supported.",
        code="UNSUPPORTED_TRANSCRIPTION_PROVIDER",
        recovery_hint="Set TRANSCRIPTION_PROVIDER to gemini, whisper, or mock.",
    )
