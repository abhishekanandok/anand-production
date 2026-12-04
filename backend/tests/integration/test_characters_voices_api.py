"""Integration tests for Phase 3 Multi-Character Storytelling and Multiple Voices."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.main import create_app
from app.providers.voice.base import VoiceSettings, VoiceSynthesisResult
from app.providers.voice.mock_voice_adapter import MockVoiceAdapter
from tests.conftest import InMemoryMongoBackend


def _phase3_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        text_provider="mock",
        text_model="mock-model-v1",
        research_provider="mock",
        research_model="mock-model-v1",
        structure_provider="mock",
        structure_model="mock-model-v1",
        voice_provider="mock",
        voice_model="mock-voice-v1",
    )


async def test_multi_speaker_script_to_dialogues_voices_and_audio_mapping(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase3_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "Black Holes Mystery",
                "language": "Hinglish",
                "target_duration_seconds": 180,
            },
        )
        pid = proj.json()["id"]

        # Complete Phase 2 prerequisite
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})

        # Create reusable character and import into project too
        reusable = await ac.post(
            "/api/v1/characters",
            json={
                "speaker_key": "historian",
                "name": "Prof. Sen",
                "role": "Historical narrator",
                "gender_presentation": "male",
                "voice_provider": "mock",
                "voice_id": "mock_narrator_male",
                "is_reusable": True,
            },
        )
        assert reusable.status_code == 201

        # Convert script -> dialogues (auto-creates 3 distinct speakers)
        conv = await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        assert conv.status_code == 200
        dialogues = conv.json()["items"]
        assert len(dialogues) == 3
        assert [d["speaker_key"] for d in dialogues] == [
            "narrator",
            "scientist_female",
            "scientist_male",
        ]

        # Batch generate all audio
        batch = await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")
        assert batch.status_code == 200
        assert batch.json()["succeeded"] == 3
        assert batch.json()["failed"] == 0

        # Verify each dialogue has its own stored audio file, distinct voice_id, and playable WAV
        listed = await ac.get(f"/api/v1/projects/{pid}/dialogues")
        items = listed.json()["items"]
        voice_ids = [d["voice_id"] for d in items]
        assert voice_ids == [
            "mock_narrator_male",
            "mock_scientist_female",
            "mock_scientist_male",
        ]
        for d in items:
            assert d["audio_status"] == "completed"
            assert d["audio_url"] is not None
            audio_resp = await ac.get(d["audio_url"])
            assert audio_resp.status_code == 200
            assert audio_resp.content[:4] == b"RIFF"

        # Reorder dialogues and verify persistence
        reversed_ids = [items[2]["id"], items[0]["id"], items[1]["id"]]
        reordered = await ac.put(
            f"/api/v1/projects/{pid}/dialogues/reorder",
            json={"dialogue_ids": reversed_ids},
        )
        assert reordered.status_code == 200
        assert [d["id"] for d in reordered.json()["items"]] == reversed_ids

        # Regenerate ONLY one dialogue without altering others
        single = await ac.post(f"/api/v1/dialogues/{items[1]['id']}/generate-audio")
        assert single.status_code == 200
        assert single.json()["voice_id"] == "mock_scientist_female"


async def test_voice_edge_cases_missing_voice_empty_long_language_timeout_and_partial_batch(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase3_settings(tmp_path), db_backend=db)

    class _SelectiveFailureAdapter(MockVoiceAdapter):
        supported_languages = frozenset({"English"})  # rejects Hinglish if used
        max_text_length = 40  # forces long dialogue error cleanly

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
            if "TIMEOUT_ME" in text:
                raise ProviderExecutionError(
                    "Voice provider timed out",
                    code="PROVIDER_TIMEOUT",
                    status_code=504,
                    retryable=True,
                )
            if "FAIL_ME" in text:
                raise ProviderExecutionError(
                    "Audio synthesis failed",
                    code="VOICE_GENERATION_FAILED",
                    status_code=502,
                )
            return await super().synthesize(
                text=text,
                voice_id=voice_id,
                language=language,
                emotion=emotion,
                settings=settings,
                model=model,
                timeout_seconds=timeout_seconds,
            )

    def _factory(provider: str):
        if provider == "selective":
            return _SelectiveFailureAdapter()
        return MockVoiceAdapter()

    app.state.voice_adapter_factory = _factory

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Space Time", "language": "English"},
        )
        pid = proj.json()["id"]

        # Character without voice assignment
        no_voice_char = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={
                "speaker_key": "silent_guest",
                "name": "Silent Guest",
                "role": "Guest",
            },
        )
        assert no_voice_char.status_code == 201
        no_voice_id = no_voice_char.json()["id"]

        # Character with selective mock adapter
        sel_char = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={
                "speaker_key": "host",
                "name": "Host",
                "role": "Narrator",
                "voice_provider": "selective",
                "voice_id": "mock_narrator_male",
            },
        )
        sel_id = sel_char.json()["id"]

        # Empty dialogue rejected with 422
        empty_d = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={"section_id": "intro", "speaker_id": sel_id, "text": "   "},
        )
        assert empty_d.status_code == 422

        # Missing voice assignment fails cleanly (422)
        d_missing_voice = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={
                "section_id": "intro",
                "speaker_id": no_voice_id,
                "text": "Hello world",
            },
        )
        assert d_missing_voice.status_code == 201
        miss_res = await ac.post(f"/api/v1/dialogues/{d_missing_voice.json()['id']}/generate-audio")
        assert miss_res.status_code == 422
        assert miss_res.json()["error"]["code"] == "MISSING_VOICE_ASSIGNMENT"

        # Long dialogue fails cleanly (422)
        d_long = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={
                "section_id": "intro",
                "speaker_id": sel_id,
                "text": "This dialogue is definitely way longer than forty characters.",
            },
        )
        long_res = await ac.post(f"/api/v1/dialogues/{d_long.json()['id']}/generate-audio")
        assert long_res.status_code == 422
        assert long_res.json()["error"]["code"] == "DIALOGUE_TOO_LONG"

        # Timeout fails with 504
        d_timeout = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={
                "section_id": "intro",
                "speaker_id": sel_id,
                "text": "TIMEOUT_ME please",
            },
        )
        to_res = await ac.post(f"/api/v1/dialogues/{d_timeout.json()['id']}/generate-audio")
        assert to_res.status_code == 504
        assert to_res.json()["error"]["code"] == "PROVIDER_TIMEOUT"

        # One valid dialogue + one failing dialogue in batch: valid one succeeds!
        d_ok = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={
                "section_id": "intro",
                "speaker_id": sel_id,
                "text": "Short valid line.",
            },
        )
        d_fail = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={
                "section_id": "intro",
                "speaker_id": sel_id,
                "text": "FAIL_ME line.",
            },
        )
        batch = await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")
        assert batch.status_code == 200
        bdata = batch.json()
        assert bdata["succeeded"] == 1
        assert bdata["failed"] >= 1

        listed = await ac.get(f"/api/v1/projects/{pid}/dialogues")
        by_id = {d["id"]: d for d in listed.json()["items"]}
        assert by_id[d_ok.json()["id"]]["audio_status"] == "completed"
        assert by_id[d_fail.json()["id"]]["audio_status"] == "failed"

        # Unsupported language check: switch project to Hinglish with selective adapter (English-only)
        await ac.put(f"/api/v1/projects/{pid}", json={"language": "Hinglish"})
        lang_res = await ac.post(f"/api/v1/dialogues/{d_ok.json()['id']}/generate-audio")
        assert lang_res.status_code == 422
        assert lang_res.json()["error"]["code"] == "UNSUPPORTED_LANGUAGE"

        # Voice preview endpoint returns base64 WAV
        preview = await ac.post(
            "/api/v1/voices/preview",
            json={
                "provider": "mock",
                "voice_id": "mock_scientist_female",
                "text": "Namaste doston!",
                "language": "Hinglish",
            },
        )
        assert preview.status_code == 200
        assert preview.json()["mime_type"] == "audio/wav"
        assert len(preview.json()["audio_base64"]) > 20


async def test_voice_preview_uses_provider_default_model_when_env_uses_different_provider(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _phase3_settings(tmp_path)
    settings.voice_provider = "gemini"
    settings.voice_model = "gemini-3.8-flash-tts"
    app = create_app(settings=settings, db_backend=db)

    seen_models: list[tuple[str, str]] = []

    class _ModelCaptureAdapter(MockVoiceAdapter):
        def __init__(self, provider: str) -> None:
            self.provider_name = provider

        async def synthesize(
            self, *, text, voice_id, language, emotion, settings, model, timeout_seconds=60
        ):
            seen_models.append((self.provider_name, model))
            return await super().synthesize(
                text=text,
                voice_id=voice_id,
                language=language,
                emotion=emotion,
                settings=settings,
                model=model,
                timeout_seconds=timeout_seconds,
            )

    app.state.voice_adapter_factory = lambda provider: _ModelCaptureAdapter(provider)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post(
            "/api/v1/voices/preview",
            json={
                "provider": "google_tts",
                "voice_id": "hi-IN-Chirp3-HD-Charon",
                "text": "Preview line",
                "language": "Hinglish",
            },
        )
        assert res.status_code == 200
        assert seen_models == [("google_tts", "chirp3-hd")]
