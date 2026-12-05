"""Voice cloning (Google Chirp 3 Instant Custom Voice) with a fake Google client."""

from __future__ import annotations

import io
import wave
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.providers.voice.google_clone import CONSENT_SCRIPTS, GoogleVoiceCloneClient
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import _autopilot_settings


def _wav(seconds: float, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x01" * int(seconds * rate))
    return buf.getvalue()


class _FakeGoogle:
    def __init__(self) -> None:
        self.keys: list[dict] = []
        self.spoken: list[tuple[str, str, str]] = []

    def status(self) -> tuple[bool, str]:
        return True, "Ready"

    async def create_key(self, *, reference_wav: bytes, consent_wav: bytes, language_code: str) -> str:
        self.keys.append({"ref": reference_wav, "consent": consent_wav, "lang": language_code})
        return "SECRET-CLONING-KEY"

    async def synthesize(self, *, text: str, key: str, language_code: str) -> bytes:
        assert key == "SECRET-CLONING-KEY"
        self.spoken.append((text, key, language_code))
        return _wav(1.5, 24000)


def test_unconfigured_client_explains_what_is_missing(tmp_path: Path) -> None:
    settings = _autopilot_settings(tmp_path)
    ok, reason = GoogleVoiceCloneClient(settings).status()
    assert ok is False and "GOOGLE_CLOUD_PROJECT" in reason
    assert CONSENT_SCRIPTS["hi-IN"].startswith("मैं इस आवाज का मालिक हूं")


async def test_clone_a_voice_and_narrate_a_video_with_it(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    google = _FakeGoogle()
    app.state.voice_clone_client = google
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        info = (await ac.get("/api/v1/voice-clones")).json()
        assert info["configured"] is True and info["voices"] == []
        assert "hi-IN" in info["consent_scripts"]

        form = {"name": "Anand (Hindi)", "language_code": "hi-IN"}
        files = {
            "reference": ("sample.wav", _wav(12.0), "audio/wav"),
            "consent": ("consent.wav", _wav(6.0), "audio/wav"),
        }
        # Consent must be confirmed.
        refused = await ac.post(
            "/api/v1/voice-clones", data={**form, "owner_confirmed": "false"}, files=files
        )
        assert refused.status_code == 422 and refused.json()["error"]["code"] == "CONSENT_REQUIRED"
        # Too-short samples are refused.
        short = await ac.post(
            "/api/v1/voice-clones",
            data={**form, "owner_confirmed": "true"},
            files={**files, "reference": ("s.wav", _wav(1.0), "audio/wav")},
        )
        assert short.json()["error"]["code"] == "SAMPLE_TOO_SHORT"

        made = await ac.post(
            "/api/v1/voice-clones", data={**form, "owner_confirmed": "true"}, files=files
        )
        assert made.status_code == 201, made.text
        voice = made.json()
        assert "voice_cloning_key" not in voice and "SECRET" not in made.text
        assert voice["reference_seconds"] == 10.0  # trimmed to Google's 10 s limit
        assert google.keys[0]["lang"] == "hi-IN"
        listed = (await ac.get("/api/v1/voice-clones")).json()
        assert [v["id"] for v in listed["voices"]] == [voice["id"]]
        assert "SECRET" not in str(listed)

        preview = (
            await ac.post(f"/api/v1/voice-clones/{voice['id']}/preview", json={"text": "नमस्ते"})
        ).json()
        assert preview["mime_type"] == "audio/wav" and preview["duration_seconds"] == 1.5

        # A video narrated by the cloned voice.
        pid = (
            await ac.post(
                "/api/v1/projects",
                json={"topic": "Our shop", "language": "Bhojpuri", "voice_clone_id": voice["id"]},
            )
        ).json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        lines = (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]
        cast = (await ac.get(f"/api/v1/projects/{pid}/characters")).json()["items"]
        lead = next((c for c in cast if "narrat" in f"{c['speaker_key']} {c['role']}".lower()), cast[0])
        lead_line = next(d for d in lines if d["speaker_id"] == lead["id"])
        done = (await ac.post(f"/api/v1/dialogues/{lead_line['id']}/generate-audio")).json()
        assert done["voice_provider"] == "google_clone"
        assert done["audio_status"] == "completed" and done["duration_seconds"] == 1.5
        assert google.spoken[-1][2] == "hi-IN"

        assert (await ac.delete(f"/api/v1/voice-clones/{voice['id']}")).status_code == 204
        assert (await ac.get("/api/v1/voice-clones")).json()["voices"] == []
