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
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError

logger = logging.getLogger(__name__)


# Tier 1 limits per model (Google AI Studio > Rate limit): (requests/minute, requests/day).
# None = no daily cap. Pacing stays ~10 % under the per-minute limit; unknown models get
# DEFAULT_RPM and no daily cap (a real 429 still blocks them).
MODEL_LIMITS: dict[str, tuple[int, int | None]] = {
    # voices: 100 a day each, the tightest limit in a production
    "gemini-3.8-flash-tts": (10, 100),
    "gemini-3.8-flash-lite-tts": (10, 100),
    "gemini-3.1-flash-tts-preview": (10, 100),
    "gemini-2.5-flash-preview-tts": (10, 100),
    "gemini-2.5-pro-preview-tts": (10, 50),
    # video
    "gemini-omni-1.2-flash": (8, 40),
    "gemini-omni-1.1-flash": (4, 20),
    "gemini-omni-flash-preview": (4, 20),
    # images
    "gemini-nano-banana-2.1": (100, 1000),
    "gemini-3.1-flash-image": (100, 1000),
    "gemini-3.1-flash-lite-image": (150, 1000),
    "gemini-2.5-flash-image": (500, 2000),
    "gemini-3-pro-image": (20, 250),
    "nano-banana-pro-preview": (20, 250),
    # music
    "lyria-3-clip-preview": (150, 500),
    "lyria-3-pro-preview": (150, 500),
    # text
    "gemini-3.8-flash": (1000, 10_000),
    "gemini-4-carbon": (1000, None),
    "gemini-4-neon": (1000, None),
    "gemini-4-hydrogen": (1000, 10_000),
    "gemini-3.6-flash": (1000, 10_000),
    "gemini-3.5-flash-lite": (4000, 150_000),
    "gemini-3.1-flash-lite": (4000, 150_000),
}
MODEL_RPM: dict[str, int] = {m: max(1, int(rpm * 0.9)) for m, (rpm, _) in MODEL_LIMITS.items()}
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


# ---------------------------------------------------------------- daily quotas


def _pacific(now: datetime | None = None) -> datetime:
    """Google resets daily quotas at midnight US Pacific time (no tzdata needed)."""
    now = now or datetime.now(UTC)

    def nth_sunday(month: int, n: int) -> datetime:
        first = datetime(now.year, month, 1, tzinfo=UTC)
        return first + timedelta(days=(6 - first.weekday()) % 7, weeks=n - 1)

    dst = nth_sunday(3, 2).replace(hour=10) <= now < nth_sunday(11, 1).replace(hour=9)
    return now + timedelta(hours=-7 if dst else -8)


def seconds_until_quota_reset(now: datetime | None = None) -> float:
    local = _pacific(now)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(60.0, (midnight - local).total_seconds())


def human_wait(seconds: float) -> str:
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}h {seconds % 3600 // 60:02d}m"
    if seconds >= 60:
        return f"{seconds // 60}m {seconds % 60:02d}s"
    return f"{seconds}s"


class QuotaBook:
    """Which models are out of quota right now, shared by every caller in the process.

    A model that returns a daily-quota 429 (or reaches its known daily cap in our own count)
    is skipped until Google resets it, so later calls go straight to the next model instead
    of retrying a dead one. A per-minute 429 blocks it briefly when another model can take
    the call.
    """

    def __init__(self) -> None:
        self._blocked: dict[str, tuple[float, str, str]] = {}  # model -> (until, scope, why)
        self._announced: set[str] = set()  # models whose current block was already reported
        self._used: dict[str, int] = {}
        self._day = ""

    def reset(self) -> None:
        self._blocked.clear()
        self._announced.clear()
        self._used.clear()
        self._day = ""

    def _roll(self) -> None:
        day = _pacific().date().isoformat()
        if day != self._day:
            self._day = day
            self._used.clear()

    def blocked(self, model: str) -> tuple[float, str, str] | None:
        entry = self._blocked.get(model)
        if entry and entry[0] <= time.time():
            self._blocked.pop(model, None)
            self._announced.discard(model)
            return None
        return entry

    def block(self, model: str, seconds: float, scope: str, why: str) -> None:
        self._blocked[model] = (time.time() + max(1.0, seconds), scope, why)
        self._announced.discard(model)

    def first_skip(self, model: str) -> bool:
        """True once per block, so the live feed is not flooded with identical skips."""
        if model in self._announced:
            return False
        self._announced.add(model)
        return True

    def record(self, model: str) -> None:
        if not model or model.startswith("mock"):
            return
        self._roll()
        self._used[model] = self._used.get(model, 0) + 1
        rpd = MODEL_LIMITS.get(model, (0, None))[1]
        if rpd and self._used[model] >= rpd and not self.blocked(model):
            wait = seconds_until_quota_reset()
            self.block(model, wait, "daily", f"used its {rpd}/day limit")

    def snapshot(self, models: list[str]) -> list[dict[str, object]]:
        self._roll()
        out: list[dict[str, object]] = []
        for m in models:
            entry = self.blocked(m)
            rpm, rpd = MODEL_LIMITS.get(m, (DEFAULT_RPM, None))
            out.append(
                {
                    "model": m,
                    "rpm_limit": rpm,
                    "rpd_limit": rpd,
                    "used_today": self._used.get(m, 0),
                    "available": entry is None,
                    "blocked_scope": entry[1] if entry else None,
                    "blocked_reason": entry[2] if entry else None,
                    "available_in_seconds": round(entry[0] - time.time()) if entry else 0,
                }
            )
        return out


QUOTA = QuotaBook()

_RETRY_DELAY = re.compile(r"retry(?:delay|[_ ]in)['\":\s]*['\"]?([\d.]+)\s*s", re.IGNORECASE)
_DAILY_MARKERS = ("perday", "per_day", "per day", "requests_per_model_per_day", "rpd")


def _error_text(exc: BaseException) -> str:
    """The error and its causes: adapters wrap Google's 429 (which names the quota)."""
    parts: list[str] = []
    cur: BaseException | None = exc
    for _ in range(4):
        if cur is None:
            break
        parts.append(f"{getattr(cur, 'code', '')} {cur}")
        cur = cur.__cause__ or cur.__context__
    return " ".join(parts)


def rate_limit_scope(exc: BaseException) -> tuple[str, float | None]:
    """('daily' | 'minute', seconds Google asks us to wait, if it said)."""
    text = _error_text(exc)
    match = _RETRY_DELAY.search(text)
    delay = float(match.group(1)) if match else None
    lowered = text.lower()
    if any(k in lowered for k in _DAILY_MARKERS) or (delay is not None and delay > 600):
        return "daily", delay or seconds_until_quota_reset()
    return "minute", delay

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
    text = _error_text(exc).lower()
    status = getattr(exc, "status_code", None)
    if status == 402 or "prepayment" in text:
        return "invalid"  # billing/credits are empty: every model fails the same way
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
    _waited: bool = False,
) -> tuple[T, str]:
    """Call `call(model)` for each model in turn until one succeeds. Returns (result, model).

    Models out of quota are skipped without a call. A daily-quota 429 blocks the model until
    Google resets it; a per-minute 429 moves straight to the next model that has quota (and
    only waits/retries when no other model can take the call).
    """
    if not models:
        raise ProviderConfigurationError(f"No model configured for {label}.", code="MISSING_MODEL")
    last_exc: Exception | None = None
    trail: list[str] = []
    tried = 0
    for idx, model in enumerate(models):
        entry = QUOTA.blocked(model)
        if entry is not None:
            trail.append(f"{model} skipped ({entry[2]})")
            if QUOTA.first_skip(model):
                logger.info("[Quota] skipping %s until it frees up (%s)", model, entry[2])
                _publish(
                    "skipped", label, model, f"{model} skipped: {entry[2]}", entry[0] - time.time()
                )
            continue
        tried += 1
        for attempt in range(retries + 1):
            await LIMITER.acquire(model)
            QUOTA.record(model)
            try:
                result = await call(model)
                if tried > 1 or trail:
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
                if kind == "rate_limit":
                    scope, wait = rate_limit_scope(exc)
                    if scope == "daily":
                        wait = wait or seconds_until_quota_reset()
                        QUOTA.block(model, wait, "daily", f"daily quota used up, back in {human_wait(wait)}")
                        logger.warning(
                            "[Quota] %s: %s is out of daily quota for %s", label, model, human_wait(wait)
                        )
                        _publish("exhausted", label, model, f"{model}: daily quota used up", wait)
                        break
                    others = [m for m in models[idx + 1 :] if QUOTA.blocked(m) is None]
                    if others:
                        QUOTA.block(model, wait or 60.0, "minute", "per-minute limit hit")
                        _publish("rate_limited", label, model, f"{model}: per-minute limit hit")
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
        nxt = next((m for m in models[idx + 1 :] if QUOTA.blocked(m) is None), None)
        if nxt:
            logger.warning("[Fallback] %s: switching %s -> %s", label, model, nxt)
            _publish("fallback", label, nxt, f"switched from {model} to {nxt}")

    blocks = [(m, QUOTA.blocked(m)) for m in models]
    if all(b is not None for _, b in blocks):
        soonest = min(b[0] for _, b in blocks if b) - time.time()
        if not _waited and soonest <= 90:
            # Only per-minute limits stand in the way: wait for the first model to free up.
            _publish("pacing", label, models[0], "every model is at its per-minute limit", soonest)
            await asyncio.sleep(max(0.0, soonest) + 0.5)
            return await run_with_fallback(
                models,
                call,
                label=label,
                retries=retries,
                transient_base=transient_base,
                rate_limit_base=rate_limit_base,
                errors=errors,
                _waited=True,
            )
        raise ProviderExecutionError(
            f"Every {label} model is out of quota ({len(models)} tried: {', '.join(models)}).",
            code="QUOTA_EXHAUSTED",
            status_code=429,
            retryable=False,
            details={"attempts": trail, "available_in_seconds": round(soonest)},
            recovery_hint=(
                f"The first model frees up in about {human_wait(soonest)} (daily limits reset at "
                "midnight US Pacific). Resume then, or add models to the *_FALLBACK_MODELS chain."
            ),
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
