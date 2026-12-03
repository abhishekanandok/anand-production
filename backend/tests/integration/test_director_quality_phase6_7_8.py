"""Integration tests for Phase 6 (AI Director), Phase 7 (Autopilot execution), and Phase 8 (Quality Evaluation & Feedback)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import _FakeAutopilotFFmpeg
from tests.integration.test_reference_ingestion_phase1_2 import _make_multicut_mp4


def _director_settings(tmp_path: Path) -> Settings:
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
        max_retries=1,
        require_approval_before_expensive_generation=True,
    )


async def test_ai_director_multi_skill_autopilot_quality_eval_and_bounded_feedback(
    tmp_path: Path,
) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")

    sample_mp4 = tmp_path / "ref.mp4"
    _make_multicut_mp4(sample_mp4)

    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_director_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _FakeAutopilotFFmpeg()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Ingest -> Analyze -> Extract -> Approve skill
        up = await ac.post(
            "/api/v1/references/upload",
            files={"file": ("ref.mp4", sample_mp4.read_bytes(), "video/mp4")},
            data={
                "name": "Reference Film",
                "auto_process": "true",
                "run_synchronously": "true",
            },
        )
        assert up.status_code == 201
        ref_id = up.json()["id"]
        assert (await ac.post(f"/api/v1/references/{ref_id}/analyze", json={})).status_code == 200
        ex = await ac.post(f"/api/v1/references/{ref_id}/extract-skills", json={})
        assert ex.status_code == 200
        skill_id = ex.json()[0]["id"]
        assert (
            await ac.post(f"/api/v1/skills/{skill_id}/approve", json={"status": "approved"})
        ).status_code == 200

        # 2. Generate AI Director Plan (awaiting creator approval)
        dp_res = await ac.post(
            "/api/v1/director/plan",
            json={
                "topic": "How Autonomous Medical AI Transforms Clinics",
                "target_audience": "Founders & Technologists",
                "language": "English",
                "output_format": "YouTube 16:9",
                "selected_skill_ids": [skill_id],
            },
        )
        assert dp_res.status_code == 201
        plan = dp_res.json()
        plan_id = plan["id"]
        pid = plan["project_id"]
        assert plan["status"] == "awaiting_approval"
        assert len(plan["selected_skills"]) == 1
        assert len(plan["scenes"]) >= 2

        # 3. Approve plan -> locks script & storyboard
        ap_plan = await ac.post(
            f"/api/v1/director/plans/{plan_id}/approve",
            json={"approve": True, "start_autopilot": False},
        )
        assert ap_plan.status_code == 200
        assert ap_plan.json()["status"] == "approved"

        # 4. Run Autopilot with Director Plan & automatic Quality Evaluation
        auto_res = await ac.post(
            f"/api/v1/projects/{pid}/autopilot",
            json={
                "youtube_trend_strategy": False,
                "director_plan_id": plan_id,
                "run_quality_evaluation": True,
                "run_synchronously": True,
            },
        )
        assert auto_res.status_code == 200
        ap = auto_res.json()
        assert ap["status"] == "completed"
        assert ap["director_plan_id"] == plan_id
        assert ap["quality_evaluation_id"] is not None
        assert ap["quality_score"] >= 0.7

        eval_id = ap["quality_evaluation_id"]

        # 5. Enforce approval requirement before regenerating flagged scenes
        blocked = await ac.post(
            f"/api/v1/quality-evaluations/{eval_id}/regenerate-scenes",
            json={"scene_indices": [1], "approve_expensive_regeneration": False},
        )
        assert blocked.status_code == 409

        # First bounded regeneration succeeds cleanly
        regen_ok = await ac.post(
            f"/api/v1/quality-evaluations/{eval_id}/regenerate-scenes",
            json={"scene_indices": [1], "approve_expensive_regeneration": True},
        )
        assert regen_ok.status_code == 200
        assert regen_ok.json()["regeneration_attempts"] == 1

        # Second attempt hits MAX_RETRIES=1 bound -> must reject cleanly (429)
        regen_cap = await ac.post(
            f"/api/v1/quality-evaluations/{eval_id}/regenerate-scenes",
            json={"scene_indices": [1], "approve_expensive_regeneration": True},
        )
        assert regen_cap.status_code == 429

        # 6. Apply evaluation learnings to create NEW version v2 without overwriting v1
        fb_res = await ac.post(f"/api/v1/quality-evaluations/{eval_id}/apply-feedback")
        assert fb_res.status_code == 200
        applied = fb_res.json()["feedback_applied_skill_versions"]
        assert len(applied) == 1
        assert applied[0]["new_version"] == 2

        versions = (await ac.get(f"/api/v1/skills/{skill_id}/versions")).json()
        assert [v["version_number"] for v in versions] == [2, 1]
