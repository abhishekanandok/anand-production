"""Integration tests for Phase 9 Shorts and Social Media Repurposing."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_render_api import _FakeFFmpegEngine


def _phase9_settings(tmp_path: Path) -> Settings:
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


async def test_shorts_extraction_editing_and_9_16_vertical_render(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase9_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _FakeFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "Black Holes",
                "language": "Hinglish",
                "output_format": "YouTube 16:9",
            },
        )
        pid = proj.json()["id"]

        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"title": "Hook Orbit", "duration_seconds": 12, "visual_prompt": "Black hole"},
        )

        # Invalid duration preset rejected (422)
        bad_dur = await ac.post(
            f"/api/v1/projects/{pid}/shorts",
            json={"target_duration_seconds": 25},
        )
        assert bad_dur.status_code == 422

        # Extract 30s YouTube Short with smart vertical reframing
        ext = await ac.post(
            f"/api/v1/projects/{pid}/shorts",
            json={
                "target_duration_seconds": 30,
                "platform_preset": "youtube_shorts",
                "count": 1,
            },
        )
        assert ext.status_code == 200
        short = ext.json()["items"][0]
        sid = short["id"]
        assert short["aspect_ratio"] == "9:16"
        assert short["resolution"] == "1080x1920"
        assert short["reframing_strategy"] == "vertical_rerender"
        assert short["platform_preset"] == "youtube_shorts"

        # Edit caption & approve
        upd = await ac.put(
            f"/api/v1/shorts/{sid}",
            json={
                "caption": "Updated Reels Caption!",
                "hashtags": ["#blackhole", "#reels"],
                "approval_status": "approved",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["approval_status"] == "approved"
        assert upd.json()["caption"] == "Updated Reels Caption!"

        # Render vertical 9:16 short and verify MP4 + vertical ASS captions
        rendered = await ac.post(f"/api/v1/shorts/{sid}/render")
        assert rendered.status_code == 200
        rdata = rendered.json()
        assert rdata["render_status"] == "completed"
        assert rdata["qa_passed"] is True
        assert rdata["resolution"] == "1080x1920"
        assert rdata["aspect_ratio"] == "9:16"

        ass_dl = await ac.get(rdata["subtitle_ass_url"])
        assert ass_dl.status_code == 200
        assert "PlayResX: 1080" in ass_dl.text
        assert "PlayResY: 1920" in ass_dl.text
