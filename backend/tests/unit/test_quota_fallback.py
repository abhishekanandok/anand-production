"""Models out of daily quota are skipped until Google resets them; the chain keeps going."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.core.exceptions import ProviderExecutionError
from app.providers import resilience
from app.providers.resilience import (
    QUOTA,
    classify_error,
    rate_limit_scope,
    run_with_fallback,
    seconds_until_quota_reset,
)

# Shape of a real Gemini 429 for a model that used its daily requests (from a production log).
DAILY_429 = (
    "429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'Generate content requests per "
    "day limit exceeded on Tier 1.', 'details': [{'@type': 'type.googleapis.com/google.rpc."
    "QuotaFailure', 'violations': [{'quotaMetric': 'generativelanguage.googleapis.com/generate_"
    "requests_per_model_per_day', 'quotaId': 'GenerateRequestsPerDayPerProjectPerModel', "
    "'quotaValue': '100'}]}, {'@type': 'type.googleapis.com/google.rpc.RetryInfo', "
    "'retryDelay': '64197s'}]}}"
)


def _wrapped_daily_error() -> ProviderExecutionError:
    """Adapters re-raise Google's error with a short message; the quota id is in the cause."""
    try:
        try:
            raise RuntimeError(DAILY_429)
        except RuntimeError as google:
            raise ProviderExecutionError(
                "Gemini TTS rate limit exceeded.",
                code="RATE_LIMIT_EXCEEDED",
                status_code=429,
                retryable=True,
            ) from google
    except ProviderExecutionError as exc:
        return exc


def test_daily_and_minute_limits_are_told_apart() -> None:
    scope, wait = rate_limit_scope(_wrapped_daily_error())
    assert scope == "daily" and wait == 64197.0
    minute = ProviderExecutionError("Rate limit hit", code="RATE_LIMIT_EXCEEDED", status_code=429)
    assert rate_limit_scope(minute) == ("minute", None)
    billing = ProviderExecutionError("prepayment credits are depleted", code="QUOTA_EXCEEDED", status_code=402)
    assert classify_error(billing) == "invalid"  # every model would fail: stop at once


def test_quota_day_resets_at_midnight_pacific() -> None:
    # 07:00 UTC on 7 Dec = 23:00 PST on 6 Dec -> one hour to go.
    assert seconds_until_quota_reset(datetime(2026, 12, 7, 7, 0, tzinfo=UTC)) == 3600
    # 06:30 UTC on 1 Jul = 23:30 PDT -> half an hour (daylight saving).
    assert seconds_until_quota_reset(datetime(2026, 7, 1, 6, 30, tzinfo=UTC)) == 1800


async def test_a_model_out_of_daily_quota_is_skipped_for_every_later_call() -> None:
    calls: list[str] = []

    async def _call(model: str) -> str:
        calls.append(model)
        if model == "gemini-tts-a":
            raise _wrapped_daily_error()
        return f"voice from {model}"

    # Line 1: the dead model is tried once (no back-off), then the next one answers.
    assert await run_with_fallback(["gemini-tts-a", "gemini-tts-b"], _call, label="voice line 1") == (
        "voice from gemini-tts-b",
        "gemini-tts-b",
    )
    # Lines 2-4 never ask the exhausted model again.
    for i in range(2, 5):
        await run_with_fallback(["gemini-tts-a", "gemini-tts-b"], _call, label=f"voice line {i}")
    assert calls == ["gemini-tts-a", "gemini-tts-b", "gemini-tts-b", "gemini-tts-b", "gemini-tts-b"]
    snap = {s["model"]: s for s in QUOTA.snapshot(["gemini-tts-a", "gemini-tts-b"])}
    assert snap["gemini-tts-a"]["available"] is False
    assert snap["gemini-tts-a"]["blocked_scope"] == "daily"
    assert snap["gemini-tts-a"]["available_in_seconds"] > 60_000
    assert snap["gemini-tts-b"]["used_today"] == 4


async def test_when_every_model_is_out_of_quota_the_error_says_when_to_resume() -> None:
    calls: list[str] = []

    async def _call(model: str) -> str:
        calls.append(model)
        raise _wrapped_daily_error()

    with pytest.raises(ProviderExecutionError) as first:
        await run_with_fallback(["gemini-v1", "gemini-v2"], _call, label="video clip")
    assert first.value.code == "QUOTA_EXHAUSTED"
    assert "midnight US Pacific" in first.value.recovery_hint
    assert classify_error(first.value) == "rate_limit"  # the engine stops asking for clips
    assert calls == ["gemini-v1", "gemini-v2"]

    with pytest.raises(ProviderExecutionError):
        await run_with_fallback(["gemini-v1", "gemini-v2"], _call, label="video clip")
    assert calls == ["gemini-v1", "gemini-v2"]  # no wasted requests on the second clip


async def test_our_own_daily_count_blocks_a_model_before_google_has_to(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(resilience.MODEL_LIMITS, "gemini-small", (10, 2))
    used: list[str] = []

    async def _call(model: str) -> str:
        used.append(model)
        return model

    for _ in range(3):
        await run_with_fallback(["gemini-small", "gemini-big"], _call, label="image")
    assert used == ["gemini-small", "gemini-small", "gemini-big"]
