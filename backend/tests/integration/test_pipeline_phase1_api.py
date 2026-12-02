"""Integration tests for Drishyya Phase 1 Pipeline Foundation & Filesystem Artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from tests.conftest import InMemoryMongoBackend


def _phase1_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        text_provider="mock",
        text_model="mock-model-v1",
    )


async def test_project_creates_drishyya_artifact_tree_and_atomic_files(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase1_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "CRISPR Gene Editing",
                "production_mode": "motion_graphics",
                "target_audience": "Indian engineering & science students",
                "tone": "Crisp & visual",
                "max_budget_usd": 12.5,
            },
        )
        assert res.status_code == 201
        pdata = res.json()
        pid = pdata["id"]
        assert pdata["production_mode"] == "motion_graphics"
        assert pdata["max_budget_usd"] == 12.5

        pdir = tmp_path / "storage" / "projects" / pid
        for subdir in (
            "audio",
            "scenes",
            "assets/images",
            "assets/video",
            "assets/characters",
            "assets/references",
            "assets/music",
            "assets/sfx",
            "renders/preview",
            "renders/final",
            "logs",
        ):
            assert (pdir / subdir).is_dir(), f"Missing directory: {subdir}"

        for art in ("job.json", "status.json", "cost.json", "feedback.jsonl", "run.log"):
            assert (pdir / art).is_file(), f"Missing artifact: {art}"

        job_json = json.loads((pdir / "job.json").read_text(encoding="utf-8"))
        assert job_json["production_mode"] == "motion_graphics"
        assert job_json["topic"] == "CRISPR Gene Editing"

        listed = await ac.get(f"/api/v1/projects/{pid}/artifacts")
        assert listed.status_code == 200
        names = {a["name"] for a in listed.json()["items"]}
        assert {"job.json", "status.json", "cost.json", "feedback.jsonl", "run.log"}.issubset(names)

        status_art = await ac.get(f"/api/v1/projects/{pid}/artifacts/status.json")
        assert status_art.status_code == 200
        assert "remotion_codegen" in status_art.json()["content"]


async def test_pipeline_stage_transitions_failure_resume_and_restart_persistence(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _phase1_settings(tmp_path)
    app1 = create_app(settings=settings, db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://test") as c1:
        proj = await c1.post(
            "/api/v1/projects",
            json={"topic": "Chandrayaan-3", "production_mode": "documentary"},
        )
        pid = proj.json()["id"]

        # Mode mismatch stage validation (remotion_codegen is not in documentary order)
        bad_stage = await c1.post(
            f"/api/v1/projects/{pid}/pipeline/transition",
            json={"stage": "remotion_codegen", "status": "running"},
        )
        assert bad_stage.status_code == 422
        assert bad_stage.json()["error"]["code"] == "INVALID_PIPELINE_STAGE"

        # Complete research stage
        r_run = await c1.post(
            f"/api/v1/projects/{pid}/pipeline/transition",
            json={"stage": "research", "status": "running"},
        )
        assert r_run.status_code == 200
        assert r_run.json()["overall_status"] == "research"

        r_done = await c1.post(
            f"/api/v1/projects/{pid}/pipeline/transition",
            json={"stage": "research", "status": "completed", "artifact_name": "research.json"},
        )
        assert r_done.status_code == 200
        assert r_done.json()["last_completed_stage"] == "research"
        assert r_done.json()["current_stage"] == "script"
        assert r_done.json()["stages"]["research"]["status"] == "completed"

        # Fail script stage
        s_fail = await c1.post(
            f"/api/v1/projects/{pid}/pipeline/transition",
            json={"stage": "script", "status": "failed", "error_message": "Simulated API timeout"},
        )
        assert s_fail.status_code == 200
        assert s_fail.json()["overall_status"] == "failed"
        assert s_fail.json()["failed_stage"] == "script"
        assert s_fail.json()["can_resume"] is True

        # Record feedback note -> appended to feedback.jsonl
        fb = await c1.post(
            f"/api/v1/projects/{pid}/feedback",
            json={"target_type": "stage", "target_id": "script", "comment": "Make hook sharper."},
        )
        assert fb.status_code == 200

    # Simulate backend restart: resume must preserve 'research' as completed & reset 'script'
    app2 = create_app(settings=settings, db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as c2:
        resumed = await c2.post(f"/api/v1/projects/{pid}/pipeline/resume", json={})
        assert resumed.status_code == 200
        data = resumed.json()
        assert data["current_stage"] == "script"
        assert data["failed_stage"] is None
        assert data["retry_count"] == 1
        assert data["stages"]["research"]["status"] == "completed"
        assert data["stages"]["script"]["status"] == "pending"
        assert data["stages"]["script"]["retry_count"] == 1

        # Verify path traversal is blocked on artifacts endpoint
        trav = await c2.get(f"/api/v1/projects/{pid}/artifacts/../../.env")
        assert trav.status_code in {400, 403, 404}

        fb_art = await c2.get(f"/api/v1/projects/{pid}/artifacts/feedback.jsonl")
        assert fb_art.status_code == 200
        assert "Make hook sharper." in fb_art.json()["content"]
