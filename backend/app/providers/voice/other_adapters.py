"""Google Cloud Text-to-Speech voice provider adapter."""

from __future__ import annotations

import base64
import logging

import httpx

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.voice.base import (
    VoiceProfileInfo,
    VoiceSettings,
    VoiceSynthesisResult,
)

logger = logging.getLogger(__name__)

GOOGLE_TTS_VOICES: tuple[VoiceProfileInfo, ...] = (
    VoiceProfileInfo(
        voice_id="hi-IN-Wavenet-B",
        name="hi-IN-Wavenet-B (Male)",
        provider="google_tts",
        gender="male",
        languages=("Hinglish", "Hindi", "Bhojpuri"),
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
        languages=("Hinglish", "Hindi", "Bhojpuri"),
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


class GoogleTTSAdapter:
    """Adapter for Google Cloud Text-to-Speech REST API."""

    provider_name = "google_tts"
    supported_languages = frozenset({"Hinglish", "Hindi", "English", "Bhojpuri"})
    supports_emotion = False
    supports_speed = True
    supports_pitch = True
    max_text_length = 5000

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key.strip()

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]:
        """Every Google Cloud TTS voice for Indian & English locales (live catalog).

        Falls back to a small curated list when no key is configured or the API is unreachable.
        """
        voices = await self._fetch_catalog() if self._api_key else []
        if not voices:
            voices = list(GOOGLE_TTS_VOICES)
        return [v for v in voices if not language or language in v.languages]

    async def _fetch_catalog(self) -> list[VoiceProfileInfo]:
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    "https://texttospeech.googleapis.com/v1/voices",
                    params={"key": self._api_key},
                )
            if resp.status_code >= 400:
                logger.warning("[GoogleTTS] Voice catalog unavailable (%s)", resp.status_code)
                return []
            raw = resp.json().get("voices") or []
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("[GoogleTTS] Voice catalog fetch failed: %s", exc)
            return []
        out: list[VoiceProfileInfo] = []
        for v in raw:
            codes = list(v.get("languageCodes") or [])
            langs: set[str] = set()
            if any(c.startswith("hi-") for c in codes):
                langs |= {"Hindi", "Hinglish", "Bhojpuri"}
            if any(c == "en-IN" for c in codes):
                langs |= {"English", "Hinglish"}
            elif any(c.startswith("en-") for c in codes):
                langs.add("English")
            if not langs:
                continue
            name = str(v.get("name") or "")
            gender = str(v.get("ssmlGender") or "neutral").lower()
            tier = next(
                (
                    t
                    for t in (
                        "Chirp3-HD",
                        "Chirp-HD",
                        "Studio",
                        "Neural2",
                        "Wavenet",
                        "News",
                        "Polyglot",
                        "Standard",
                    )
                    if t in name
                ),
                "Voice",
            )
            out.append(
                VoiceProfileInfo(
                    voice_id=name,
                    name=f"{name} ({gender.title()})",
                    provider="google_tts",
                    gender=gender,
                    languages=tuple(sorted(langs)),
                    supports_emotion=False,
                    supports_speed=True,
                    supports_pitch="Chirp" not in name,
                    sample_description=f"Google Cloud {tier} voice, {', '.join(codes)}.",
                )
            )
        return out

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
