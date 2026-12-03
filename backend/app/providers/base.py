"""Provider abstraction interfaces, capability types, and common generation DTOs."""

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel

from app.schemas.common import TaskType


class AICapability(StrEnum):
    TEXT_GENERATION = "text_generation"
    RESEARCH = "research"
    STRUCTURED_OUTPUT = "structured_output"
    VISION_ANALYSIS = "vision_analysis"
    VIDEO_UNDERSTANDING = "video_understanding"
    IMAGE_GENERATION = "image_generation"
    VIDEO_GENERATION = "video_generation"
    SPEECH_GENERATION = "speech_generation"
    SPEECH_TRANSCRIPTION = "speech_transcription"
    LIP_SYNC = "lip_sync"
    EMBEDDINGS = "embeddings"


TASK_REQUIRED_CAPABILITY: dict[TaskType, AICapability] = {
    TaskType.TEXT: AICapability.TEXT_GENERATION,
    TaskType.RESEARCH: AICapability.RESEARCH,
    TaskType.STRUCTURE: AICapability.STRUCTURED_OUTPUT,
    TaskType.IMAGE: AICapability.IMAGE_GENERATION,
    TaskType.VIDEO: AICapability.VIDEO_GENERATION,
    TaskType.VOICE: AICapability.SPEECH_GENERATION,
    TaskType.TRANSCRIPTION: AICapability.SPEECH_TRANSCRIPTION,
}


@dataclass(frozen=True)
class ProviderSpec:
    """Declarative capability specification for an AI provider."""

    name: str
    display_name: str
    capabilities: frozenset[AICapability]
    requires_api_key: bool
    sample_models: tuple[str, ...]
    notes: str = ""


@dataclass
class ProviderCallResult:
    """Standardized result wrapper returned by all AI provider adapters."""

    content_text: str
    parsed_json: dict[str, Any] | None = None
    grounding_urls: list[dict[str, str]] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    input_units: int = 0
    output_units: int = 0
    estimated_cost_usd: float = 0.0
    fallback_used: bool = False
    original_provider: str | None = None
    original_model: str | None = None
    original_error: str | None = None


class TextCapabilityAdapter(Protocol):
    """Common interface for text, structured JSON, and grounded research adapters."""

    provider_name: str

    async def generate_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        enable_search: bool = False,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult: ...


class MultimodalCapabilityAdapter(Protocol):
    """Interface for image/video multimodal structured analysis."""

    provider_name: str

    async def analyze_multimodal_structured(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
        image_paths: list[Path] | None = None,
        video_path: Path | None = None,
        timeout_seconds: int = 120,
    ) -> ProviderCallResult: ...


class AIProviderAdapter(Protocol):
    """Common interface implemented by concrete provider adapters."""

    provider_name: str

    def supports(self, capability: AICapability) -> bool: ...
    async def health_check(self) -> dict[str, Any]: ...
