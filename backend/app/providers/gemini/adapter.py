"""Google Gemini adapter implementing structured generation and grounded research."""

from __future__ import annotations

import asyncio
import json

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.base import ProviderCallResult
from app.providers.json_utils import parse_structured_response
from app.providers.pricing import estimate_text_cost_usd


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
        full_prompt = (
            f"{user_prompt}\n\nReturn ONLY valid JSON matching this JSON Schema:\n{schema_json}"
        )

        config_kwargs: dict = {
            "system_instruction": system_prompt,
            "temperature": 0.4 if enable_search else 0.7,
        }
        if enable_search:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
        else:
            config_kwargs["response_mime_type"] = "application/json"

        config = types.GenerateContentConfig(**config_kwargs)

        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=model,
                    contents=full_prompt,
                    config=config,
                ),
                timeout=timeout_seconds,
            )
        except TimeoutError as exc:
            raise ProviderExecutionError(
                f"Gemini request timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
                recovery_hint="Increase REQUEST_TIMEOUT_SECONDS or retry.",
            ) from exc
        except genai_errors.APIError as exc:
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
            raise ProviderExecutionError(
                f"Unexpected Gemini communication error: {type(exc).__name__}",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=True,
            ) from exc

        raw_text = getattr(response, "text", None)
        parsed = parse_structured_response(
            raw_text, response_schema, provider=self.provider_name, model=model
        )

        grounding_urls: list[dict[str, str]] = []
        candidates = getattr(response, "candidates", None) or []
        for cand in candidates:
            meta = getattr(cand, "grounding_metadata", None)
            chunks = getattr(meta, "grounding_chunks", None) or []
            for chunk in chunks:
                web = getattr(chunk, "web", None)
                uri = getattr(web, "uri", None) if web else None
                title = getattr(web, "title", None) if web else None
                if uri:
                    grounding_urls.append({"url": str(uri), "title": str(title or uri)})

        usage = getattr(response, "usage_metadata", None)
        in_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)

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
