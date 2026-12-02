"""Shared JSON parsing helpers for untrusted AI provider responses."""

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.exceptions import ProviderExecutionError

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_structured_response(
    raw_text: str | None,
    schema: type[BaseModel],
    *,
    provider: str,
    model: str,
) -> dict[str, Any]:
    """Validate untrusted AI text against a Pydantic schema."""
    if not raw_text or not raw_text.strip():
        raise ProviderExecutionError(
            f"Provider '{provider}' ({model}) returned an empty response.",
            code="EMPTY_PROVIDER_RESPONSE",
            status_code=502,
            retryable=True,
            recovery_hint="Retry generation or switch to an explicit fallback provider.",
        )

    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()

    # Extract outer JSON object if wrapped with leading/trailing commentary
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start : end + 1]

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ProviderExecutionError(
            f"Provider '{provider}' ({model}) returned malformed JSON.",
            code="MALFORMED_PROVIDER_JSON",
            status_code=502,
            retryable=True,
            details={"parse_error": str(exc)},
            recovery_hint="Retry generation; structured output validation rejected invalid JSON.",
        ) from exc

    try:
        validated = schema.model_validate(data)
    except ValidationError as exc:
        raise ProviderExecutionError(
            f"Provider '{provider}' ({model}) returned JSON that failed schema validation.",
            code="INVALID_PROVIDER_SCHEMA",
            status_code=502,
            retryable=True,
            details={"validation_errors": exc.errors()[:5]},
            recovery_hint="Retry generation or inspect prompt/model compatibility.",
        ) from exc

    return validated.model_dump(mode="json")
