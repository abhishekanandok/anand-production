"""Resilient Gemini calls: per-model pacing, exponential-backoff retries and model fallback.

Every generation (text, voice, image, video, music) goes through `run_with_fallback`:

1. **Pace** each model under its requests-per-minute limit (shared across all projects in
   this process), so we stop causing 429s instead of retrying them.
2. **Retry** a failed call on the same model up to 3 times with exponential backoff + jitter
   (rate limits wait longer than transient errors).
3. **Fall back** to the next Gemini model in the chain when a model keeps failing or does
   not exist. Every fallback is logged and the model actually used is returned.

Malformed requests are not retried. A safety refusal is not retried on the same model but
moves on to the next model (content filters differ); if every model refuses, the error is
raised so the caller can switch to a family-safe prompt.
"""

from __future__ import annotations

import asyncio
import contextvars
import logging
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError

logger = logging.getLogger(__name__)


# Requests per minute per model for a Tier 1 Gemini key (Google AI Studio > Rate limit),
# kept slightly under the published limit. Unknown models get DEFAULT_RPM.
MODEL_RPM: dict[str, int] = {
    # voices
    "gemini-3.8-flash-tts": 9,
    "gemini-3.8-flash-lite-tts": 9,
    "gemini-3.1-flash-tts-preview": 9,
    "gemini-2.5-flash-preview-tts": 9,
    # video
    "gemini-omni-1.2-flash": 7,
    "gemini-omni-1.1-flash": 4,
    "gemini-omni-flash-preview": 4,
    # images
    "gemini-nano-banana-2.1": 90,
    "gemini-3.1-flash-image": 90,
    "gemini-2.5-flash-image": 400,
    "gemini-3-pro-image": 18,
    "nano-banana-pro-preview": 18,
    # music
    "lyria-3-clip-preview": 120,
    "lyria-3-pro-preview": 60,
    # text
    "gemini-3.8-flash": 900,
    "gemini-3.6-flash": 900,
    "gemini-3.5-flash": 900,
    "gemini-3.5-flash-lite": 3000,
    "gemini-4-carbon": 900,
}
DEFAULT_RPM = 60

RETRIES_PER_MODEL = 3
TRANSIENT_BASE_SECONDS = 1.0
RATE_LIMIT_BASE_SECONDS = 15.0


class ModelRateLimiter:
    """Sliding one-minute window per model, shared by every caller in the process."""

    def __init__(self) -> None:
        self._calls: dict[str, deque[float]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def acquire(self, model: str) -> None:
        if not model or model.startswith("mock"):
            return
        rpm = MODEL_RPM.get(model, DEFAULT_RPM)
        lock = self._locks.setdefault(model, asyncio.Lock())
        async with lock:
            window = self._calls.setdefault(model, deque())
            while True:
                now = time.monotonic()
                while window and now - window[0] >= 60.0:
                    window.popleft()
                if len(window) < rpm:
                    window.append(now)
                    return
                wait = 60.0 - (now - window[0]) + 0.05
                logger.info("[Pacing] %s at %d/min; waiting %.1fs", model, rpm, wait)
                _publish("pacing", model, model, f"{model} is at its {rpm}/min limit", wait)
                await asyncio.sleep(wait)


LIMITER = ModelRateLimiter()

# The running production registers a listener so retries/fallbacks/pacing show up live in the
# editor. ContextVars flow into tasks created inside the production (asyncio.gather etc.).
EVENT_LISTENER: contextvars.ContextVar = contextvars.ContextVar("resilience_listener", default=None)


def _publish(kind: str, label: str, model: str, detail: str, delay: float | None = None) -> None:
    listener = EVENT_LISTENER.get()
    if listener is None:
        return
    try:
        listener(
            {
                "kind": kind,
                "label": label,
                "model": model,
                "detail": detail[:240],
                "delay_seconds": round(delay, 1) if delay is not None else None,
            }
        )
    except Exception:  # never let telemetry break generation
        logger.debug("resilience listener failed", exc_info=True)


def classify_error(exc: Exception) -> str:
    """rate_limit | transient | not_found | safety | invalid | config."""
    if isinstance(exc, ProviderConfigurationError):
        return "config"
    text = f"{getattr(exc, 'code', '')} {exc}".lower()
    status = getattr(exc, "status_code", None)
    if any(k in text for k in ("rate limit", "rate-limited", "resource_exhausted", "quota", "429")):
        return "rate_limit"
    if any(k in text for k in ("not found", "not_found", "404", "unsupported_model")):
        return "not_found"
    if any(k in text for k in ("prohibited", "safety", "blocked", "responsible ai")):
        return "safety"
    if (
        any(k in text for k in ("invalid_request", "invalid argument", "unsupported_aspect"))
        or status == 422
    ):
        return "invalid"
    if (
        isinstance(exc, ProviderExecutionError)
        and not exc.retryable
        and status not in (502, 503, 504)
    ):
        return "invalid"
    return "transient"


def unique_chain(primary: str, fallbacks: list[str] | tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for m in [primary, *fallbacks]:
        m = (m or "").strip()
        if m and m not in out:
            out.append(m)
    return out


async def run_with_fallback[T](
    models: list[str],
    call: Callable[[str], Awaitable[T]],
    *,
    label: str,
    retries: int = RETRIES_PER_MODEL,
    transient_base: float | None = None,
    rate_limit_base: float | None = None,
    errors: list[Exception] | None = None,
) -> tuple[T, str]:
    """Call `call(model)` for each model in turn until one succeeds. Returns (result, model)."""
    if not models:
        raise ProviderConfigurationError(f"No model configured for {label}.", code="MISSING_MODEL")
    last_exc: Exception | None = None
    trail: list[str] = []
    for idx, model in enumerate(models):
        for attempt in range(retries + 1):
            await LIMITER.acquire(model)
            try:
                result = await call(model)
                if idx > 0 or trail:
                    logger.warning(
                        "[Fallback] %s succeeded on %s after: %s", label, model, " | ".join(trail)
                    )
                    _publish(
                        "recovered", label, model, f"succeeded after {len(trail)} failed attempt(s)"
                    )
                return result, model
            except Exception as exc:
                last_exc = exc
                if errors is not None:
                    errors.append(exc)
                kind = classify_error(exc)
                trail.append(f"{model}#{attempt + 1} {kind}")
                if kind == "invalid":
                    raise
                if kind == "safety":
                    # Same input is refused the same way on retry, but another model's content
                    # filter may accept it: move on without retrying this model.
                    logger.warning("[Fallback] %s: %s refused the content", label, model)
                    _publish("refused", label, model, str(exc))
                    break
                if kind in ("not_found", "config"):
                    logger.warning(
                        "[Fallback] %s: %s unavailable (%s)", label, model, str(exc)[:160]
                    )
                    _publish("unavailable", label, model, str(exc))
                    break
                if attempt >= retries:
                    break
                base = (
                    (rate_limit_base if rate_limit_base is not None else RATE_LIMIT_BASE_SECONDS)
                    if kind == "rate_limit"
                    else (transient_base if transient_base is not None else TRANSIENT_BASE_SECONDS)
                )
                delay = base * (2**attempt) * random.uniform(0.85, 1.15)
                logger.warning(
                    "[Retry] %s on %s failed (%s, attempt %d/%d); retrying in %.1fs",
                    label,
                    model,
                    kind,
                    attempt + 1,
                    retries + 1,
                    delay,
                )
                _publish(
                    "retry",
                    label,
                    model,
                    f"{kind.replace('_', ' ')} (attempt {attempt + 1}/{retries + 1}): {str(exc)[:160]}",
                    delay,
                )
                await asyncio.sleep(delay)
        if idx + 1 < len(models):
            logger.warning("[Fallback] %s: switching %s -> %s", label, model, models[idx + 1])
            _publish(
                "fallback", label, models[idx + 1], f"switched from {model} to {models[idx + 1]}"
            )
    assert last_exc is not None
    if isinstance(last_exc, ProviderExecutionError):
        last_exc.details = {**(last_exc.details or {}), "attempts": trail}
    raise last_exc


def gemini_chain(provider: str, primary: str, fallbacks: list[str] | tuple[str, ...]) -> list[str]:
    """Fallback chains only apply to Gemini; other providers (mock/tests) use the primary."""
    if (provider or "").strip().lower() != "gemini":
        return [primary]
    return unique_chain(primary, fallbacks)
