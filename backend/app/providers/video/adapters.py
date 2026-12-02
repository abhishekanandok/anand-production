"""Video generation provider abstraction and Gemini Veo / Mock adapters."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError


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
        timeout_seconds: int = 240,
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


class GeminiVideoAdapter:
    """Google Gemini Veo adapter supporting text-to-video and image-to-video polling."""

    provider_name = "gemini"
    supported_aspect_ratios = frozenset({"16:9", "9:16"})
    min_duration_seconds = 4
    max_duration_seconds = 8
    supports_image_to_video = True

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
        timeout_seconds: int = 240,
    ) -> VideoGenerationResult:
        if aspect_ratio not in self.supported_aspect_ratios:
            raise ProviderExecutionError(
                f"Gemini Veo does not support aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
                recovery_hint="Use Blender 3D animation or generated image with motion.",
            )

        clamped = max(self.min_duration_seconds, min(self.max_duration_seconds, duration_seconds))
        kwargs: dict = {
            "model": model,
            "prompt": prompt,
            "config": types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                duration_seconds=clamped,
            ),
        }
        if reference_image_bytes is not None:
            kwargs["image"] = types.Image(image_bytes=reference_image_bytes, mime_type="image/png")

        try:
            operation = await asyncio.wait_for(
                self._client.aio.models.generate_videos(**kwargs),
                timeout=timeout_seconds,
            )
            elapsed = 0
            while not operation.done:
                if elapsed >= timeout_seconds:
                    raise TimeoutError()
                await asyncio.sleep(5)
                elapsed += 5
                operation = await self._client.aio.operations.get(operation)
        except TimeoutError as exc:
            raise ProviderExecutionError(
                f"Video generation timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
                recovery_hint="Retry or switch this scene to Blender 3D / image-with-motion.",
            ) from exc
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", 500) or 500
            if code == 429:
                raise ProviderExecutionError(
                    "Video provider quota exceeded.",
                    code="QUOTA_EXCEEDED",
                    status_code=429,
                    retryable=True,
                    recovery_hint="Use Blender 3D animation or generated images with camera movement.",
                ) from exc
            raise ProviderExecutionError(
                f"Gemini video error ({code}): {exc}",
                code="VIDEO_GENERATION_FAILED",
                status_code=502,
            ) from exc

        gen_videos = getattr(getattr(operation, "response", None), "generated_videos", None) or []
        if not gen_videos:
            raise ProviderExecutionError(
                "Video generation completed without returning a video file.",
                code="EMPTY_VIDEO_RESPONSE",
                status_code=502,
            )
        video_obj = gen_videos[0].video
        video_bytes = await self._client.aio.files.download(file=video_obj)
        w, h = (1280, 720) if aspect_ratio == "16:9" else (720, 1280)
        return VideoGenerationResult(
            video_bytes=video_bytes,
            file_extension="mp4",
            mime_type="video/mp4",
            width=w,
            height=h,
            duration_seconds=float(clamped),
            provider=self.provider_name,
            model=model,
            estimated_cost_usd=round(clamped * 0.20, 4),
        )


def build_video_adapter(settings: Settings, provider: str) -> VideoProviderAdapter:
    normalized = (provider or "").strip().lower()
    if normalized == "mock":
        return MockVideoAdapter()
    if normalized == "gemini":
        return GeminiVideoAdapter(settings.get_provider_api_key("gemini") or "")
    raise ProviderConfigurationError(
        f"Video provider '{provider}' does not support AI video generation.",
        code="UNSUPPORTED_VIDEO_PROVIDER",
        recovery_hint="Use 'gemini' (Veo) or switch this scene to Blender 3D or AI Image with motion.",
    )
