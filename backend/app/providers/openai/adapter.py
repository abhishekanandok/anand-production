"""OpenAI adapter implementing text and structured JSON generation."""

from __future__ import annotations

import json

import openai
from openai import AsyncOpenAI
from pydantic import BaseModel

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.base import ProviderCallResult
from app.providers.json_utils import parse_structured_response
from app.providers.pricing import estimate_text_cost_usd


class OpenAIAdapter:
    """Adapter for OpenAI Chat Completions with JSON schema enforcement."""

    provider_name = "openai"

    def __init__(self, api_key: str) -> None:
        if not api_key or not api_key.strip():
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is missing.",
                code="MISSING_API_KEY",
                recovery_hint="Set OPENAI_API_KEY in .env.",
            )
        self._api_key = api_key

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
        full_user_prompt = (
            f"{user_prompt}\n\nReturn ONLY valid JSON matching this JSON Schema:\n{schema_json}"
        )

        client = AsyncOpenAI(api_key=self._api_key, timeout=float(timeout_seconds))
        try:
            completion = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": full_user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.4 if enable_search else 0.7,
            )
        except openai.APITimeoutError as exc:
            raise ProviderExecutionError(
                f"OpenAI request timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
                recovery_hint="Increase REQUEST_TIMEOUT_SECONDS or retry.",
            ) from exc
        except openai.AuthenticationError as exc:
            raise ProviderConfigurationError(
                "OpenAI API key was rejected.",
                code="INVALID_API_KEY",
                recovery_hint="Verify OPENAI_API_KEY in .env.",
            ) from exc
        except openai.RateLimitError as exc:
            raise ProviderExecutionError(
                "OpenAI rate limit exceeded.",
                code="RATE_LIMIT_EXCEEDED",
                status_code=429,
                retryable=True,
                recovery_hint="Wait briefly and retry, or configure an explicit fallback.",
            ) from exc
        except openai.NotFoundError as exc:
            raise ProviderConfigurationError(
                f"OpenAI model '{model}' was not found or is unsupported.",
                code="UNSUPPORTED_MODEL",
                recovery_hint="Verify the configured OpenAI model name in .env.",
            ) from exc
        except openai.APIStatusError as exc:
            status_code = getattr(exc, "status_code", 502) or 502
            raise ProviderExecutionError(
                f"OpenAI API error ({status_code}): {exc.message}",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=status_code >= 500,
            ) from exc
        except openai.APIConnectionError as exc:
            raise ProviderExecutionError(
                "Failed to connect to OpenAI API.",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=True,
            ) from exc
        finally:
            await client.close()

        raw_text = (
            completion.choices[0].message.content
            if completion.choices and completion.choices[0].message
            else None
        )
        parsed = parse_structured_response(
            raw_text, response_schema, provider=self.provider_name, model=model
        )

        usage = getattr(completion, "usage", None)
        in_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        out_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

        return ProviderCallResult(
            content_text=raw_text or "",
            parsed_json=parsed,
            grounding_urls=[],
            provider=self.provider_name,
            model=model,
            input_units=in_tokens,
            output_units=out_tokens,
            estimated_cost_usd=estimate_text_cost_usd(model, in_tokens, out_tokens),
        )
