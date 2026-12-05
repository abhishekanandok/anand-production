"""Google Cloud Text-to-Speech, Chirp 3: Instant Custom Voice (voice cloning).

API (v1beta1, global host):
* POST /v1beta1/voices:generateVoiceCloningKey  {reference_audio, voice_talent_consent,
  consent_script, language_code}  ->  {voiceCloningKey}
* POST /v1beta1/text:synthesize  {input, voice: {language_code, voice_clone:
  {voice_cloning_key}}, audioConfig}  ->  {audioContent}

Unlike Gemini, this API does NOT take an API key: it needs Google Cloud credentials (a service
account or application-default credentials) with a quota project, and Google allow-lists the
feature per project (request access through Google Cloud sales). The consent sentence is fixed
by Google per language and must be recorded by the voice's owner.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import Any

import httpx

from app.config import Settings
from app.core.exceptions import ProviderConfigurationError, ProviderExecutionError

logger = logging.getLogger(__name__)

API = "https://texttospeech.googleapis.com/v1beta1"
_SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]
MODEL_NAME = "chirp3-instant-custom-voice"
PRICE_PER_MILLION_CHARS = 60.0  # US$, Google Cloud TTS pricing (no free tier)

# Google's required consent statements (custom wording is not allowed).
CONSENT_SCRIPTS: dict[str, str] = {
    "hi-IN": (
        "मैं इस आवाज का मालिक हूं और मैं सिंथेटिक आवाज मॉडल बनाने के लिए Google को इस आवाज का "
        "उपयोग करने की सहमति देता हूं"
    ),
    "en-US": (
        "I am the owner of this voice and I consent to Google using this voice to create a "
        "synthetic voice model."
    ),
    "en-IN": (
        "I am the owner of this voice and I consent to Google using this voice to create a "
        "synthetic voice model."
    ),
}

# Studio language -> clone locale (Bhojpuri/Hinglish are voiced with the Hindi locale).
LANGUAGE_LOCALE = {"Hindi": "hi-IN", "Hinglish": "hi-IN", "Bhojpuri": "hi-IN", "English": "en-IN"}


class GoogleVoiceCloneClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._credentials: Any = None

    def status(self) -> tuple[bool, str]:
        """(configured?, what is missing) without calling Google."""
        if not self._settings.google_cloud_project:
            return False, (
                "Set GOOGLE_CLOUD_PROJECT (a Google Cloud project allow-listed for Chirp 3 "
                "Instant Custom Voice) and Google Cloud credentials."
            )
        try:
            self._load_credentials()
        except ProviderConfigurationError as exc:
            return False, exc.message
        return True, "Ready"

    def _load_credentials(self) -> Any:
        if self._credentials is not None:
            return self._credentials
        try:
            import google.auth
            from google.oauth2 import service_account
        except ImportError as exc:  # pragma: no cover - dependency of google-genai
            raise ProviderConfigurationError(
                "google-auth is not installed.", code="MISSING_DEPENDENCY"
            ) from exc
        path = self._settings.google_application_credentials
        try:
            if path:
                creds = service_account.Credentials.from_service_account_file(path, scopes=_SCOPES)
            else:
                creds, _ = google.auth.default(scopes=_SCOPES)
        except Exception as exc:
            raise ProviderConfigurationError(
                "Google Cloud credentials not found. Set GOOGLE_APPLICATION_CREDENTIALS to a "
                "service-account JSON file (or run `gcloud auth application-default login`).",
                code="MISSING_GOOGLE_CLOUD_CREDENTIALS",
            ) from exc
        self._credentials = creds
        return creds

    async def _headers(self) -> dict[str, str]:
        ok, reason = self.status()
        if not ok:
            raise ProviderConfigurationError(reason, code="VOICE_CLONING_NOT_CONFIGURED")
        creds = self._load_credentials()
        if not creds.valid:
            from google.auth.transport.requests import Request

            await asyncio.to_thread(creds.refresh, Request())
        return {
            "Authorization": f"Bearer {creds.token}",
            "x-goog-user-project": str(self._settings.google_cloud_project),
            "Content-Type": "application/json; charset=utf-8",
        }

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        headers = await self._headers()
        async with httpx.AsyncClient(timeout=self._settings.request_timeout_seconds) as client:
            resp = await client.post(f"{API}/{path}", headers=headers, json=body)
        if resp.status_code >= 400:
            try:
                msg = resp.json().get("error", {}).get("message", "")
            except Exception:
                msg = resp.text[:300]
            if resp.status_code in (401, 403):
                raise ProviderConfigurationError(
                    f"Google refused voice cloning ({resp.status_code}): {msg[:240]}. The project "
                    "may not be allow-listed for Instant Custom Voice yet.",
                    code="VOICE_CLONING_FORBIDDEN",
                )
            raise ProviderExecutionError(
                f"Google voice cloning failed ({resp.status_code}): {msg[:240]}",
                code="VOICE_CLONING_FAILED",
                status_code=502,
                retryable=resp.status_code in (429, 500, 503),
            )
        return resp.json()

    async def create_key(
        self, *, reference_wav: bytes, consent_wav: bytes, language_code: str
    ) -> str:
        script = CONSENT_SCRIPTS.get(language_code)
        if not script:
            raise ProviderConfigurationError(
                f"No consent statement for {language_code}.", code="UNSUPPORTED_LANGUAGE"
            )
        data = await self._post(
            "voices:generateVoiceCloningKey",
            {
                "reference_audio": {
                    "audio_config": {"audio_encoding": "LINEAR16"},
                    "content": base64.b64encode(reference_wav).decode("ascii"),
                },
                "voice_talent_consent": {
                    "audio_config": {"audio_encoding": "LINEAR16"},
                    "content": base64.b64encode(consent_wav).decode("ascii"),
                },
                "consent_script": script,
                "language_code": language_code,
            },
        )
        key = data.get("voiceCloningKey") or data.get("voice_cloning_key")
        if not key:
            raise ProviderExecutionError(
                "Google returned no voice cloning key.", code="VOICE_CLONING_FAILED", status_code=502
            )
        return str(key)

    async def synthesize(self, *, text: str, key: str, language_code: str) -> bytes:
        """LINEAR16 WAV bytes (24 kHz mono)."""
        data = await self._post(
            "text:synthesize",
            {
                "input": {"text": text},
                "voice": {"language_code": language_code, "voice_clone": {"voice_cloning_key": key}},
                "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000},
            },
        )
        content = data.get("audioContent")
        if not content:
            raise ProviderExecutionError(
                "Google returned no audio.", code="VOICE_CLONING_FAILED", status_code=502
            )
        return base64.b64decode(content)
