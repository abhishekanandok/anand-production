"""Environment-driven AI provider registry and capability validation."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass

from app.config import Settings
from app.providers.base import TASK_REQUIRED_CAPABILITY, AICapability, ProviderSpec
from app.schemas.common import TaskType
from app.schemas.provider import (
    ProviderCapabilitiesItem,
    SystemToolStatus,
    TaskProviderStatus,
)

PROVIDER_CATALOG: dict[str, ProviderSpec] = {
    "gemini": ProviderSpec(
        name="gemini",
        display_name="Google Gemini",
        capabilities=frozenset(
            {
                AICapability.TEXT_GENERATION,
                AICapability.RESEARCH,
                AICapability.STRUCTURED_OUTPUT,
                AICapability.VISION_ANALYSIS,
                AICapability.VIDEO_UNDERSTANDING,
                AICapability.IMAGE_GENERATION,
                AICapability.VIDEO_GENERATION,
                AICapability.SPEECH_GENERATION,
                AICapability.SPEECH_TRANSCRIPTION,
                AICapability.EMBEDDINGS,
            }
        ),
        requires_api_key=True,
        sample_models=(
            "gemini-4-carbon",
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-nano-banana-2.1",
            "gemini-3.1-flash-image",
            "gemini-3-pro-image",
            "gemini-3.8-flash-tts",
            "gemini-3.8-flash-lite-tts",
            "imagen-3.0-generate-002",
            "veo-2.0-generate-001",
        ),
        notes="Supports text, research, structured output, images, TTS audio, transcription, and Veo video.",
    ),
    "openai": ProviderSpec(
        name="openai",
        display_name="OpenAI",
        capabilities=frozenset(
            {
                AICapability.TEXT_GENERATION,
                AICapability.RESEARCH,
                AICapability.STRUCTURED_OUTPUT,
                AICapability.VISION_ANALYSIS,
                AICapability.IMAGE_GENERATION,
                AICapability.SPEECH_GENERATION,
                AICapability.SPEECH_TRANSCRIPTION,
                AICapability.EMBEDDINGS,
            }
        ),
        requires_api_key=True,
        sample_models=(
            "gpt-4o-mini",
            "gpt-4.1",
            "gpt-image-2",
            "gpt-image-1",
            "tts-1",
        ),
        notes="Supports text, structured JSON, image generation, and OpenAI TTS.",
    ),
    "elevenlabs": ProviderSpec(
        name="elevenlabs",
        display_name="ElevenLabs Voice",
        capabilities=frozenset({AICapability.SPEECH_GENERATION}),
        requires_api_key=True,
        sample_models=("eleven_multilingual_v2", "eleven_flash_v2_5"),
        notes="Multilingual Hindi/Hinglish/English expressive voice synthesis.",
    ),
    "google_tts": ProviderSpec(
        name="google_tts",
        display_name="Google Cloud TTS",
        capabilities=frozenset({AICapability.SPEECH_GENERATION}),
        requires_api_key=True,
        sample_models=("standard", "wavenet", "neural2"),
        notes="Alternative multilingual speech synthesis provider.",
    ),
    "openai_tts": ProviderSpec(
        name="openai_tts",
        display_name="OpenAI TTS",
        capabilities=frozenset({AICapability.SPEECH_GENERATION}),
        requires_api_key=True,
        sample_models=("tts-1", "tts-1-hd", "gpt-4o-mini-tts"),
        notes="Uses OPENAI_API_KEY for speech synthesis.",
    ),
    "whisper": ProviderSpec(
        name="whisper",
        display_name="OpenAI Whisper Alignment",
        capabilities=frozenset({AICapability.SPEECH_TRANSCRIPTION}),
        requires_api_key=True,
        sample_models=("whisper-1", "gpt-4o-transcribe"),
        notes="Uses OPENAI_API_KEY for audio transcription and word-level timestamp alignment.",
    ),
    "runway": ProviderSpec(
        name="runway",
        display_name="Runway Gen-4 / Gen-3",
        capabilities=frozenset({AICapability.VIDEO_GENERATION}),
        requires_api_key=True,
        sample_models=("gen4_turbo", "gen3a_turbo", "gen4_aleph"),
        notes="Requires RUNWAY_API_KEY for text-to-video and image-to-video generation.",
    ),
    "mock": ProviderSpec(
        name="mock",
        display_name="Deterministic Mock Provider (Tests Only)",
        capabilities=frozenset(AICapability),
        requires_api_key=False,
        sample_models=("mock-model-v1",),
        notes="Offline deterministic adapter for automated unit/integration tests.",
    ),
}

# Model prefixes/hints to detect obvious cross-provider/cross-capability misconfiguration
_KNOWN_UNSUPPORTED_MODEL_HINTS: dict[str, tuple[str, ...]] = {
    "gemini": ("gpt-", "o1", "o3", "eleven_", "tts-", "gen3", "gen4"),
    "openai": ("gemini-", "imagen-", "veo-", "eleven_", "gen3", "gen4"),
    "elevenlabs": ("gpt-", "gemini-", "veo-", "imagen-", "gen3", "gen4"),
    "runway": ("gpt-", "gemini-", "veo-", "imagen-", "eleven_", "tts-"),
}


@dataclass(frozen=True)
class TaskSelection:
    task_type: TaskType
    provider: str
    model: str
    fallback_provider: str | None
    fallback_model: str | None


class ProviderRegistry:
    """Resolves and validates environment-configured providers without silent fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get_task_selection(self, task_type: TaskType) -> TaskSelection:
        s = self._settings
        mapping: dict[TaskType, TaskSelection] = {
            TaskType.TEXT: TaskSelection(
                TaskType.TEXT,
                s.text_provider or s.default_ai_provider,
                s.text_model,
                s.text_fallback_provider or None,
                s.text_fallback_model or None,
            ),
            TaskType.RESEARCH: TaskSelection(
                TaskType.RESEARCH,
                s.research_provider or s.default_ai_provider,
                s.research_model,
                s.research_fallback_provider or None,
                s.research_fallback_model or None,
            ),
            TaskType.STRUCTURE: TaskSelection(
                TaskType.STRUCTURE,
                s.structure_provider or s.default_ai_provider,
                s.structure_model,
                s.structure_fallback_provider or None,
                s.structure_fallback_model or None,
            ),
            TaskType.IMAGE: TaskSelection(
                TaskType.IMAGE,
                s.image_provider or s.default_ai_provider,
                s.image_model,
                None,
                None,
            ),
            TaskType.VIDEO: TaskSelection(
                TaskType.VIDEO,
                s.video_provider or s.default_ai_provider,
                s.video_model,
                None,
                None,
            ),
            TaskType.VOICE: TaskSelection(
                TaskType.VOICE,
                s.voice_provider,
                s.voice_model,
                None,
                None,
            ),
            TaskType.TRANSCRIPTION: TaskSelection(
                TaskType.TRANSCRIPTION,
                s.transcription_provider,
                s.transcription_model,
                None,
                None,
            ),
        }
        return mapping[task_type]

    def _validate_provider_and_model(
        self, provider: str, model: str, required_cap: AICapability
    ) -> tuple[bool, bool, str, str]:
        """Return (api_key_configured, is_valid, status_code, message)."""
        spec = PROVIDER_CATALOG.get(provider)
        if spec is None:
            return (
                False,
                False,
                "unsupported_provider",
                f"Provider '{provider}' is not supported. Supported: "
                f"{', '.join(sorted(PROVIDER_CATALOG))}.",
            )

        if not model or not model.strip():
            return (
                bool(self._settings.get_provider_api_key(provider))
                if spec.requires_api_key
                else True,
                False,
                "missing_model",
                f"Model name is missing for provider '{provider}'.",
            )

        if required_cap not in spec.capabilities:
            return (
                bool(self._settings.get_provider_api_key(provider))
                if spec.requires_api_key
                else True,
                False,
                "unsupported_capability",
                f"Provider '{provider}' does not support capability '{required_cap.value}'.",
            )

        bad_prefixes = _KNOWN_UNSUPPORTED_MODEL_HINTS.get(provider, ())
        lower_model = model.strip().lower()
        if any(lower_model.startswith(prefix) for prefix in bad_prefixes):
            return (
                bool(self._settings.get_provider_api_key(provider))
                if spec.requires_api_key
                else True,
                False,
                "unsupported_model",
                f"Model '{model}' does not belong to provider '{provider}'.",
            )

        key_ok = (
            True
            if not spec.requires_api_key
            else bool(self._settings.get_provider_api_key(provider))
        )
        if not key_ok:
            return (
                False,
                False,
                "missing_api_key",
                f"API key for '{provider}' is not configured in .env.",
            )

        return (
            True,
            True,
            "configured",
            f"{spec.display_name} ({model}) is configured for {required_cap.value}.",
        )

    def supports_capability(
        self, provider: str, model: str, capability: AICapability
    ) -> tuple[bool, str]:
        """Validate explicitly whether provider + model supports the required capability."""
        _key_ok, is_valid, _code, msg = self._validate_provider_and_model(
            provider, model, capability
        )
        return is_valid, msg

    def evaluate_task(self, task_type: TaskType) -> TaskProviderStatus:
        selection = self.get_task_selection(task_type)
        required_cap = TASK_REQUIRED_CAPABILITY[task_type]
        spec = PROVIDER_CATALOG.get(selection.provider)
        key_ok, is_valid, status_code, message = self._validate_provider_and_model(
            selection.provider, selection.model, required_cap
        )

        fallback_ready = False
        if selection.fallback_provider and selection.fallback_model:
            _, fb_valid, _, _ = self._validate_provider_and_model(
                selection.fallback_provider, selection.fallback_model, required_cap
            )
            fallback_ready = fb_valid

        return TaskProviderStatus(
            task_type=task_type.value,
            provider=selection.provider,
            model=selection.model,
            api_key_configured=key_ok,
            supported_capabilities=(sorted(c.value for c in spec.capabilities) if spec else []),
            is_valid=is_valid,
            status=status_code,
            message=message,
            fallback_provider=selection.fallback_provider,
            fallback_model=selection.fallback_model,
            fallback_ready=fallback_ready,
        )

    def get_all_task_statuses(self) -> list[TaskProviderStatus]:
        return [self.evaluate_task(task) for task in TaskType]

    def list_capabilities(self) -> list[ProviderCapabilitiesItem]:
        items: list[ProviderCapabilitiesItem] = []
        for name, spec in PROVIDER_CATALOG.items():
            if name == "mock":
                continue
            key_ok = (
                True
                if not spec.requires_api_key
                else bool(self._settings.get_provider_api_key(name))
            )
            items.append(
                ProviderCapabilitiesItem(
                    provider=spec.name,
                    display_name=spec.display_name,
                    capabilities=sorted(c.value for c in spec.capabilities),
                    requires_api_key=spec.requires_api_key,
                    api_key_configured=key_ok,
                    sample_models=list(spec.sample_models),
                    notes=spec.notes,
                )
            )
        return items

    def check_system_tools(self) -> list[SystemToolStatus]:
        ffmpeg_cmd = self._settings.ffmpeg_executable or "ffmpeg"
        ffmpeg_path = shutil.which(ffmpeg_cmd)
        blender_cmd = self._settings.blender_executable or "blender"
        blender_path = shutil.which(blender_cmd)
        return [
            SystemToolStatus(
                name="ffmpeg",
                installed=ffmpeg_path is not None,
                executable=ffmpeg_path,
                required_from_phase="Phase 8 (Video Editing & Rendering)",
                note=(
                    "FFmpeg detected and ready."
                    if ffmpeg_path
                    else "FFmpeg not installed yet. Install before Phase 8 rendering."
                ),
            ),
            SystemToolStatus(
                name="blender",
                installed=blender_path is not None,
                executable=blender_path,
                required_from_phase="Phase 6 (3D Animation & Characters)",
                note=(
                    "Blender detected and ready."
                    if blender_path
                    else "Blender not installed yet. Install before Phase 6 3D animation."
                ),
            ),
            self._remotion_status(),
        ]

    def _remotion_status(self) -> SystemToolStatus:
        bin_name = "remotion.cmd" if os.name == "nt" else "remotion"
        local_bin = self._settings.remotion_path / "node_modules" / ".bin" / bin_name
        remotion_exe = str(local_bin) if local_bin.exists() else shutil.which(bin_name)
        return SystemToolStatus(
            name="remotion",
            installed=remotion_exe is not None,
            executable=remotion_exe,
            required_from_phase="Phase 4 (Motion Graphics Engine)",
            note=(
                "Remotion CLI detected and ready."
                if remotion_exe
                else "Remotion CLI not installed. Run 'cd remotion && npm install'."
            ),
        )
