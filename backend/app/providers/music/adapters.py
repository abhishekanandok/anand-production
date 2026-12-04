"""Background music generation: Google Lyria (Interactions API, v1beta) and an offline mock."""

from __future__ import annotations

import asyncio
import base64
import io
import math
import struct
import wave
from dataclasses import dataclass
from typing import Protocol

from google import genai

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.gemini.debug_log import (
    log_gemini_error,
    log_gemini_request,
    log_gemini_response,
)

_TERMINAL_STATES = frozenset({"completed", "failed", "cancelled", "incomplete"})


@dataclass
class MusicGenerationResult:
    audio_bytes: bytes
    file_extension: str
    mime_type: str
    duration_seconds: float
    provider: str
    model: str
    estimated_cost_usd: float


class MusicProviderAdapter(Protocol):
    provider_name: str

    async def generate_music(
        self, *, prompt: str, model: str, timeout_seconds: int = 300
    ) -> MusicGenerationResult: ...


def _mock_music_wav(seconds: float = 30.0, sample_rate: int = 22050) -> bytes:
    """Quiet two-note loop: a valid, audible-but-soft WAV for offline tests."""
    frames = bytearray()
    total = int(seconds * sample_rate)
    for i in range(total):
        freq = 220.0 if (i // sample_rate) % 2 == 0 else 277.18
        val = int(1800 * math.sin(2 * math.pi * freq * i / sample_rate))
        frames += struct.pack("<h", val)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(bytes(frames))
    return buf.getvalue()


class MockMusicAdapter:
    provider_name = "mock"

    async def generate_music(
        self, *, prompt: str, model: str, timeout_seconds: int = 300
    ) -> MusicGenerationResult:
        return MusicGenerationResult(
            audio_bytes=_mock_music_wav(4.0),
            file_extension="wav",
            mime_type="audio/wav",
            duration_seconds=4.0,
            provider="mock",
            model=model or "mock-music-v1",
            estimated_cost_usd=0.0,
        )


class GeminiLyriaMusicAdapter:
    """Instrumental background score from Lyria 3 (about 30 s per clip; the renderer loops it)."""

    provider_name = "gemini"

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError("GEMINI_API_KEY is missing.", code="MISSING_API_KEY")
        self._client = genai.Client(api_key=api_key)

    async def generate_music(
        self, *, prompt: str, model: str, timeout_seconds: int = 300
    ) -> MusicGenerationResult:
        start = log_gemini_request(
            operation="interactions.create(music)", model=model, payload={"prompt": prompt}
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(60, timeout_seconds)
        try:
            it = await self._client.aio.interactions.create(
                model=model,
                input=prompt,
                response_format={"type": "audio", "mime_type": "audio/mp3"},
                background=True,
                api_version="v1beta",
            )
            while str(getattr(it, "status", "")).lower() not in _TERMINAL_STATES:
                if loop.time() > deadline:
                    raise TimeoutError()
                await asyncio.sleep(3)
                it = await self._client.aio.interactions.get(it.id, api_version="v1beta")
        except TimeoutError as exc:
            log_gemini_error(
                operation="interactions.create(music)", model=model, start_time=start, error=exc
            )
            raise ProviderExecutionError(
                "Lyria music generation timed out.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except Exception as exc:
            log_gemini_error(
                operation="interactions.create(music)", model=model, start_time=start, error=exc
            )
            raise ProviderExecutionError(
                f"Lyria music generation failed: {str(exc)[:300]}",
                code="MUSIC_GENERATION_FAILED",
                status_code=502,
                retryable=True,
            ) from exc

        out = getattr(it, "output_audio", None)
        raw = getattr(out, "data", None) if out is not None else None
        if not raw:
            raise ProviderExecutionError(
                "Lyria returned no audio.", code="EMPTY_AUDIO_RESPONSE", status_code=502
            )
        audio = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
        log_gemini_response(
            operation="interactions.create(music)",
            model=model,
            start_time=start,
            delivered={"bytes": len(audio)},
        )
        return MusicGenerationResult(
            audio_bytes=audio,
            file_extension="mp3",
            mime_type="audio/mpeg",
            duration_seconds=30.0,
            provider="gemini",
            model=model,
            estimated_cost_usd=0.04,
        )


def build_music_adapter(settings: Settings, provider: str | None = None) -> MusicProviderAdapter:
    norm = (provider or settings.music_provider or "gemini").strip().lower()
    if norm == "mock":
        return MockMusicAdapter()
    if norm == "gemini":
        return GeminiLyriaMusicAdapter(settings.get_provider_api_key("gemini") or "")
    raise ProviderConfigurationError(
        f"Music provider '{norm}' is not supported.",
        code="UNSUPPORTED_MUSIC_PROVIDER",
        recovery_hint="Set MUSIC_PROVIDER=gemini (Lyria).",
    )
