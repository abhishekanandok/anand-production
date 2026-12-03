"""Shared structured request/response console logging for Gemini SDK calls."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

logger = logging.getLogger("app.providers.gemini")

_SENSITIVE_KEY_PARTS = ("api_key", "secret", "password", "authorization")


def _is_sensitive_key(key: str) -> bool:
    lower = key.lower()
    return any(part in lower for part in _SENSITIVE_KEY_PARTS)


def sanitize_for_log(value: Any, *, max_str: int = 8000, _depth: int = 0) -> Any:
    """Convert prompts, configs, and Gemini SDK objects into readable, secret-free JSON structures."""
    if _depth > 6:
        return "<nested>"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return f"<bytes len={len(value)}>"
    if isinstance(value, str):
        if len(value) > max_str:
            return f"{value[:max_str]}\n... [truncated {len(value) - max_str} chars]"
        return value
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if _is_sensitive_key(key_str):
                out[key_str] = "<redacted>"
            else:
                out[key_str] = sanitize_for_log(v, max_str=max_str, _depth=_depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [sanitize_for_log(item, max_str=max_str, _depth=_depth + 1) for item in value]

    # Handle google.genai Part objects cleanly without dumping raw binary blobs
    inline_data = getattr(value, "inline_data", None)
    if inline_data is not None:
        raw_data = getattr(inline_data, "data", None)
        return {
            "inline_data": {
                "mime_type": getattr(inline_data, "mime_type", None),
                "bytes": len(raw_data) if raw_data is not None else 0,
            }
        }
    file_data = getattr(value, "file_data", None)
    if file_data is not None:
        return {
            "file_data": {
                "mime_type": getattr(file_data, "mime_type", None),
                "file_uri": getattr(file_data, "file_uri", None),
            }
        }

    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        try:
            dumped = model_dump(exclude_none=True)
            return sanitize_for_log(dumped, max_str=max_str, _depth=_depth + 1)
        except Exception:
            pass

    return sanitize_for_log(str(value), max_str=max_str, _depth=_depth + 1)


def _format_block(data: Any) -> str:
    return json.dumps(sanitize_for_log(data), indent=2, ensure_ascii=False, default=str)


def log_gemini_request(*, operation: str, model: str, payload: Any) -> float:
    """Log outbound Gemini request payload to console and return start monotonic time."""
    logger.info(
        "[Gemini >> REQUEST] op=%s model=%s\n%s",
        operation,
        model,
        _format_block(payload),
    )
    return time.monotonic()


def log_gemini_response(*, operation: str, model: str, start_time: float, delivered: Any) -> None:
    """Log what Gemini delivered back to console with elapsed duration."""
    elapsed = time.monotonic() - start_time
    logger.info(
        "[Gemini << DELIVERED] op=%s model=%s elapsed=%.2fs\n%s",
        operation,
        model,
        elapsed,
        _format_block(delivered),
    )


def log_gemini_error(
    *, operation: str, model: str, start_time: float, error: Exception
) -> None:
    """Log failed Gemini call timing and error reason."""
    elapsed = time.monotonic() - start_time
    logger.warning(
        "[Gemini << ERROR] op=%s model=%s elapsed=%.2fs error=%s: %s",
        operation,
        model,
        elapsed,
        type(error).__name__,
        error,
    )
