"""Video generation provider abstraction: Gemini Omni (Interactions API) and mock."""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from typing import Any, Protocol

from google import genai

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.gemini.debug_log import (
    log_gemini_error,
    log_gemini_request,
    log_gemini_response,
)


@dataclass
class VideoGenerationResult:
    video_bytes: bytes
    file_extension: str
    mime_type: str
    width: int
    height: int
    duration_seconds: float
    provider: str
    model: str
    estimated_cost_usd: float


class VideoProviderAdapter(Protocol):
    provider_name: str
    supported_aspect_ratios: frozenset[str]
    min_duration_seconds: int
    max_duration_seconds: int
    supports_image_to_video: bool

    async def generate_video(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        duration_seconds: int,
        model: str,
        reference_image_bytes: bytes | None = None,
        timeout_seconds: int = 600,
    ) -> VideoGenerationResult: ...


def make_minimal_mp4_bytes() -> bytes:
    """Create a deterministic minimal MP4 container header for offline test fixtures."""
    ftyp = b"\x00\x00\x00\x14ftypisom\x00\x00\x02\x00isomiso2"
    free = b"\x00\x00\x00\x08free"
    mdat = b"\x00\x00\x00\x10mdatmockdata"
    return ftyp + free + mdat


class MockVideoAdapter:
    """Offline mock video adapter validating limits and returning MP4 bytes."""

    provider_name = "mock"
    supported_aspect_ratios = frozenset({"16:9", "9:16"})
    min_duration_seconds = 4
    max_duration_seconds = 8
    supports_image_to_video = True

    async def generate_video(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        duration_seconds: int,
        model: str,
        reference_image_bytes: bytes | None = None,
        timeout_seconds: int = 240,
    ) -> VideoGenerationResult:
        if aspect_ratio not in self.supported_aspect_ratios:
            raise ProviderExecutionError(
                f"Video provider does not support aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
                recovery_hint="Use Blender 3D animation or an AI image with camera motion instead.",
            )
        clamped = max(self.min_duration_seconds, min(self.max_duration_seconds, duration_seconds))
        w, h = (1280, 720) if aspect_ratio == "16:9" else (720, 1280)
        return VideoGenerationResult(
            video_bytes=make_minimal_mp4_bytes(),
            file_extension="mp4",
            mime_type="video/mp4",
            width=w,
            height=h,
            duration_seconds=float(clamped),
            provider=self.provider_name,
            model=model or "mock-video-v1",
            estimated_cost_usd=0.0,
        )


def sniff_image_mime(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


class GeminiVideoAdapter:
    """Gemini Omni video generation through the Interactions API (works with an API key).

    Produces animated clips with real motion, acting and lip-synced speech plus native audio
    (dialogue, ambience, SFX). Supports text-to-video and image-to-video, where the image is
    the scene keyframe so characters and style stay consistent across scenes.

    Veo's `models.generate_videos` is only available in Vertex (Enterprise) mode, so it cannot
    be called with a Gemini API key; Omni is the API-key video model.
    """

    provider_name = "gemini"
    supported_aspect_ratios = frozenset({"16:9", "9:16"})
    min_duration_seconds = 3
    max_duration_seconds = 10
    supports_image_to_video = True
    produces_audio = True

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError("GEMINI_API_KEY is missing.", code="MISSING_API_KEY")
        self._client = genai.Client(api_key=api_key)

    async def generate_video(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        duration_seconds: int,
        model: str,
        reference_image_bytes: bytes | None = None,
        timeout_seconds: int = 600,
        resolution: str = "720p",
    ) -> VideoGenerationResult:
        if aspect_ratio not in self.supported_aspect_ratios:
            raise ProviderExecutionError(
                f"Gemini Omni does not support aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
            )
        clamped = max(self.min_duration_seconds, min(self.max_duration_seconds, duration_seconds))
        if reference_image_bytes:
            video_input: Any = [
                {
                    "type": "image",
                    "data": base64.b64encode(reference_image_bytes).decode(),
                    "mime_type": sniff_image_mime(reference_image_bytes),
                },
                {"type": "text", "text": prompt},
            ]
        else:
            video_input = prompt
        start_time = log_gemini_request(
            operation="interactions.create(video)",
            model=model,
            payload={
                "prompt": prompt,
                "duration": clamped,
                "aspect_ratio": aspect_ratio,
                "image_to_video": bool(reference_image_bytes),
            },
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max(60, timeout_seconds)
        try:
            # Newer Omni releases (1.2+) are only served on v1beta.
            # Omni releases are served on v1beta (the default version 404s for them).
            extra = {"api_version": "v1beta"} if "omni" in model else {}
            it = await self._client.aio.interactions.create(
                model=model,
                input=video_input,
                response_format={
                    "type": "video",
                    "aspect_ratio": aspect_ratio,
                    "duration": f"{clamped}s",
                    "resolution": resolution,
                    "delivery": "inline",
                },
                background=True,
                **extra,
            )
            while str(getattr(it, "status", "")).lower() not in _TERMINAL_STATES:
                if loop.time() > deadline:
                    raise TimeoutError()
                await asyncio.sleep(4)
                it = await self._client.aio.interactions.get(it.id, **extra)
        except TimeoutError as exc:
            log_gemini_error(
                operation="interactions.create(video)",
                model=model,
                start_time=start_time,
                error=exc,
            )
            raise ProviderExecutionError(
                f"Gemini Omni video timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except ProviderExecutionError:
            raise
        except Exception as exc:  # SDK raises its own error hierarchy for HTTP failures
            log_gemini_error(
                operation="interactions.create(video)",
                model=model,
                start_time=start_time,
                error=exc,
            )
            msg = str(exc)
            status = getattr(exc, "status_code", None) or 502
            raise ProviderExecutionError(
                f"Gemini Omni video failed: {msg[:300]}",
                code="RATE_LIMIT_EXCEEDED" if status == 429 else "VIDEO_GENERATION_FAILED",
                status_code=502,
                retryable=status in (429, 500, 502, 503, 504),
            ) from exc

        status_txt = str(getattr(it, "status", "")).lower()
        out_video = getattr(it, "output_video", None)
        raw = getattr(out_video, "data", None) if out_video is not None else None
        if status_txt != "completed" or not raw:
            errs = getattr(it, "errors", None) or []
            codes = {str(getattr(e, "code", "") or "").upper() for e in errs}
            detail = "; ".join(
                f"{getattr(e, 'code', '')}: {getattr(e, 'message', '')}" for e in errs
            )
            log_gemini_error(
                operation="interactions.create(video)",
                model=model,
                start_time=start_time,
                error=RuntimeError(f"status={status_txt}; {detail or 'no error detail'}"),
            )
            if codes & {"RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED"}:
                raise ProviderExecutionError(
                    f"Gemini Omni is rate-limited or busy ({detail[:200]}).",
                    code="RATE_LIMIT_EXCEEDED",
                    status_code=429,
                    retryable=True,
                )
            raise ProviderExecutionError(
                f"Gemini Omni returned no video (status={status_txt or 'unknown'}"
                + (f"; {detail[:200]}" if detail else "; possibly blocked by safety filters")
                + ").",
                code="EMPTY_VIDEO_RESPONSE",
                status_code=502,
                retryable=status_txt != "completed",
            )
        video_bytes = base64.b64decode(raw) if isinstance(raw, str) else bytes(raw)
        log_gemini_response(
            operation="interactions.create(video)",
            model=model,
            start_time=start_time,
            delivered={"bytes": len(video_bytes), "duration": clamped},
        )
        w, h = (1280, 720) if aspect_ratio == "16:9" else (720, 1280)
        return VideoGenerationResult(
            video_bytes=video_bytes,
            file_extension="mp4",
            mime_type="video/mp4",
            width=w,
            height=h,
            duration_seconds=float(clamped),
            provider=self.provider_name,
            model=str(getattr(it, "model", None) or model),
            estimated_cost_usd=round(0.15 * clamped, 4),
        )


_TERMINAL_STATES = frozenset({"completed", "failed", "cancelled", "incomplete"})


def build_video_adapter(settings: Settings, provider: str) -> VideoProviderAdapter:
    normalized = (provider or "").strip().lower()
    if normalized == "mock":
        return MockVideoAdapter()
    if normalized == "gemini":
        return GeminiVideoAdapter(settings.get_provider_api_key("gemini") or "")
    raise ProviderConfigurationError(
        f"Video provider '{provider}' does not support AI video generation.",
        code="UNSUPPORTED_VIDEO_PROVIDER",
        recovery_hint="Set VIDEO_PROVIDER=gemini (Veo).",
    )
