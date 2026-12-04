"""Task-based AI execution with validation, exponential backoff retries, and explicit fallback."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel

from app.config import Settings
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
from app.providers.openai.adapter import OpenAIAdapter
from app.providers.registry import ProviderRegistry
from app.schemas.common import TaskType

logger = logging.getLogger(__name__)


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
        if provider == "openai":
            return OpenAIAdapter(api_key=api_key or "")
        raise ProviderConfigurationError(
            f"Provider '{provider}' does not have an implemented text/research adapter.",
            code="UNSUPPORTED_PROVIDER",
        )

    async def _run_with_retries(
        self,
        *,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool,
    ) -> ProviderCallResult:
        adapter = self._build_adapter(provider)
        max_attempts = max(1, self._settings.max_retries + 1)
        last_error: ProviderExecutionError | None = None

        for attempt in range(1, max_attempts + 1):
            try:
                logger.info(
                    "[AI] Calling %s/%s (attempt %d/%d, search=%s)...",
                    provider,
                    model,
                    attempt,
                    max_attempts,
                    enable_search,
                )
                result = await adapter.generate_structured(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    response_schema=response_schema,
                    enable_search=enable_search,
                    timeout_seconds=self._settings.request_timeout_seconds,
                )
                logger.info(
                    "[AI] Completed %s/%s (units in=%d out=%d, est=$%.4f).",
                    result.provider,
                    result.model,
                    result.input_units,
                    result.output_units,
                    result.estimated_cost_usd,
                )
                return result
            except ProviderExecutionError as exc:
                last_error = exc
                if not exc.retryable or attempt >= max_attempts:
                    raise
                delay = min(4.0, 0.25 * (2 ** (attempt - 1)))
                logger.warning(
                    "Transient provider error on %s/%s (attempt %s/%s): %s. Retrying in %.2fs",
                    provider,
                    model,
                    attempt,
                    max_attempts,
                    exc.code,
                    delay,
                )
                await asyncio.sleep(delay)

        assert last_error is not None
        raise last_error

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

        try:
            return await self._run_with_retries(
                provider=selection.provider,
                model=selection.model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                enable_search=enable_search,
            )
        except (ProviderExecutionError, ProviderConfigurationError) as primary_err:
            fb_provider = selection.fallback_provider
            fb_model = selection.fallback_model
            if not (fb_provider and fb_model):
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

            logger.warning(
                "Primary provider %s/%s failed (%s). Falling back explicitly to %s/%s.",
                selection.provider,
                selection.model,
                primary_err.message,
                fb_provider,
                fb_model,
            )
            fb_result = await self._run_with_retries(
                provider=fb_provider,
                model=fb_model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                enable_search=enable_search,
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
            ok, msg = self._registry.supports_capability(
                selection.provider, selection.model, cap
            )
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
        max_attempts = max(1, self._settings.max_retries + 1)
        last_error: ProviderExecutionError | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                return await mm_adapter.analyze_multimodal_structured(
                    model=selection.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    response_schema=response_schema,
                    image_paths=image_paths,
                    video_path=video_path,
                    timeout_seconds=timeout_seconds or self._settings.request_timeout_seconds,
                )
            except ProviderExecutionError as exc:
                last_error = exc
                if not exc.retryable or attempt >= max_attempts:
                    raise
                await asyncio.sleep(min(4.0, 0.25 * (2 ** (attempt - 1))))
        assert last_error is not None
        raise last_error
