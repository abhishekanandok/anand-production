"""Google Gemini adapter implementing structured text, grounded research, and multimodal analysis."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.base import ProviderCallResult
from app.providers.gemini.debug_log import (
    log_gemini_error,
    log_gemini_request,
    log_gemini_response,
)
from app.providers.json_utils import parse_structured_response
from app.providers.pricing import estimate_text_cost_usd

_SEARCH_FALLBACK_MODELS: dict[str, str] = {
    "gemini-4-carbon": "gemini-3.8-flash",
    "gemini-2.5-pro": "gemini-3.8-flash",
    "gemini-2.5-flash": "gemini-3.8-flash",
}


def _extract_grounding_urls(response: Any) -> list[dict[str, str]]:
    """Extract verified web source URLs from Gemini Google Search grounding metadata."""
    grounding_urls: list[dict[str, str]] = []
    seen: set[str] = set()
    for cand in getattr(response, "candidates", None) or []:
        meta = getattr(cand, "grounding_metadata", None)
        for chunk in getattr(meta, "grounding_chunks", None) or []:
            web = getattr(chunk, "web", None)
            uri = getattr(web, "uri", None) if web else None
            title = getattr(web, "title", None) if web else None
            if uri and str(uri) not in seen:
                seen.add(str(uri))
                grounding_urls.append({"url": str(uri), "title": str(title or uri)})
    return grounding_urls


def _extract_usage_tokens(response: Any) -> tuple[int, int]:
    """Read prompt and candidate token counts from a Gemini response."""
    usage = getattr(response, "usage_metadata", None)
    in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)
    return in_tokens, out_tokens



_VIDEO_MIME_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
}

class GeminiAdapter:
    """Adapter for Google Gemini via google-genai SDK."""

    provider_name = "gemini"

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError(
                "GEMINI_API_KEY is missing.",
                code="MISSING_API_KEY",
                recovery_hint="Set GEMINI_API_KEY in .env.",
            )
        self._client = genai.Client(api_key=api_key)

    async def _call_gemini(
        self,
        *,
        model: str,
        contents: Any,
        config: types.GenerateContentConfig,
        timeout_seconds: int = 120,
    ) -> Any:
        """Execute a Gemini generate_content call with unified error handling."""
        start_time = log_gemini_request(
            operation="models.generate_content",
            model=model,
            payload={"contents": contents, "config": config},
        )
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                ),
                timeout=timeout_seconds,
            )
            in_tokens, out_tokens = _extract_usage_tokens(response)
            log_gemini_response(
                operation="models.generate_content",
                model=model,
                start_time=start_time,
                delivered={
                    "text": getattr(response, "text", None),
                    "grounding_urls": _extract_grounding_urls(response),
                    "usage": {
                        "input_tokens": in_tokens,
                        "output_tokens": out_tokens,
                    },
                },
            )
            return response
        except TimeoutError as exc:
            log_gemini_error(
                operation="models.generate_content",
                model=model,
                start_time=start_time,
                error=exc,
            )
            raise ProviderExecutionError(
                f"Gemini request timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
                recovery_hint="Increase REQUEST_TIMEOUT_SECONDS or retry.",
            ) from exc
        except genai_errors.APIError as exc:
            log_gemini_error(
                operation="models.generate_content",
                model=model,
                start_time=start_time,
                error=exc,
            )
            code = getattr(exc, "code", 500) or 500
            if code in (401, 403):
                raise ProviderConfigurationError(
                    "Gemini API key was rejected.",
                    code="INVALID_API_KEY",
                    recovery_hint="Verify GEMINI_API_KEY in .env.",
                ) from exc
            if code == 402:
                raise ProviderExecutionError(
                    "Google AI Studio prepayment credits are depleted (402 RESOURCE_EXHAUSTED).",
                    code="QUOTA_EXCEEDED",
                    status_code=402,
                    retryable=False,
                    recovery_hint="Top up Google AI Studio billing/credits for GEMINI_API_KEY, or configure an explicit fallback.",
                ) from exc
            if code == 429:
                raise ProviderExecutionError(
                    "Gemini rate limit exceeded.",
                    code="RATE_LIMIT_EXCEEDED",
                    status_code=429,
                    retryable=True,
                    recovery_hint="Wait briefly and retry, or configure an explicit fallback.",
                ) from exc
            if code == 404:
                raise ProviderConfigurationError(
                    f"Gemini model '{model}' was not found or is unsupported.",
                    code="UNSUPPORTED_MODEL",
                    recovery_hint="Verify the configured Gemini model name in .env.",
                ) from exc
            raise ProviderExecutionError(
                f"Gemini API error ({code}): {exc}",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=code >= 500,
            ) from exc
        except Exception as exc:
            log_gemini_error(
                operation="models.generate_content",
                model=model,
                start_time=start_time,
                error=exc,
            )
            raise ProviderExecutionError(
                f"Unexpected Gemini communication error: {type(exc).__name__}",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=True,
            ) from exc

    async def _invoke_and_parse(
        self,
        *,
        model: str,
        contents: Any,
        system_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool = False,
        temperature: float = 0.7,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult:
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
        }
        if enable_search:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
        else:
            config_kwargs["response_mime_type"] = "application/json"

        config = types.GenerateContentConfig(**config_kwargs)
        response = await self._call_gemini(
            model=model,
            contents=contents,
            config=config,
            timeout_seconds=timeout_seconds,
        )

        raw_text = getattr(response, "text", None)
        parsed = parse_structured_response(
            raw_text, response_schema, provider=self.provider_name, model=model
        )
        grounding_urls = _extract_grounding_urls(response)
        in_tokens, out_tokens = _extract_usage_tokens(response)

        return ProviderCallResult(
            content_text=raw_text or "",
            parsed_json=parsed,
            grounding_urls=grounding_urls,
            provider=self.provider_name,
            model=model,
            input_units=in_tokens,
            output_units=out_tokens,
            estimated_cost_usd=estimate_text_cost_usd(model, in_tokens, out_tokens),
        )

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool = False,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult:
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
        if enable_search:
            # Split Google Search grounding and JSON formatting so Gemini executes search tools cleanly
            # and returns real grounding_metadata URLs without schema-conflict stalls or timeouts.
            search_model = _SEARCH_FALLBACK_MODELS.get(model, model)
            search_config = types.GenerateContentConfig(
                system_instruction=(
                    f"{system_prompt}\nUse Google Search to verify facts, dates, people, "
                    "and cite concrete sources."
                ),
                temperature=0.3,
                tools=[types.Tool(google_search=types.GoogleSearch())],
            )
            search_response = await self._call_gemini(
                model=search_model,
                contents=user_prompt,
                config=search_config,
                timeout_seconds=timeout_seconds,
            )
            grounded_text = (getattr(search_response, "text", None) or "").strip()
            grounding_urls = _extract_grounding_urls(search_response)
            s_in, s_out = _extract_usage_tokens(search_response)

            if grounded_text:
                sources_block = "\n".join(
                    f"- {item['title']}: {item['url']}" for item in grounding_urls[:20]
                )
                structure_prompt = (
                    f"{user_prompt}\n\n"
                    f"Verified Google Search Findings:\n{grounded_text}\n\n"
                    + (
                        f"Google Search Grounding Sources:\n{sources_block}\n\n"
                        if sources_block
                        else ""
                    )
                    + f"Return ONLY valid JSON matching this JSON Schema:\n{schema_json}"
                )
                structured = await self._invoke_and_parse(
                    model=search_model,
                    contents=structure_prompt,
                    system_prompt=system_prompt,
                    response_schema=response_schema,
                    enable_search=False,
                    temperature=0.2,
                    timeout_seconds=timeout_seconds,
                )
                merged_urls = grounding_urls or structured.grounding_urls
                total_in = s_in + structured.input_units
                total_out = s_out + structured.output_units
                return ProviderCallResult(
                    content_text=structured.content_text,
                    parsed_json=structured.parsed_json,
                    grounding_urls=merged_urls,
                    provider=self.provider_name,
                    model=search_model,
                    input_units=total_in,
                    output_units=total_out,
                    estimated_cost_usd=estimate_text_cost_usd(search_model, total_in, total_out),
                )

            model = search_model

        full_prompt = (
            f"{user_prompt}\n\nReturn ONLY valid JSON matching this JSON Schema:\n{schema_json}"
        )
        return await self._invoke_and_parse(
            model=model,
            contents=full_prompt,
            system_prompt=system_prompt,
            response_schema=response_schema,
            enable_search=enable_search,
            temperature=0.4 if enable_search else 0.7,
            timeout_seconds=timeout_seconds,
        )

    async def _upload_and_wait_active(self, path: Path, *, timeout_seconds: int) -> Any:
        """Upload a large file via the Files API and wait until Gemini finishes processing it.

        Gemini rejects a file reference while its state is still PROCESSING, so long reference
        videos would fail without this wait.
        """
        uploaded = await asyncio.to_thread(self._client.files.upload, file=str(path))
        deadline = asyncio.get_running_loop().time() + max(60, timeout_seconds)
        while True:
            state = str(getattr(getattr(uploaded, "state", None), "name", "") or "").upper()
            if state in {"", "ACTIVE"}:
                return uploaded
            if state == "FAILED":
                raise ProviderExecutionError(
                    f"Gemini could not process uploaded video '{path.name}'.",
                    code="PROVIDER_FILE_PROCESSING_FAILED",
                    status_code=502,
                )
            if asyncio.get_running_loop().time() > deadline:
                raise ProviderExecutionError(
                    f"Timed out waiting for Gemini to process '{path.name}'.",
                    code="PROVIDER_TIMEOUT",
                    status_code=504,
                    retryable=True,
                )
            await asyncio.sleep(3.0)
            uploaded = await asyncio.to_thread(self._client.files.get, name=uploaded.name)

    async def analyze_multimodal_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        image_paths: list[Path] | None = None,
        video_path: Path | None = None,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult:
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
        full_prompt = (
            f"{user_prompt}\n\nReturn ONLY valid JSON matching this JSON Schema:\n{schema_json}"
        )
        parts: list[Any] = [full_prompt]
        for img_path in image_paths or []:
            if img_path.exists():
                mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
                parts.append(types.Part.from_bytes(data=img_path.read_bytes(), mime_type=mime))

        if video_path is not None and video_path.exists():
            video_mime = _VIDEO_MIME_TYPES.get(video_path.suffix.lower(), "video/mp4")
            if video_path.stat().st_size <= 18 * 1024 * 1024:
                parts.append(
                    types.Part.from_bytes(data=video_path.read_bytes(), mime_type=video_mime)
                )
            else:
                parts.append(
                    await self._upload_and_wait_active(video_path, timeout_seconds=timeout_seconds)
                )

        return await self._invoke_and_parse(
            model=model,
            contents=parts,
            system_prompt=system_prompt,
            response_schema=response_schema,
            enable_search=False,
            temperature=0.3,
            timeout_seconds=timeout_seconds,
        )
