"""Voice provider abstraction interfaces and voice profile models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class VoiceSettings:
    speed: float = 1.0
    pitch: float = 0.0
    stability: float = 0.5
    similarity_boost: float = 0.75
    style: float = 0.0


@dataclass(frozen=True)
class VoiceProfileInfo:
    voice_id: str
    name: str
    provider: str
    gender: str
    languages: tuple[str, ...]
    supports_emotion: bool
    supports_speed: bool
    supports_pitch: bool
    sample_description: str = ""
    is_authorized_preset: bool = True


@dataclass
class VoiceSynthesisResult:
    audio_bytes: bytes
    file_extension: str
    mime_type: str
    duration_seconds: float
    provider: str
    model: str
    voice_id: str
    characters_billed: int
    estimated_cost_usd: float
    warnings: list[str] = field(default_factory=list)


class VoiceProviderAdapter(Protocol):
    """Common interface for speech synthesis providers."""

    provider_name: str
    supported_languages: frozenset[str]
    supports_emotion: bool
    supports_speed: bool
    supports_pitch: bool
    max_text_length: int

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]: ...

    async def synthesize(
        self,
        *,
        text: str,
        voice_id: str,
        language: str,
        emotion: str,
        settings: VoiceSettings,
        model: str,
        timeout_seconds: int = 60,
    ) -> VoiceSynthesisResult: ...
