"""Voice cloning: record a sample + Google's consent sentence, get a reusable voice.

The creator records (or uploads) up to 10 s of the voice and the fixed consent statement read by
the voice's owner. Both are converted to mono 24 kHz LINEAR16 WAV (Google's input), a voice
cloning key is created once and stored server-side only (it is never returned by the API), and
the voice can then narrate videos (project.voice_clone_id).
"""

from __future__ import annotations

import base64
import io
import logging
import shutil
import uuid
import wave
from typing import Any

from app.config import Settings
from app.core.exceptions import StudioError
from app.core.storage import StorageService, sanitize_filename
from app.core.subprocess_utils import run_subprocess
from app.providers.voice.google_clone import (
    CONSENT_SCRIPTS,
    MODEL_NAME,
    PRICE_PER_MILLION_CHARS,
    GoogleVoiceCloneClient,
)
from app.repositories.voice_clone_repo import VoiceCloneRepository

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_SECONDS = 10.0
MIN_SECONDS = 3.0


def wav_duration(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except Exception:
        return 0.0


def _mono_pcm_wav(data: bytes) -> bytes | None:
    """A mono 16-bit WAV trimmed to 10 s, or None when the file needs converting."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2:
                return None
            rate = w.getframerate()
            frames = w.readframes(min(w.getnframes(), int(rate * MAX_SECONDS)))
    except Exception:
        return None
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return out.getvalue()


def public_clone(doc: dict[str, Any]) -> dict[str, Any]:
    """API view of a clone: never includes the voice cloning key."""
    return {
        "id": doc["id"],
        "name": doc["name"],
        "language_code": doc["language_code"],
        "reference_seconds": doc.get("reference_seconds", 0.0),
        "created_at": doc.get("created_at"),
    }


class VoiceCloneService:
    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        repo: VoiceCloneRepository,
        client: Any = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._repo = repo
        self._client = client or GoogleVoiceCloneClient(settings)

    def status(self) -> dict[str, Any]:
        ok, reason = self._client.status()
        return {
            "configured": ok,
            "detail": reason,
            "languages": sorted(CONSENT_SCRIPTS),
            "consent_scripts": CONSENT_SCRIPTS,
            "price_per_million_chars_usd": PRICE_PER_MILLION_CHARS,
        }

    async def _to_wav(self, data: bytes, label: str) -> bytes:
        """Any browser/phone recording -> mono 24 kHz 16-bit WAV, at most 10 s."""
        if not data:
            raise StudioError(f"The {label} recording is empty.", code="EMPTY_AUDIO", status_code=422)
        if len(data) > MAX_UPLOAD_BYTES:
            raise StudioError(f"The {label} recording is too large.", code="FILE_TOO_LARGE", status_code=413)
        ready = _mono_pcm_wav(data)
        if ready is not None:  # already what Google wants (any sample rate is accepted)
            return ready
        exe = shutil.which(self._settings.ffmpeg_executable or "ffmpeg")
        if not exe:
            raise StudioError("FFmpeg is required to prepare recordings.", code="FFMPEG_MISSING", status_code=503)
        tmp = self._storage.resolve_within_root("voice_clones", "tmp")
        tmp.mkdir(parents=True, exist_ok=True)
        src = tmp / f"{uuid.uuid4().hex}.in"
        dst = tmp / f"{uuid.uuid4().hex}.wav"
        src.write_bytes(data)
        try:
            rc, _o, err = await run_subprocess(
                [exe, "-y", "-i", str(src), "-t", f"{MAX_SECONDS}", "-ac", "1", "-ar", "24000",
                 "-c:a", "pcm_s16le", str(dst)],
                timeout=60,
                timeout_code="FFMPEG_TIMEOUT",
                timeout_label="voice sample conversion",
            )
            if rc != 0 or not dst.exists():
                raise StudioError(
                    f"Could not read the {label} recording (use WAV, MP3, M4A or a browser recording).",
                    code="BAD_AUDIO",
                    status_code=422,
                )
            return dst.read_bytes()
        finally:
            src.unlink(missing_ok=True)
            dst.unlink(missing_ok=True)

    async def create(
        self,
        *,
        name: str,
        language_code: str,
        reference: bytes,
        consent: bytes,
        owner_confirmed: bool,
    ) -> dict[str, Any]:
        if not owner_confirmed:
            raise StudioError(
                "Confirm that this is your voice or that its owner agreed to cloning.",
                code="CONSENT_REQUIRED",
                status_code=422,
            )
        if language_code not in CONSENT_SCRIPTS:
            raise StudioError(
                f"Voice cloning supports {', '.join(sorted(CONSENT_SCRIPTS))}.",
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )
        name = " ".join((name or "").split())[:60]
        if len(name) < 2:
            raise StudioError("Give the voice a name.", code="NAME_REQUIRED", status_code=422)
        ref_wav = await self._to_wav(reference, "voice sample")
        consent_wav = await self._to_wav(consent, "consent")
        ref_seconds = wav_duration(ref_wav)
        if ref_seconds < MIN_SECONDS:
            raise StudioError(
                f"The voice sample is {ref_seconds:.1f}s; record at least {MIN_SECONDS:.0f}s "
                "(close to 10 s gives the best clone).",
                code="SAMPLE_TOO_SHORT",
                status_code=422,
            )
        key = await self._client.create_key(
            reference_wav=ref_wav, consent_wav=consent_wav, language_code=language_code
        )
        # Keep the consent recording with the voice: it is the owner's permission on record.
        folder = self._storage.resolve_within_root("voice_clones", sanitize_filename(uuid.uuid4().hex))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "consent.wav").write_bytes(consent_wav)
        (folder / "reference.wav").write_bytes(ref_wav)
        doc = await self._repo.create(
            {
                "name": name,
                "language_code": language_code,
                "voice_cloning_key": key,
                "reference_seconds": round(ref_seconds, 1),
                "consent_script": CONSENT_SCRIPTS[language_code],
                "consent_path": str((folder / "consent.wav").relative_to(self._storage.root.parent)),
                "owner_confirmed": True,
            }
        )
        logger.info("[VoiceClone] Created voice '%s' (%s)", name, language_code)
        return public_clone(doc)

    async def list(self) -> list[dict[str, Any]]:
        return [public_clone(d) for d in await self._repo.list()]

    async def delete(self, clone_id: str) -> None:
        await self._repo.delete(clone_id)

    async def synthesize(self, clone_id: str, text: str) -> tuple[bytes, dict[str, Any]]:
        doc = await self._repo.get(clone_id)
        audio = await self._client.synthesize(
            text=text, key=doc["voice_cloning_key"], language_code=doc["language_code"]
        )
        return audio, doc

    async def preview(self, clone_id: str, text: str) -> dict[str, Any]:
        text = " ".join((text or "").split())[:300]
        if not text:
            raise StudioError("Type something for the voice to say.", code="EMPTY_TEXT", status_code=422)
        audio, doc = await self.synthesize(clone_id, text)
        return {
            "mime_type": "audio/wav",
            "duration_seconds": round(wav_duration(audio), 2),
            "audio_base64": base64.b64encode(audio).decode("ascii"),
            "voice": public_clone(doc),
        }


def clone_cost(text: str) -> float:
    return round(len(text) * PRICE_PER_MILLION_CHARS / 1_000_000, 6)


__all__ = ["MODEL_NAME", "VoiceCloneService", "clone_cost", "public_clone", "wav_duration"]
