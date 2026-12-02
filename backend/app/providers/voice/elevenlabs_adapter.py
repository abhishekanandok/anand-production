"""ElevenLabs speech synthesis adapter."""

from __future__ import annotations

import httpx

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.voice.base import (
    VoiceProfileInfo,
    VoiceSettings,
    VoiceSynthesisResult,
)

ELEVENLABS_CURATED_VOICES: tuple[VoiceProfileInfo, ...] = (
    VoiceProfileInfo(
        voice_id="JBFqnCBsd6RMkjVDRZzb",
        name="George (Documentary Male)",
        provider="elevenlabs",
        gender="male",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=True,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Warm, resonant British/international storyteller.",
    ),
    VoiceProfileInfo(
        voice_id="EXAVITQu4vr4xnSDxMaL",
        name="Sarah (Expressive Female)",
        provider="elevenlabs",
        gender="female",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=True,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Clear, engaging female narrator and conversationalist.",
    ),
    VoiceProfileInfo(
        voice_id="pNInz6obpgDQGcFmaJgB",
        name="Adam (Deep Male)",
        provider="elevenlabs",
        gender="male",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=True,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Deep authoritative documentary voice.",
    ),
)


class ElevenLabsVoiceAdapter:
    """HTTPX adapter for ElevenLabs TTS API."""

    provider_name = "elevenlabs"
    supported_languages = frozenset({"Hinglish", "Hindi", "English"})
    supports_emotion = True
    supports_speed = True
    supports_pitch = False
    max_text_length = 5000

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key.strip()

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]:
        if not self._api_key:
            voices = list(ELEVENLABS_CURATED_VOICES)
            return [v for v in voices if not language or language in v.languages]
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    "https://api.elevenlabs.io/v1/voices",
                    headers={"xi-api-key": self._api_key},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    items = [
                        VoiceProfileInfo(
                            voice_id=v["voice_id"],
                            name=v.get("name", v["voice_id"]),
                            provider="elevenlabs",
                            gender=(v.get("labels") or {}).get("gender", "unspecified"),
                            languages=("Hinglish", "Hindi", "English"),
                            supports_emotion=True,
                            supports_speed=True,
                            supports_pitch=False,
                            sample_description=(v.get("labels") or {}).get("description", ""),
                        )
                        for v in data.get("voices", [])[:30]
                    ]
                    if items:
                        return items
        except httpx.HTTPError:
            pass
        return list(ELEVENLABS_CURATED_VOICES)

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
        if not self._api_key:
            raise ProviderConfigurationError(
                "ELEVENLABS_API_KEY is missing.",
                code="MISSING_API_KEY",
                recovery_hint="Set ELEVENLABS_API_KEY in .env or choose another voice provider.",
            )
        if language not in self.supported_languages:
            raise ProviderExecutionError(
                f"ElevenLabs does not support language '{language}'.",
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )

        warnings: list[str] = []
        if settings.pitch != 0.0:
            warnings.append("ElevenLabs does not support direct pitch shifting; pitch ignored.")

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        payload = {
            "text": text,
            "model_id": model or "eleven_multilingual_v2",
            "voice_settings": {
                "stability": max(0.0, min(1.0, settings.stability)),
                "similarity_boost": max(0.0, min(1.0, settings.similarity_boost)),
                "style": max(0.0, min(1.0, settings.style)),
                "speed": max(0.7, min(1.2, settings.speed)),
            },
        }
        try:
            async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
                resp = await client.post(
                    url,
                    headers={
                        "xi-api-key": self._api_key,
                        "Accept": "audio/mpeg",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise ProviderExecutionError(
                f"ElevenLabs request timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"ElevenLabs network error: {type(exc).__name__}",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=True,
            ) from exc

        if resp.status_code in (401, 403):
            raise ProviderConfigurationError(
                "ElevenLabs API key was rejected.",
                code="INVALID_API_KEY",
            )
        if resp.status_code == 429:
            raise ProviderExecutionError(
                "ElevenLabs rate limit exceeded.",
                code="RATE_LIMIT_EXCEEDED",
                status_code=429,
                retryable=True,
            )
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"ElevenLabs API error ({resp.status_code}): {resp.text[:250]}",
                code="VOICE_GENERATION_FAILED",
                status_code=502,
                retryable=resp.status_code >= 500,
            )

        if not resp.content:
            raise ProviderExecutionError(
                "ElevenLabs returned empty audio bytes.",
                code="EMPTY_AUDIO_RESPONSE",
                status_code=502,
                retryable=True,
            )

        est_duration = round(max(0.5, len(text.split()) / 2.3 / max(0.7, settings.speed)), 2)
        est_cost = round((len(text) / 1000.0) * 0.18, 6)
        return VoiceSynthesisResult(
            audio_bytes=resp.content,
            file_extension="mp3",
            mime_type="audio/mpeg",
            duration_seconds=est_duration,
            provider=self.provider_name,
            model=model or "eleven_multilingual_v2",
            voice_id=voice_id,
            characters_billed=len(text),
            estimated_cost_usd=est_cost,
            warnings=warnings,
        )
