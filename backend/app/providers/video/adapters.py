"""Video generation provider abstraction and Gemini Veo / Mock adapters."""

from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass
from typing import Protocol

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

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


def veo_duration_for_model(model: str, requested: int) -> int:
    """Snap a requested clip length onto what each Veo generation accepts.

    Veo 2 takes 5-8 s; Veo 3.x takes only 4, 6 or 8 s. Sending anything else fails the call.
    """
    name = (model or "").lower()
    if "veo-3" in name or "veo3" in name:
        return min((4, 6, 8), key=lambda d: (abs(d - requested), -d))
    return max(5, min(8, int(requested)))


def sniff_image_mime(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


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

        clamped = veo_duration_for_model(model, duration_seconds)
        kwargs: dict = {
            "model": model,
            "prompt": prompt,
            "config": types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                duration_seconds=clamped,
            ),
        }
        if reference_image_bytes is not None:
            kwargs["image"] = types.Image(
                image_bytes=reference_image_bytes,
                mime_type=sniff_image_mime(reference_image_bytes),
            )

        start_time = log_gemini_request(
            operation="models.generate_videos",
            model=model,
            payload={
                "prompt": prompt,
                "config": kwargs["config"],
                "has_reference_image": reference_image_bytes is not None,
            },
        )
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
            log_gemini_error(
                operation="models.generate_videos",
                model=model,
                start_time=start_time,
                error=exc,
            )
            raise ProviderExecutionError(
                f"Video generation timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
                recovery_hint="Retry or switch this scene to Blender 3D / image-with-motion.",
            ) from exc
        except genai_errors.APIError as exc:
            log_gemini_error(
                operation="models.generate_videos",
                model=model,
                start_time=start_time,
                error=exc,
            )
            code = getattr(exc, "code", 500) or 500
            if code == 402:
                raise ProviderExecutionError(
                    "Google AI Studio prepayment credits are depleted (402 RESOURCE_EXHAUSTED).",
                    code="QUOTA_EXCEEDED",
                    status_code=402,
                    retryable=False,
                    recovery_hint="Top up Google AI Studio billing/credits for GEMINI_API_KEY.",
                ) from exc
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
        log_gemini_response(
            operation="models.generate_videos",
            model=model,
            start_time=start_time,
            delivered={
                "mime_type": "video/mp4",
                "video_bytes": len(video_bytes),
                "width": w,
                "height": h,
                "duration_seconds": float(clamped),
            },
        )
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


def _image_mime_from_bytes(image_bytes: bytes) -> str:
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


class RunwayVideoAdapter:
    """Runway ML REST adapter supporting text-to-video and image-to-video polling."""

    provider_name = "runway"
    supported_aspect_ratios = frozenset({"16:9", "9:16"})
    min_duration_seconds = 5
    max_duration_seconds = 10
    supports_image_to_video = True
    _BASE_URL = "https://api.dev.runwayml.com/v1"

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError("RUNWAY_API_KEY is missing.", code="MISSING_API_KEY")
        self._api_key = api_key.strip()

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
                f"Runway does not support aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
                recovery_hint="Use Blender 3D animation or an AI image with Ken Burns motion.",
            )

        dur = 10 if duration_seconds >= 8 else 5
        ratio = "1280:720" if aspect_ratio == "16:9" else "720:1280"
        w, h = (1280, 720) if aspect_ratio == "16:9" else (720, 1280)
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "X-Runway-Version": "2024-11-06",
            "Content-Type": "application/json",
        }
        body: dict = {
            "promptText": prompt,
            "model": model or "gen4_turbo",
            "ratio": ratio,
            "duration": dur,
        }
        endpoint = "/text_to_video"
        if reference_image_bytes is not None:
            mime = _image_mime_from_bytes(reference_image_bytes)
            b64 = base64.b64encode(reference_image_bytes).decode("ascii")
            body["promptImage"] = f"data:{mime};base64,{b64}"
            endpoint = "/image_to_video"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                create_resp = await client.post(
                    f"{self._BASE_URL}{endpoint}",
                    headers=headers,
                    json=body,
                )
                if create_resp.status_code == 429:
                    raise ProviderExecutionError(
                        "Runway video generation quota exceeded.",
                        code="QUOTA_EXCEEDED",
                        status_code=429,
                        retryable=True,
                        recovery_hint="Switch scene to AI image with Ken Burns motion or retry later.",
                    )
                if create_resp.status_code >= 400:
                    raise ProviderExecutionError(
                        f"Runway video API error ({create_resp.status_code}): {create_resp.text[:300]}",
                        code="VIDEO_GENERATION_FAILED",
                        status_code=502,
                    )
                task_id = create_resp.json().get("id")
                if not task_id:
                    raise ProviderExecutionError(
                        "Runway API did not return a task id.",
                        code="EMPTY_VIDEO_RESPONSE",
                        status_code=502,
                    )

                elapsed = 0.0
                download_url: str | None = None
                while elapsed < float(timeout_seconds):
                    await asyncio.sleep(5)
                    elapsed += 5.0
                    poll = await client.get(f"{self._BASE_URL}/tasks/{task_id}", headers=headers)
                    if poll.status_code >= 400:
                        raise ProviderExecutionError(
                            f"Runway task poll error ({poll.status_code}).",
                            code="VIDEO_GENERATION_FAILED",
                            status_code=502,
                        )
                    pdata = poll.json()
                    status = str(pdata.get("status") or "").upper()
                    if status == "SUCCEEDED":
                        outputs = pdata.get("output") or []
                        download_url = outputs[0] if outputs else None
                        break
                    if status in {"FAILED", "CANCELLED"}:
                        raise ProviderExecutionError(
                            f"Runway task failed: {pdata.get('failure') or status}",
                            code="VIDEO_GENERATION_FAILED",
                            status_code=502,
                        )

                if not download_url:
                    raise ProviderExecutionError(
                        f"Runway video generation timed out after {timeout_seconds}s.",
                        code="PROVIDER_TIMEOUT",
                        status_code=504,
                        retryable=True,
                    )

                dl = await client.get(download_url, timeout=60.0)
                if dl.status_code >= 400 or not dl.content:
                    raise ProviderExecutionError(
                        "Failed to download generated Runway MP4 asset.",
                        code="EMPTY_VIDEO_RESPONSE",
                        status_code=502,
                    )
                return VideoGenerationResult(
                    video_bytes=dl.content,
                    file_extension="mp4",
                    mime_type="video/mp4",
                    width=w,
                    height=h,
                    duration_seconds=float(dur),
                    provider=self.provider_name,
                    model=model or "gen4_turbo",
                    estimated_cost_usd=round(dur * 0.05, 4),
                )
        except httpx.TimeoutException as exc:
            raise ProviderExecutionError(
                f"Runway video request timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc


def build_video_adapter(settings: Settings, provider: str) -> VideoProviderAdapter:
    normalized = (provider or "").strip().lower()
    if normalized == "mock":
        return MockVideoAdapter()
    if normalized == "gemini":
        return GeminiVideoAdapter(settings.get_provider_api_key("gemini") or "")
    if normalized == "runway":
        return RunwayVideoAdapter(settings.get_provider_api_key("runway") or "")
    raise ProviderConfigurationError(
        f"Video provider '{provider}' does not support AI video generation.",
        code="UNSUPPORTED_VIDEO_PROVIDER",
        recovery_hint="Use 'gemini' (Veo) or 'runway' (Gen-4), or animate a scene image with Ken Burns motion.",
    )
