"""Unit tests for Phase 2 provider JSON validation, retries, fallback, and language checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import BaseModel

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.base import ProviderCallResult
from app.providers.executor import ProviderExecutor
from app.providers.json_utils import parse_structured_response
from app.providers.registry import ProviderRegistry
from app.schemas.common import TaskType
from app.schemas.script import HinglishScriptStyle
from app.services.research_script_service import validate_script_language


class _SampleSchema(BaseModel):
    title: str
    count: int


def test_parse_structured_response_handles_empty_and_malformed() -> None:
    with pytest.raises(ProviderExecutionError) as empty_exc:
        parse_structured_response("   ", _SampleSchema, provider="gemini", model="gemini-2.5-flash")
    assert empty_exc.value.code == "EMPTY_PROVIDER_RESPONSE"
    assert empty_exc.value.retryable is True

    with pytest.raises(ProviderExecutionError) as bad_json:
        parse_structured_response(
            "{not valid json", _SampleSchema, provider="gemini", model="gemini-3.8-flash"
        )
    assert bad_json.value.code == "MALFORMED_PROVIDER_JSON"

    # Markdown fenced JSON is cleaned and validated
    parsed = parse_structured_response(
        '```json\n{"title": "OK", "count": 3}\n```',
        _SampleSchema,
        provider="gemini",
        model="gemini-2.5-flash",
    )
    assert parsed == {"title": "OK", "count": 3}


async def test_executor_retries_transient_and_uses_explicit_fallback(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        text_provider="gemini",
        text_model="gemini-2.5-flash",
        gemini_api_key="gem-key",
        # Explicit fallback: same vendor, cheaper/more available model.
        text_fallback_provider="gemini",
        text_fallback_model="gemini-3.5-flash-lite",
        max_retries=2,
    )
    registry = ProviderRegistry(settings)
    calls: list[str] = []

    class _FlakyAdapter:
        def __init__(self, name: str) -> None:
            self.provider_name = name

        async def generate_structured(self, **kwargs) -> ProviderCallResult:
            calls.append(kwargs["model"])
            if kwargs["model"] == "gemini-2.5-flash":
                raise ProviderExecutionError(
                    "Rate limit hit",
                    code="RATE_LIMIT_EXCEEDED",
                    status_code=429,
                    retryable=True,
                )
            return ProviderCallResult(
                content_text='{"title":"Fallback OK","count":1}',
                parsed_json={"title": "Fallback OK", "count": 1},
                provider="gemini",
                model=kwargs["model"],
            )

    executor = ProviderExecutor(settings, registry, adapter_factory=_FlakyAdapter)
    result = await executor.execute_structured(
        task_type=TaskType.TEXT,
        system_prompt="sys",
        user_prompt="usr",
        response_schema=_SampleSchema,
    )
    # 1 initial + 2 retries on the primary model, then 1 explicit fallback model
    # A per-minute limit goes straight to the explicit fallback (it has quota) without waiting.
    assert calls == ["gemini-2.5-flash", "gemini-3.5-flash-lite"]
    assert result.fallback_used is True
    assert result.model == "gemini-3.5-flash-lite"
    assert result.original_provider == "gemini"
    assert result.original_error == "Rate limit hit"


async def test_executor_rejects_unsupported_model_without_silent_substitution(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        text_provider="gemini",
        text_model="gpt-4o-mini",  # Wrong provider/model pairing
        gemini_api_key="gem-key",
    )
    registry = ProviderRegistry(settings)
    executor = ProviderExecutor(settings, registry)

    with pytest.raises(ProviderConfigurationError) as exc:
        await executor.execute_structured(
            task_type=TaskType.TEXT,
            system_prompt="sys",
            user_prompt="usr",
            response_schema=_SampleSchema,
        )
    assert exc.value.code == "UNSUPPORTED_MODEL"


def test_validate_script_language_catches_mismatch() -> None:
    with pytest.raises(ProviderExecutionError) as exc:
        validate_script_language(
            "English",
            HinglishScriptStyle.ROMAN,
            "यह एक हिंदी स्क्रिप्ट है जो इंग्लिश में नहीं है।",
        )
    assert exc.value.code == "SCRIPT_LANGUAGE_MISMATCH"
