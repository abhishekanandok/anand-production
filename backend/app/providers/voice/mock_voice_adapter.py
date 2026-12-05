"""Deterministic offline mock voice adapter producing valid playable WAV audio."""

from __future__ import annotations

import io
import math
import struct
import wave

from app.core.exceptions import ProviderExecutionError
from app.providers.voice.base import (
    VoiceProfileInfo,
    VoiceSettings,
    VoiceSynthesisResult,
)

MOCK_VOICES: tuple[VoiceProfileInfo, ...] = (
    VoiceProfileInfo(
        voice_id="mock_narrator_male",
        name="Aarav (Narrator Male)",
        provider="mock",
        gender="male",
        languages=("Hinglish", "Hindi", "English", "Bhojpuri"),
        supports_emotion=True,
        supports_speed=True,
        supports_pitch=True,
        sample_description="Deep, calm documentary narrator voice.",
    ),
    VoiceProfileInfo(
        voice_id="mock_scientist_female",
        name="Dr. Meera (Female)",
        provider="mock",
        gender="female",
        languages=("Hinglish", "Hindi", "English", "Bhojpuri"),
        supports_emotion=True,
        supports_speed=True,
        supports_pitch=True,
        sample_description="Clear, curious analytical female speaker.",
    ),
    VoiceProfileInfo(
        voice_id="mock_scientist_male",
        name="Dr. Kabir (Male)",
        provider="mock",
        gender="male",
        languages=("Hinglish", "Hindi", "English", "Bhojpuri"),
        supports_emotion=True,
        supports_speed=True,
        supports_pitch=True,
        sample_description="Warm, explanatory male expert voice.",
    ),
)


def synthesize_sine_wav(duration_seconds: float, freq_hz: float = 220.0) -> bytes:
    """Create a valid 16-bit mono PCM WAV file in memory."""
    sample_rate = 16000
    num_samples = max(1600, int(sample_rate * duration_seconds))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            envelope = min(1.0, i / 400.0, (num_samples - i) / 400.0)
            sample = int(2800 * envelope * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class MockVoiceAdapter:
    """Offline mock speech synthesis adapter for Phase 3 testing and previews."""

    provider_name = "mock"
    supported_languages = frozenset({"Hinglish", "Hindi", "English", "Bhojpuri"})
    supports_emotion = True
    supports_speed = True
    supports_pitch = True
    max_text_length = 5000

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]:
        if not language:
            return list(MOCK_VOICES)
        return [v for v in MOCK_VOICES if language in v.languages]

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
    ) -> VoiceSynthesisResult:
        if language not in self.supported_languages:
            raise ProviderExecutionError(
                f"Mock voice adapter does not support language '{language}'.",
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )

        words = max(1, len(text.split()))
        speed = max(0.5, min(2.0, settings.speed or 1.0))
        duration = round(max(0.6, (words / 2.4) / speed), 2)
        # Distinct tone per voice_id so audio files measurably differ per speaker
        freq = 180.0 + (sum(ord(c) for c in voice_id) % 160)
        wav_bytes = synthesize_sine_wav(min(duration, 10.0), freq_hz=freq)

        return VoiceSynthesisResult(
            audio_bytes=wav_bytes,
            file_extension="wav",
            mime_type="audio/wav",
            duration_seconds=duration,
            provider=self.provider_name,
            model=model or "mock-voice-v1",
            voice_id=voice_id,
            characters_billed=len(text),
            estimated_cost_usd=0.0,
        )
