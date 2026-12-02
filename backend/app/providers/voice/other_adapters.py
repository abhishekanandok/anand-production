"""OpenAI TTS and Google Cloud TTS voice provider adapters."""

from __future__ import annotations

import base64

import httpx
import openai
from openai import AsyncOpenAI

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.voice.base import (
    VoiceProfileInfo,
    VoiceSettings,
    VoiceSynthesisResult,
)

OPENAI_TTS_VOICES: tuple[VoiceProfileInfo, ...] = (
    VoiceProfileInfo(
        voice_id="onyx",
        name="Onyx (Deep Male)",
        provider="openai_tts",
        gender="male",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Deep documentary male voice.",
    ),
    VoiceProfileInfo(
        voice_id="nova",
        name="Nova (Clear Female)",
        provider="openai_tts",
        gender="female",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Energetic, clear female voice.",
    ),
    VoiceProfileInfo(
        voice_id="alloy",
        name="Alloy (Neutral)",
        provider="openai_tts",
        gender="neutral",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Balanced neutral voice.",
    ),
    VoiceProfileInfo(
        voice_id="echo",
        name="Echo (Male Conversational)",
        provider="openai_tts",
        gender="male",
        languages=("Hinglish", "Hindi", "English"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=False,
        sample_description="Conversational male speaker.",
    ),
)

GOOGLE_TTS_VOICES: tuple[VoiceProfileInfo, ...] = (
    VoiceProfileInfo(
        voice_id="hi-IN-Wavenet-B",
        name="hi-IN-Wavenet-B (Male)",
        provider="google_tts",
        gender="male",
        languages=("Hinglish", "Hindi"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=True,
        sample_description="Indian Hindi/Hinglish male WaveNet voice.",
    ),
    VoiceProfileInfo(
        voice_id="hi-IN-Wavenet-A",
        name="hi-IN-Wavenet-A (Female)",
        provider="google_tts",
        gender="female",
        languages=("Hinglish", "Hindi"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=True,
        sample_description="Indian Hindi/Hinglish female WaveNet voice.",
    ),
    VoiceProfileInfo(
        voice_id="en-IN-Wavenet-D",
        name="en-IN-Wavenet-D (Female Indian English)",
        provider="google_tts",
        gender="female",
        languages=("English", "Hinglish"),
        supports_emotion=False,
        supports_speed=True,
        supports_pitch=True,
        sample_description="Indian English female voice.",
    ),
)


class OpenAITTSAdapter:
    """Adapter for OpenAI Text-to-Speech API."""

    provider_name = "openai_tts"
    supported_languages = frozenset({"Hinglish", "Hindi", "English"})
    supports_emotion = False
    supports_speed = True
    supports_pitch = False
    max_text_length = 4096

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key.strip()

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]:
        return [v for v in OPENAI_TTS_VOICES if not language or language in v.languages]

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
                "OPENAI_API_KEY is missing for OpenAI TTS.",
                code="MISSING_API_KEY",
            )
        if language not in self.supported_languages:
            raise ProviderExecutionError(
                f"OpenAI TTS does not support '{language}'.",
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )

        warnings: list[str] = []
        if settings.pitch != 0.0:
            warnings.append("OpenAI TTS does not support pitch adjustment; pitch ignored.")

        client = AsyncOpenAI(api_key=self._api_key, timeout=float(timeout_seconds))
        try:
            resp = await client.audio.speech.create(
                model=model or "tts-1",
                voice=voice_id,
                input=text,
                speed=max(0.25, min(4.0, settings.speed)),
                response_format="mp3",
            )
            audio_bytes = resp.read()
        except openai.APITimeoutError as exc:
            raise ProviderExecutionError(
                f"OpenAI TTS timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except openai.AuthenticationError as exc:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY was rejected.", code="INVALID_API_KEY"
            ) from exc
        except openai.RateLimitError as exc:
            raise ProviderExecutionError(
                "OpenAI TTS rate limit exceeded.",
                code="RATE_LIMIT_EXCEEDED",
                status_code=429,
                retryable=True,
            ) from exc
        except Exception as exc:
            raise ProviderExecutionError(
                f"OpenAI TTS failed: {exc}",
                code="VOICE_GENERATION_FAILED",
                status_code=502,
                retryable=True,
            ) from exc
        finally:
            await client.close()

        est_duration = round(max(0.5, len(text.split()) / 2.3 / max(0.25, settings.speed)), 2)
        est_cost = round((len(text) / 1_000_000) * 15.0, 6)
        return VoiceSynthesisResult(
            audio_bytes=audio_bytes,
            file_extension="mp3",
            mime_type="audio/mpeg",
            duration_seconds=est_duration,
            provider=self.provider_name,
            model=model or "tts-1",
            voice_id=voice_id,
            characters_billed=len(text),
            estimated_cost_usd=est_cost,
            warnings=warnings,
        )


class GoogleTTSAdapter:
    """Adapter for Google Cloud Text-to-Speech REST API."""

    provider_name = "google_tts"
    supported_languages = frozenset({"Hinglish", "Hindi", "English"})
    supports_emotion = False
    supports_speed = True
    supports_pitch = True
    max_text_length = 5000

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key.strip()

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]:
        return [v for v in GOOGLE_TTS_VOICES if not language or language in v.languages]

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
                "GOOGLE_TTS_API_KEY is missing.",
                code="MISSING_API_KEY",
            )
        if language not in self.supported_languages:
            raise ProviderExecutionError(
                f"Google TTS does not support '{language}'.",
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )

        lang_code = "-".join(voice_id.split("-")[:2]) if "-" in voice_id else "hi-IN"
        payload = {
            "input": {"text": text},
            "voice": {"languageCode": lang_code, "name": voice_id},
            "audioConfig": {
                "audioEncoding": "MP3",
                "speakingRate": max(0.25, min(4.0, settings.speed)),
                "pitch": max(-20.0, min(20.0, settings.pitch)),
            },
        }
        try:
            async with httpx.AsyncClient(timeout=float(timeout_seconds)) as client:
                resp = await client.post(
                    f"https://texttospeech.googleapis.com/v1/text:synthesize?key={self._api_key}",
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise ProviderExecutionError(
                f"Google TTS timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"Google TTS network error: {type(exc).__name__}",
                code="PROVIDER_OUTAGE",
                status_code=502,
                retryable=True,
            ) from exc

        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Google TTS API error ({resp.status_code}): {resp.text[:250]}",
                code="VOICE_GENERATION_FAILED",
                status_code=502,
                retryable=resp.status_code >= 500,
            )

        audio_b64 = resp.json().get("audioContent", "")
        if not audio_b64:
            raise ProviderExecutionError(
                "Google TTS returned empty audio content.",
                code="EMPTY_AUDIO_RESPONSE",
                status_code=502,
            )
        audio_bytes = base64.b64decode(audio_b64)
        est_duration = round(max(0.5, len(text.split()) / 2.3 / max(0.25, settings.speed)), 2)
        est_cost = round((len(text) / 1_000_000) * 16.0, 6)
        return VoiceSynthesisResult(
            audio_bytes=audio_bytes,
            file_extension="mp3",
            mime_type="audio/mpeg",
            duration_seconds=est_duration,
            provider=self.provider_name,
            model=model or "wavenet",
            voice_id=voice_id,
            characters_billed=len(text),
            estimated_cost_usd=est_cost,
        )
