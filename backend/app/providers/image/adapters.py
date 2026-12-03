"""Image generation provider abstraction and Gemini/OpenAI/Mock adapters."""

from __future__ import annotations

import asyncio
import base64
import struct
import zlib
from dataclasses import dataclass
from typing import Protocol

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

SUPPORTED_ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "16:9": (1280, 720),
    "9:16": (720, 1280),
    "1:1": (1024, 1024),
}


@dataclass
class ImageGenerationResult:
    image_bytes: bytes
    file_extension: str
    mime_type: str
    width: int
    height: int
    provider: str
    model: str
    estimated_cost_usd: float


class ImageProviderAdapter(Protocol):
    provider_name: str
    supported_aspect_ratios: frozenset[str]

    async def generate_image(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        model: str,
        timeout_seconds: int = 120,
    ) -> ImageGenerationResult: ...


def make_deterministic_png(width: int, height: int, seed_text: str) -> bytes:
    """Create a valid RGB PNG image without external imaging libraries."""
    r_base = (sum(ord(c) for c in seed_text) * 37) % 180 + 40
    g_base = (sum(ord(c) for c in seed_text) * 73) % 180 + 40
    b_base = (sum(ord(c) for c in seed_text) * 19) % 180 + 50

    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0
        row_r = (r_base + (y * 40 // max(1, height))) % 256
        row_g = (g_base + (y * 60 // max(1, height))) % 256
        row_b = b_base
        raw_rows.extend(bytes((row_r, row_g, row_b)) * width)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return (
        b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    )


class MockImageAdapter:
    """Deterministic offline image generator producing valid PNG bytes."""

    provider_name = "mock"
    supported_aspect_ratios = frozenset({"16:9", "9:16", "1:1"})

    async def generate_image(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        model: str,
        timeout_seconds: int = 120,
    ) -> ImageGenerationResult:
        if aspect_ratio not in self.supported_aspect_ratios:
            raise ProviderExecutionError(
                f"Unsupported aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
            )
        w, h = {"16:9": (320, 180), "9:16": (180, 320), "1:1": (256, 256)}[aspect_ratio]
        png_bytes = make_deterministic_png(w, h, prompt)
        return ImageGenerationResult(
            image_bytes=png_bytes,
            file_extension="png",
            mime_type="image/png",
            width=w,
            height=h,
            provider=self.provider_name,
            model=model or "mock-image-v1",
            estimated_cost_usd=0.0,
        )


class GeminiImageAdapter:
    """Google Gemini / Imagen image generation adapter."""

    provider_name = "gemini"
    supported_aspect_ratios = frozenset({"16:9", "9:16", "1:1"})

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError("GEMINI_API_KEY is missing.", code="MISSING_API_KEY")
        self._client = genai.Client(api_key=api_key)

    async def generate_image(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        model: str,
        timeout_seconds: int = 120,
    ) -> ImageGenerationResult:
        if aspect_ratio not in self.supported_aspect_ratios:
            raise ProviderExecutionError(
                f"Gemini Imagen does not support aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
            )
        op_name = "models.generate_images"
        start_time = 0.0
        try:
            normalized = model.strip().lower()
            if "nano-banana" in normalized:
                op_name = "interactions.create"
                interaction_input = f"{prompt}\n\nAspect ratio: {aspect_ratio}."
                start_time = log_gemini_request(
                    operation=op_name,
                    model=model,
                    payload={"input": interaction_input, "aspect_ratio": aspect_ratio},
                )
                resp = await asyncio.wait_for(
                    self._client.aio.interactions.create(
                        model=model,
                        input=interaction_input,
                    ),
                    timeout=timeout_seconds,
                )
                out_img = getattr(resp, "output_image", None)
                raw_data = getattr(out_img, "data", None) if out_img else None
                if not raw_data:
                    raise ProviderExecutionError(
                        "Gemini returned no image bytes.",
                        code="EMPTY_IMAGE_RESPONSE",
                        status_code=502,
                    )
                img_bytes = (
                    base64.b64decode(raw_data) if isinstance(raw_data, str) else bytes(raw_data)
                )
                mime_type = str(getattr(out_img, "mime_type", "") or "image/jpeg")
            elif normalized.startswith("gemini-"):
                op_name = "models.generate_content"
                gen_config = types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
                )
                start_time = log_gemini_request(
                    operation=op_name,
                    model=model,
                    payload={"contents": prompt, "config": gen_config},
                )
                resp = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=gen_config,
                    ),
                    timeout=timeout_seconds,
                )
                candidates = getattr(resp, "candidates", None) or []
                parts = (
                    getattr(getattr(candidates[0], "content", None), "parts", None) or []
                    if candidates
                    else []
                )
                img_part = next(
                    (
                        p.inline_data
                        for p in parts
                        if getattr(p, "inline_data", None) and getattr(p.inline_data, "data", None)
                    ),
                    None,
                )
                if not img_part:
                    raise ProviderExecutionError(
                        "Gemini returned no image bytes.",
                        code="EMPTY_IMAGE_RESPONSE",
                        status_code=502,
                    )
                img_bytes = bytes(img_part.data)
                mime_type = str(getattr(img_part, "mime_type", "") or "image/png")
            else:
                op_name = "models.generate_images"
                img_config = types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio=aspect_ratio,
                )
                start_time = log_gemini_request(
                    operation=op_name,
                    model=model,
                    payload={"prompt": prompt, "config": img_config},
                )
                resp = await asyncio.wait_for(
                    self._client.aio.models.generate_images(
                        model=model,
                        prompt=prompt,
                        config=img_config,
                    ),
                    timeout=timeout_seconds,
                )
                generated = getattr(resp, "generated_images", None) or []
                if not generated or not getattr(generated[0], "image", None):
                    raise ProviderExecutionError(
                        "Gemini returned no image bytes.",
                        code="EMPTY_IMAGE_RESPONSE",
                        status_code=502,
                    )
                img_bytes = generated[0].image.image_bytes
                mime_type = "image/png"
            log_gemini_response(
                operation=op_name,
                model=model,
                start_time=start_time,
                delivered={"mime_type": mime_type, "image_bytes": len(img_bytes)},
            )
            ext = "jpg" if "jpeg" in mime_type else ("webp" if "webp" in mime_type else "png")
        except TimeoutError as exc:
            log_gemini_error(operation=op_name, model=model, start_time=start_time, error=exc)
            raise ProviderExecutionError(
                f"Gemini image generation timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except genai_errors.APIError as exc:
            log_gemini_error(operation=op_name, model=model, start_time=start_time, error=exc)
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
            if code == 429:
                raise ProviderExecutionError(
                    "Gemini image quota/rate limit exceeded.",
                    code="RATE_LIMIT_EXCEEDED",
                    status_code=429,
                    retryable=True,
                ) from exc
            raise ProviderExecutionError(
                f"Gemini image error ({code}): {exc}",
                code="IMAGE_GENERATION_FAILED",
                status_code=502,
                retryable=code >= 500,
            ) from exc

        w, h = SUPPORTED_ASPECT_RATIOS[aspect_ratio]
        return ImageGenerationResult(
            image_bytes=img_bytes,
            file_extension=ext,
            mime_type=mime_type,
            width=w,
            height=h,
            provider=self.provider_name,
            model=model,
            estimated_cost_usd=0.03,
        )


class OpenAIImageAdapter:
    """OpenAI Image generation adapter."""

    provider_name = "openai"
    supported_aspect_ratios = frozenset({"16:9", "9:16", "1:1"})

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError("OPENAI_API_KEY is missing.", code="MISSING_API_KEY")
        self._api_key = api_key

    async def generate_image(
        self,
        *,
        prompt: str,
        aspect_ratio: str,
        model: str,
        timeout_seconds: int = 120,
    ) -> ImageGenerationResult:
        if aspect_ratio not in self.supported_aspect_ratios:
            raise ProviderExecutionError(
                f"OpenAI image generator does not support aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
            )
        size_map = {"16:9": "1536x1024", "9:16": "1024x1536", "1:1": "1024x1024"}
        size = size_map[aspect_ratio]
        w, h = (int(x) for x in size.split("x"))

        client = AsyncOpenAI(api_key=self._api_key, timeout=float(timeout_seconds))
        try:
            resp = await client.images.generate(
                model=model or "gpt-image-2",
                prompt=prompt,
                size=size,
                n=1,
            )
        except openai.APITimeoutError as exc:
            raise ProviderExecutionError(
                f"OpenAI image timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except openai.AuthenticationError as exc:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY was rejected.", code="INVALID_API_KEY"
            ) from exc
        except openai.RateLimitError as exc:
            raise ProviderExecutionError(
                "OpenAI image rate limit exceeded.",
                code="RATE_LIMIT_EXCEEDED",
                status_code=429,
                retryable=True,
            ) from exc
        except Exception as exc:
            raise ProviderExecutionError(
                f"OpenAI image generation failed: {exc}",
                code="IMAGE_GENERATION_FAILED",
                status_code=502,
            ) from exc
        finally:
            await client.close()

        b64 = resp.data[0].b64_json if resp.data else None
        if not b64:
            raise ProviderExecutionError(
                "OpenAI returned no image payload.",
                code="EMPTY_IMAGE_RESPONSE",
                status_code=502,
            )
        return ImageGenerationResult(
            image_bytes=base64.b64decode(b64),
            file_extension="png",
            mime_type="image/png",
            width=w,
            height=h,
            provider=self.provider_name,
            model=model or "gpt-image-2",
            estimated_cost_usd=0.04,
        )


def build_image_adapter(settings: Settings, provider: str) -> ImageProviderAdapter:
    normalized = (provider or "").strip().lower()
    if normalized == "mock":
        return MockImageAdapter()
    if normalized == "gemini":
        return GeminiImageAdapter(settings.get_provider_api_key("gemini") or "")
    if normalized == "openai":
        return OpenAIImageAdapter(settings.get_provider_api_key("openai") or "")
    raise ProviderConfigurationError(
        f"Image provider '{provider}' is not supported.",
        code="UNSUPPORTED_IMAGE_PROVIDER",
        recovery_hint="Configure IMAGE_PROVIDER as gemini, openai, or mock.",
    )
