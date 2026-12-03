"""Factory for resolving voice provider adapters."""

from __future__ import annotations

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError
from app.providers.voice.base import VoiceProviderAdapter
from app.providers.voice.elevenlabs_adapter import ElevenLabsVoiceAdapter
from app.providers.voice.gemini_tts_adapter import GeminiVoiceAdapter
from app.providers.voice.mock_voice_adapter import MockVoiceAdapter
from app.providers.voice.other_adapters import GoogleTTSAdapter, OpenAITTSAdapter


def build_voice_adapter(settings: Settings, provider: str) -> VoiceProviderAdapter:
    """Instantiate the requested voice provider adapter cleanly."""
    normalized = (provider or "").strip().lower()
    if normalized == "mock":
        return MockVoiceAdapter()
    if normalized == "gemini":
        return GeminiVoiceAdapter(settings.get_provider_api_key("gemini") or "")
    if normalized == "elevenlabs":
        return ElevenLabsVoiceAdapter(settings.get_provider_api_key("elevenlabs") or "")
    if normalized in {"openai_tts", "openai"}:
        return OpenAITTSAdapter(settings.get_provider_api_key("openai") or "")
    if normalized == "google_tts":
        return GoogleTTSAdapter(settings.get_provider_api_key("google_tts") or "")
    raise ProviderConfigurationError(
        f"Voice provider '{provider}' is not supported.",
        code="UNSUPPORTED_VOICE_PROVIDER",
        recovery_hint="Use gemini, elevenlabs, openai_tts, google_tts, or mock (tests).",
    )
