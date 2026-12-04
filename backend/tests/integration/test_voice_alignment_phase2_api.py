"""Integration tests for Drishyya Phase 2 Script, Plan Artifacts, Gemini Alignment & Audio Upload."""

from __future__ import annotations

import json
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.schemas.render import SubtitleConfig
from app.services.subtitle_service import build_subtitle_cues, render_ass
from tests.conftest import InMemoryMongoBackend


def _phase2_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = dict(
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
        transcription_provider="mock",
        transcription_model="mock-whisper-v1",
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_research_script_and_plan_artifacts_written_atomically(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase2_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "James Webb Deep Field",
                "production_mode": "documentary",
                "language": "Hinglish",
                "target_audience": "Curious Indian sci-tech viewers",
                "tone": "Awe-inspiring",
            },
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        sc = await ac.post(f"/api/v1/projects/{pid}/script", json={})
        assert sc.status_code == 200

        pdir = tmp_path / "storage" / "projects" / pid
        assert (pdir / "research.json").is_file()
        assert (pdir / "plan.json").is_file()
        assert (pdir / "script.json").is_file()

        plan = json.loads((pdir / "plan.json").read_text(encoding="utf-8"))
        assert plan["production_mode"] == "documentary"
        assert plan["target_audience"] == "Curious Indian sci-tech viewers"
        assert plan["tone"] == "Awe-inspiring"


async def test_voice_word_alignment_writes_voice_json_and_syncs_ass_subtitles(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase2_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Quantum Computing", "language": "Hinglish"},
        )
        pid = proj.json()["id"]

        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")

        aligned = await ac.post(f"/api/v1/projects/{pid}/voice/align", json={})
        assert aligned.status_code == 200
        manifest = aligned.json()
        assert manifest["alignment_provider"] == "mock"
        assert len(manifest["segments"]) == 3
        assert manifest["total_duration_seconds"] > 0

        # Verify monotonic sequential timeline offsets across segments & words
        prev_end = -0.1
        for seg in manifest["segments"]:
            assert seg["start"] >= prev_end
            assert seg["end"] > seg["start"]
            assert len(seg["words"]) >= 3
            assert seg["words"][0]["start"] >= seg["start"]
            assert seg["words"][-1]["end"] <= seg["end"] + 0.05
            prev_end = seg["end"]

        voice_json_path = tmp_path / "storage" / "projects" / pid / "voice.json"
        assert voice_json_path.is_file()
        disk_manifest = json.loads(voice_json_path.read_text(encoding="utf-8"))
        assert len(disk_manifest["segments"]) == 3

        dialogues = (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]
        assert len(dialogues[0]["word_timings"]) >= 3
        cues = build_subtitle_cues(dialogues)
        ass_text = render_ass(cues, SubtitleConfig(), 1920, 1080)
        assert "{\\k" in ass_text


async def test_mode4_audio_to_video_upload_ingests_audio_and_aligns_words(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase2_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "Podcast Clip Conversion",
                "production_mode": "audio_to_video",
                "language": "Hinglish",
            },
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        up = await ac.post(
            f"/api/v1/projects/{pid}/voice/upload-audio",
            files={"file": ("narration.mp3", b"ID3MOCKAUDIODATA1234", "audio/mpeg")},
            data={"speaker_name": "Host Anand"},
        )
        assert up.status_code == 200
        mdata = up.json()
        assert len(mdata["segments"]) >= 1
        assert mdata["segments"][0]["speaker_name"] == "Host Anand"
        assert len(mdata["segments"][0]["words"]) >= 3

        voice_file = tmp_path / "storage" / "projects" / pid / "voice.json"
        assert voice_file.is_file()

        proj_after = (await ac.get(f"/api/v1/projects/{pid}")).json()
        assert proj_after["current_stage"] == "storyboard"


async def test_transcription_missing_api_key_raises_422_without_silent_fallback(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(
        settings=_phase2_settings(
            tmp_path,
            transcription_provider="gemini",
            transcription_model="gemini-3.5-flash-lite",
            gemini_api_key=None,
        ),
        db_backend=db,
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "AI Ethics"})
        pid = proj.json()["id"]
        res = await ac.post(f"/api/v1/projects/{pid}/voice/align", json={})
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "MISSING_API_KEY"
