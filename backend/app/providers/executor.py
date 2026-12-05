"""Task-based AI execution with validation, exponential backoff retries, and explicit fallback."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from app.config import Settings
from app.core.clock import date_context_line
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.base import (
    TASK_REQUIRED_CAPABILITY,
    AICapability,
    MultimodalCapabilityAdapter,
    ProviderCallResult,
    TextCapabilityAdapter,
)
from app.providers.gemini.adapter import GeminiAdapter
from app.providers.mock_adapter import MockTextAdapter
from app.providers.registry import ProviderRegistry
from app.providers.resilience import run_with_fallback, unique_chain
from app.schemas.common import TaskType

logger = logging.getLogger(__name__)


def with_current_date(system_prompt: str) -> str:
    """Every model call knows the real date (models assume their training year otherwise)."""
    if "CURRENT DATE:" in system_prompt:
        return system_prompt
    return f"{system_prompt.rstrip()}\n\n{date_context_line()}"


class ProviderExecutor:
    """Executes AI tasks via configured adapters with retries and explicit fallbacks."""

    def __init__(
        self,
        settings: Settings,
        registry: ProviderRegistry,
        adapter_factory: Callable[[str], TextCapabilityAdapter] | None = None,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._adapter_factory = adapter_factory

    def _build_adapter(self, provider: str) -> TextCapabilityAdapter:
        if self._adapter_factory is not None:
            return self._adapter_factory(provider)
        if provider == "mock":
            return MockTextAdapter()
        api_key = self._settings.get_provider_api_key(provider)
        if provider == "gemini":
            return GeminiAdapter(api_key=api_key or "")
        raise ProviderConfigurationError(
            f"Provider '{provider}' does not have an implemented text/research adapter.",
            code="UNSUPPORTED_PROVIDER",
        )

    def _model_chain(
        self, provider: str, model: str, explicit_fallback: str | None = None
    ) -> list[str]:
        """Primary model, the explicit *_FALLBACK_MODEL, then the Gemini fallback chain."""
        if provider != "gemini":
            return [model]
        extras = [explicit_fallback] if explicit_fallback else []
        return unique_chain(model, [*extras, *self._settings.text_fallback_models])

    async def _run_chain(
        self,
        *,
        provider: str,
        models: list[str],
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool,
        label: str,
    ) -> ProviderCallResult:
        adapter = self._build_adapter(provider)
        system_prompt = with_current_date(system_prompt)

        async def _call(model: str) -> ProviderCallResult:
            logger.info("[AI] Calling %s/%s (search=%s)...", provider, model, enable_search)
            res = await adapter.generate_structured(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                enable_search=enable_search,
                timeout_seconds=self._settings.request_timeout_seconds,
            )
            logger.info(
                "[AI] Completed %s/%s (units in=%d out=%d, est=$%.4f).",
                res.provider,
                res.model,
                res.input_units,
                res.output_units,
                res.estimated_cost_usd,
            )
            return res

        errors: list[Exception] = []
        result, used = await run_with_fallback(
            models, _call, label=label, retries=max(0, self._settings.max_retries), errors=errors
        )
        if used != models[0]:
            result.fallback_used = True
            result.original_provider = provider
            result.original_model = models[0]
            first = errors[0] if errors else None
            result.original_error = getattr(first, "message", None) or str(first or "")
            result.model = used
        return result

    async def execute_structured(
        self,
        *,
        task_type: TaskType,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool = False,
    ) -> ProviderCallResult:
        selection = self._registry.get_task_selection(task_type)
        required_cap = TASK_REQUIRED_CAPABILITY[task_type]

        # Validate primary provider configuration strictly before executing
        key_ok, is_valid, status_code, message = self._registry._validate_provider_and_model(
            selection.provider, selection.model, required_cap
        )
        if not is_valid:
            raise ProviderConfigurationError(
                message,
                code=status_code.upper(),
                details={
                    "task_type": task_type.value,
                    "provider": selection.provider,
                    "model": selection.model,
                    "api_key_configured": key_ok,
                },
            )

        explicit_fb = (
            selection.fallback_model if selection.fallback_provider == selection.provider else None
        )
        try:
            return await self._run_chain(
                provider=selection.provider,
                models=self._model_chain(selection.provider, selection.model, explicit_fb),
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                enable_search=enable_search,
                label=task_type.value,
            )
        except (ProviderExecutionError, ProviderConfigurationError) as primary_err:
            # A fallback on a *different* configured provider (rare now: Google only).
            fb_provider = selection.fallback_provider
            fb_model = selection.fallback_model
            if not (fb_provider and fb_model) or fb_provider == selection.provider:
                raise
            _, fb_valid, fb_code, fb_msg = self._registry._validate_provider_and_model(
                fb_provider, fb_model, required_cap
            )
            if not fb_valid:
                logger.error(
                    "Configured fallback %s/%s is invalid (%s): %s",
                    fb_provider,
                    fb_model,
                    fb_code,
                    fb_msg,
                )
                raise primary_err
            fb_result = await self._run_chain(
                provider=fb_provider,
                models=[fb_model],
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                enable_search=enable_search,
                label=f"{task_type.value} (fallback provider)",
            )
            fb_result.fallback_used = True
            fb_result.original_provider = selection.provider
            fb_result.original_model = selection.model
            fb_result.original_error = primary_err.message
            return fb_result

    async def execute_multimodal_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        image_paths: list[Path] | None = None,
        video_path: Path | None = None,
        require_video_understanding: bool = False,
        timeout_seconds: int | None = None,
    ) -> ProviderCallResult:
        """Validate vision/video understanding capabilities explicitly before running analysis."""
        selection = self._registry.get_task_selection(TaskType.RESEARCH)
        required_caps = [AICapability.VISION_ANALYSIS]
        if require_video_understanding or video_path is not None:
            required_caps.append(AICapability.VIDEO_UNDERSTANDING)

        for cap in required_caps:
            ok, msg = self._registry.supports_capability(selection.provider, selection.model, cap)
            if not ok:
                raise ProviderConfigurationError(
                    msg,
                    code="UNSUPPORTED_CAPABILITY",
                    details={
                        "provider": selection.provider,
                        "model": selection.model,
                        "required_capability": cap.value,
                    },
                )

        adapter = self._build_adapter(selection.provider)
        if not hasattr(adapter, "analyze_multimodal_structured"):
            raise ProviderConfigurationError(
                f"Provider '{selection.provider}' does not implement multimodal analysis.",
                code="UNSUPPORTED_CAPABILITY",
            )
        mm_adapter: MultimodalCapabilityAdapter = adapter  # type: ignore[assignment]
        system_prompt = with_current_date(system_prompt)

        async def _call(model: str) -> ProviderCallResult:
            return await mm_adapter.analyze_multimodal_structured(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                image_paths=image_paths,
                video_path=video_path,
                timeout_seconds=timeout_seconds or self._settings.request_timeout_seconds,
            )

        result, _used = await run_with_fallback(
            self._model_chain(selection.provider, selection.model),
            _call,
            label="vision analysis",
            retries=max(0, self._settings.max_retries),
        )
        return result
