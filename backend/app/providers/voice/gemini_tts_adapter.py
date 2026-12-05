"""Google Gemini Text-to-Speech adapter using the GenAI v1beta speech API."""

from __future__ import annotations

import asyncio
import io
import re
import wave

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError
from app.providers.gemini.debug_log import (
    log_gemini_error,
    log_gemini_request,
    log_gemini_response,
)
from app.providers.voice.base import (
    VoiceProfileInfo,
    VoiceSettings,
    VoiceSynthesisResult,
)

# All 30 Gemini TTS prebuilt voices with Google's published character for each voice.
# (voice_id, gender, character, casting hint)
_GEMINI_VOICE_TABLE: tuple[tuple[str, str, str, str], ...] = (
    ("Zephyr", "female", "Bright", "bright upbeat host or young heroine"),
    ("Puck", "male", "Upbeat", "playful energetic sidekick or cartoon character"),
    ("Charon", "male", "Informative", "authoritative documentary narrator"),
    ("Kore", "female", "Firm", "confident expert or anchor"),
    ("Fenrir", "male", "Excitable", "excited storyteller or hype narrator"),
    ("Leda", "female", "Youthful", "teen or child character"),
    ("Orus", "male", "Firm", "serious officer, father figure or villain"),
    ("Aoede", "female", "Breezy", "warm friendly conversational host"),
    ("Callirrhoe", "female", "Easy-going", "relaxed friend or vlogger"),
    ("Autonoe", "female", "Bright", "curious explainer or student"),
    ("Enceladus", "male", "Breathy", "mysterious, intimate or thriller narration"),
    ("Iapetus", "male", "Clear", "clear explainer or teacher"),
    ("Umbriel", "male", "Easy-going", "laid-back friend or comic relief"),
    ("Algieba", "male", "Smooth", "smooth storyteller or charming lead"),
    ("Despina", "female", "Smooth", "elegant narrator or brand voice"),
    ("Erinome", "female", "Clear", "clear presenter or scientist"),
    ("Algenib", "male", "Gravelly", "rough old man, pirate or gritty character"),
    ("Rasalgethi", "male", "Informative", "news reader or lecturer"),
    ("Laomedeia", "female", "Upbeat", "cheerful cartoon or kids character"),
    ("Achernar", "female", "Soft", "gentle mother, calm guide or bedtime story"),
    ("Alnilam", "male", "Firm", "commanding leader or coach"),
    ("Schedar", "male", "Even", "neutral balanced narrator"),
    ("Gacrux", "female", "Mature", "grandmother, elder or wise mentor"),
    ("Pulcherrima", "female", "Forward", "assertive reporter or debater"),
    ("Achird", "male", "Friendly", "friendly helper or shopkeeper"),
    ("Zubenelgenubi", "male", "Casual", "casual young guy or street character"),
    ("Vindemiatrix", "female", "Gentle", "kind teacher or nurse"),
    ("Sadachbia", "male", "Lively", "lively kid, animated hero or game host"),
    ("Sadaltager", "male", "Knowledgeable", "professor or wise expert"),
    ("Sulafat", "female", "Warm", "warm motherly narrator"),
)

# How Gemini TTS should deliver a language it has no dedicated locale for.
_DELIVERY: dict[str, str] = {
    "Bhojpuri": (
        "Say this in Bhojpuri, with the natural accent, rhythm and warmth of a speaker from "
        "Bihar (Bhojpur, Siwan, Chhapra), not textbook Hindi; read names as names"
    ),
}


def delivery_direction(language: str) -> str:
    return _DELIVERY.get(language, "")


GEMINI_TTS_VOICES: tuple[VoiceProfileInfo, ...] = tuple(
    VoiceProfileInfo(
        voice_id=vid,
        name=f"{vid} ({trait} {gender.title()})",
        provider="gemini",
        gender=gender,
        languages=("English", "Hinglish", "Hindi", "Bhojpuri"),
        supports_emotion=True,
        supports_speed=False,
        supports_pitch=False,
        sample_description=f"{trait} voice. Good for: {hint}.",
    )
    for vid, gender, trait, hint in _GEMINI_VOICE_TABLE
)

_VOICE_CANONICAL: dict[str, str] = {v.voice_id.lower(): v.voice_id for v in GEMINI_TTS_VOICES}


def _pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _wav_duration_seconds(wav_bytes: bytes, fallback_text: str) -> float:
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or 24000
            if frames > 0:
                return round(frames / float(rate), 3)
    except Exception:
        pass
    return round(max(0.5, len(fallback_text.split()) / 2.3), 2)


class GeminiVoiceAdapter:
    """Google Gemini native Text-to-Speech adapter via v1beta generate_content."""

    provider_name = "gemini"
    supported_languages = frozenset({"Hinglish", "Hindi", "English", "Bhojpuri"})
    supports_emotion = True
    supports_speed = False
    supports_pitch = False
    max_text_length = 4500

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key.strip()
        self._client = (
            genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(api_version="v1beta"),
            )
            if self._api_key
            else None
        )

    async def list_voices(self, language: str | None = None) -> list[VoiceProfileInfo]:
        return [v for v in GEMINI_TTS_VOICES if not language or language in v.languages]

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
        if not self._api_key or self._client is None:
            raise ProviderConfigurationError(
                "GEMINI_API_KEY is missing for Gemini TTS.",
                code="MISSING_API_KEY",
            )
        if language not in self.supported_languages:
            raise ProviderExecutionError(
                f"Gemini TTS does not support '{language}'.",
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )

        warnings: list[str] = []
        raw_voice = (voice_id or "").strip()
        resolved_voice = _VOICE_CANONICAL.get(raw_voice.lower())
        if not resolved_voice:
            resolved_voice = "Aoede" if "female" in raw_voice.lower() else "Fenrir"
            warnings.append(
                f"Voice '{voice_id}' is not a Gemini prebuilt voice; mapped to '{resolved_voice}'."
            )

        chosen_model = (model or "gemini-3.8-flash-tts").strip()
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=resolved_voice)
                )
            ),
        )

        direction = delivery_direction(language)
        if direction:
            # Gemini TTS follows a spoken-style prefix ("Say ...: <text>") without reading it.
            text = f"{direction}: {text}"

        start_time = log_gemini_request(
            operation="models.generate_content (tts)",
            model=chosen_model,
            payload={"contents": text, "config": config},
        )
        try:
            resp = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=chosen_model,
                    contents=text,
                    config=config,
                ),
                timeout=timeout_seconds,
            )
        except TimeoutError as exc:
            log_gemini_error(
                operation="models.generate_content (tts)",
                model=chosen_model,
                start_time=start_time,
                error=exc,
            )
            raise ProviderExecutionError(
                f"Gemini TTS timed out after {timeout_seconds}s.",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except genai_errors.APIError as exc:
            log_gemini_error(
                operation="models.generate_content (tts)",
                model=chosen_model,
                start_time=start_time,
                error=exc,
            )
            code = getattr(exc, "code", 500) or 500
            if code in (401, 403):
                raise ProviderConfigurationError(
                    "GEMINI_API_KEY was rejected.", code="INVALID_API_KEY"
                ) from exc
            if code == 402:
                raise ProviderExecutionError(
                    "Google AI Studio prepayment credits are depleted (402 RESOURCE_EXHAUSTED).",
                    code="QUOTA_EXCEEDED",
                    status_code=402,
                    retryable=False,
                    recovery_hint="Top up Google AI Studio billing/credits for GEMINI_API_KEY.",
                ) from exc
            if code == 429:
                raise ProviderExecutionError(
                    "Gemini TTS rate limit exceeded.",
                    code="RATE_LIMIT_EXCEEDED",
                    status_code=429,
                    retryable=True,
                ) from exc
            if code == 404:
                raise ProviderConfigurationError(
                    f"Gemini TTS model '{chosen_model}' is unavailable ({exc}).",
                    code="UNSUPPORTED_MODEL",
                ) from exc
            raise ProviderExecutionError(
                f"Gemini TTS failed ({code}): {exc}",
                code="VOICE_GENERATION_FAILED",
                status_code=502,
                retryable=code >= 500,
            ) from exc

        candidates = getattr(resp, "candidates", None) or []
        parts = (
            getattr(getattr(candidates[0], "content", None), "parts", None) or []
            if candidates
            else []
        )
        audio_part = next(
            (
                p.inline_data
                for p in parts
                if getattr(p, "inline_data", None) and getattr(p.inline_data, "data", None)
            ),
            None,
        )
        if not audio_part:
            raise ProviderExecutionError(
                "Gemini TTS returned no audio bytes.",
                code="EMPTY_AUDIO_RESPONSE",
                status_code=502,
            )

        raw_bytes = bytes(audio_part.data)
        mime = str(getattr(audio_part, "mime_type", "") or "audio/wav")
        if "l16" in mime.lower() or "pcm" in mime.lower():
            rate_match = re.search(r"rate=(\d+)", mime)
            sample_rate = int(rate_match.group(1)) if rate_match else 24000
            audio_bytes = _pcm16_to_wav(raw_bytes, sample_rate=sample_rate)
            mime = "audio/wav"
        else:
            audio_bytes = raw_bytes

        est_duration = _wav_duration_seconds(audio_bytes, text)
        log_gemini_response(
            operation="models.generate_content (tts)",
            model=chosen_model,
            start_time=start_time,
            delivered={
                "mime_type": mime if "wav" in mime else "audio/wav",
                "audio_bytes": len(audio_bytes),
                "duration_seconds": est_duration,
                "voice_id": resolved_voice,
            },
        )
        est_cost = round((len(text) / 1_000_000) * 10.0, 6)
        return VoiceSynthesisResult(
            audio_bytes=audio_bytes,
            file_extension="wav",
            mime_type=mime if "wav" in mime else "audio/wav",
            duration_seconds=est_duration,
            provider=self.provider_name,
            model=chosen_model,
            voice_id=resolved_voice,
            characters_billed=len(text),
            estimated_cost_usd=est_cost,
            warnings=warnings,
        )
