"""Integration tests for long creative briefs (no 422) and YouTube-Trending Autopilot pipeline."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.ffmpeg.renderer import RenderSceneInput
from app.providers.video.adapters import make_minimal_mp4_bytes
from app.schemas.render import QACheckResult
from tests.conftest import InMemoryMongoBackend


class _FakeAutopilotFFmpeg:
    def check_installed(self) -> tuple[str, str]:
        return ("ffmpeg", "ffprobe")

    async def render_scene_segment(
        self,
        *,
        scene: RenderSceneInput,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        cancel_check: Any = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path

    async def compose_final_video(
        self,
        *,
        scene_segments: list[Path],
        dialogue_audio_paths: list[tuple[Path, float]],
        subtitle_path: Path | None,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        normalize_audio: bool,
        fade_audio_seconds: float,
        cancel_check: Any = None,
        **kwargs: Any,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path

    async def run_qa_checks(
        self,
        *,
        output_path: Path,
        expected_width: int,
        expected_height: int,
        expected_aspect_ratio: str,
        min_duration_seconds: float,
        scene_segments: list[Path],
        subtitle_path: Path | None,
    ) -> tuple[bool, float, list[QACheckResult]]:
        return (
            True,
            max(2.0, min_duration_seconds),
            [QACheckResult(name="output_file_exists", passed=True, detail="OK")],
        )


def _autopilot_settings(tmp_path: Path) -> Settings:
    missing_rem = tmp_path / "no_remotion"
    missing_rem.mkdir(parents=True, exist_ok=True)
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
        image_provider="mock",
        image_model="mock-image-v1",
        video_provider="mock",
        video_model="mock-video-v1",
        voice_provider="mock",
        voice_model="mock-voice-v1",
        transcription_provider="mock",
        transcription_model="mock-whisper-v1",
        remotion_dir=str(missing_rem),
        blender_executable="nonexistent-blender-xyz",
        require_approval_before_expensive_generation=True,
    )


async def test_long_creative_prompt_auto_extracted_and_autopilot_runs_without_prompts(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _FakeAutopilotFFmpeg()

    long_swaasta_prompt = (
        "# SWAASTA — CINEMATIC STARTUP LAUNCH FILM\n\n"
        "**Project:** Swaasta — AI-Powered Healthcare Marketplace\n"
        "**Duration:** 60-75 seconds\n"
        "**Brand palette:** Teal #087F7F, Yellow #FFD21F, Red #EC2027, White #FFFFFF\n\n"
        + ("Scene-by-scene cinematic direction and two-voice conversational dialogue. " * 90)
    )
    assert len(long_swaasta_prompt) > 5000

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Must NOT fail with 422 even when pasting >5,000 char creative brief into topic!
        proj_res = await ac.post(
            "/api/v1/projects",
            json={
                "topic": long_swaasta_prompt,
                "language": "English",
                "target_duration_seconds": 75,
                "autonomous_mode": True,
            },
        )
        assert proj_res.status_code == 201
        proj = proj_res.json()
        pid = proj["id"]
        assert proj["topic"] == "SWAASTA — CINEMATIC STARTUP LAUNCH FILM"
        assert "Swaasta — AI-Powered Healthcare Marketplace" in proj["additional_instructions"]
        assert proj["autonomous_mode"] is True

        # Single autonomous call executes ALL stages without stopping for approvals
        ap_res = await ac.post(
            f"/api/v1/projects/{pid}/autopilot",
            json={"youtube_trend_strategy": True, "run_synchronously": True},
        )
        assert ap_res.status_code == 200
        ap = ap_res.json()
        assert ap["status"] == "completed"
        assert ap["current_step"] == "completed"
        assert ap["progress_pct"] == 100
        assert ap["stage_label"] == "Completed"
        assert ap["trend_plan"] is not None
        assert ap["export_id"] is not None
        assert ap["completed_steps"] == [
            "youtube_trend_strategy",
            "research",
            "script",
            "voice_and_alignment",
            "storyboard",
            "visual_assets",
            "rendering",
            "metadata",
        ]

        # Generated assets include both images & Ken Burns MP4 motion clips
        assets = (await ac.get(f"/api/v1/projects/{pid}/assets")).json()["items"]
        assert any(a["mime_type"] == "video/mp4" for a in assets)

        active = await ac.get("/api/v1/autopilot/active")
        assert active.status_code == 200
        assert any(item["project_id"] == pid for item in active.json())

        stream_res = await ac.get(f"/api/v1/projects/{pid}/autopilot/stream")
        assert stream_res.status_code == 200
        assert "data:" in stream_res.text
        assert '"status": "completed"' in stream_res.text

        # Pipeline status bar and project top-level stage stay synced with Auto Mode
        pipe_res = await ac.get(f"/api/v1/projects/{pid}/pipeline")
        assert pipe_res.status_code == 200
        pipe = pipe_res.json()
        assert pipe["overall_status"] == "completed"
        for st_name in pipe["stages_order"]:
            assert pipe["stages"][st_name]["status"] == "completed"

        proj_done = (await ac.get(f"/api/v1/projects/{pid}")).json()
        assert proj_done["current_stage"] == "completed"
        assert proj_done["status"] == "completed"
