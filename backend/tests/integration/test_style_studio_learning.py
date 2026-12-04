"""Style Studio end to end: background analysis, style DNA, master skill, applying a style to a
project, and Studio Memory (agents learning from quality reviews and creator feedback)."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.builtin_skills import BUILTIN_CREATIVE_SKILLS, seed_builtin_skills
from app.services.style_context import (
    ProjectStyle,
    ensure_visual_prompt,
    load_project_style,
    pick_scene_transition,
)
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_reference_ingestion_phase1_2 import _make_multicut_mp4
from tests.integration.test_skills_analysis_phase3_4 import _skills_settings


async def _wait_for_status(ac: AsyncClient, ref_id: str, wanted: set[str]) -> dict:
    for _ in range(200):
        ref = (await ac.get(f"/api/v1/references/{ref_id}")).json()
        if ref["status"] in wanted:
            return ref
        await asyncio.sleep(0.05)
    raise AssertionError(f"reference never reached {wanted}")


async def test_background_analysis_master_skill_apply_and_learn(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")

    sample_mp4 = tmp_path / "ref.mp4"
    _make_multicut_mp4(sample_mp4)
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_skills_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        up = await ac.post(
            "/api/v1/references/upload",
            files={"file": ("ref.mp4", sample_mp4.read_bytes(), "video/mp4")},
            data={"name": "Object Doc", "run_synchronously": "true"},
        )
        ref_id = up.json()["id"]

        # Background analysis returns immediately with status=analyzing, then completes.
        started = await ac.post(f"/api/v1/references/{ref_id}/analyze/start", json={})
        assert started.status_code == 202
        assert started.json()["status"] == "analyzing"
        ref = await _wait_for_status(ac, ref_id, {"analyzed", "failed"})
        assert ref["status"] == "analyzed", ref["detail"]
        assert ref["analyzed_scene_count"] == ref["scene_count"] >= 2
        assert ref["style_profile"]["grade_preset"] == "warm_documentary"
        assert "dissolve" in ref["style_profile"]["normalized_transitions"]
        assert ref["pacing"]["avg_shot_seconds"] > 0
        assert ref["pacing"]["cuts_per_minute"] > 0

        # Re-running only touches scenes without analysis (resumable), still succeeds.
        again = await ac.post(f"/api/v1/references/{ref_id}/analyze", json={})
        assert again.status_code == 200
        assert again.json()["failed_scene_count"] == 0

        # Extraction produces a master style skill with engine-safe values.
        ex = await ac.post(f"/api/v1/references/{ref_id}/extract-skills", json={})
        assert ex.status_code == 200
        master = ex.json()[0]
        assert master["skill_kind"] == "master_style"
        assert master["grade_preset"] == "teal_orange"
        assert master["preferred_transitions"] == ["crossfade", "dip_to_black"]
        assert "bogus" not in master["preferred_visual_types"]
        assert master["image_prompt_style"]  # filled from the whole-video style profile
        assert master["target_shot_seconds"] == pytest.approx(
            ref["pacing"]["avg_shot_seconds"], abs=0.01
        )
        assert master["style_profile"]["style_name"]

        # Applying a style: unknown skill -> 404, rejected skill -> 422, valid -> stored.
        bad = await ac.post(
            "/api/v1/projects", json={"topic": "Grace Hopper", "style_skill_ids": ["nope"]}
        )
        assert bad.status_code == 404
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "The woman who invented the compiler",
                "style_skill_ids": [master["id"]],
            },
        )
        assert proj.status_code == 201
        project = proj.json()
        assert project["style_skill_ids"] == [master["id"]]

        rejected = (await ac.post(f"/api/v1/references/{ref_id}/extract-skills", json={})).json()[0]
        assert rejected["id"] != master["id"]
        await ac.post(f"/api/v1/skills/{rejected['id']}/approve", json={"status": "rejected"})
        upd = await ac.put(
            f"/api/v1/projects/{project['id']}", json={"style_skill_ids": [rejected["id"]]}
        )
        assert upd.status_code == 422

        # Creator feedback becomes Studio Memory and a new skill version with the lesson.
        fb = await ac.post(
            f"/api/v1/projects/{project['id']}/creative-feedback",
            json={
                "rating": 4,
                "what_worked": "The stamp reveal on the key word felt great.",
                "what_to_improve": "Hook was too slow; show the object in the first second.",
            },
        )
        assert fb.status_code == 200
        body = fb.json()
        assert body["updated_skill_ids"] == [master["id"]]
        texts = [x["text"] for x in body["stored_lessons"]]
        assert any(t.startswith("Creator asked:") for t in texts)
        assert any(t.startswith("Keep doing:") for t in texts)

        sk = (await ac.get(f"/api/v1/skills/{master['id']}")).json()
        assert sk["version"] == 2
        assert any("first second" in lesson for lesson in sk["learned_lessons"])

        # Same feedback twice is deduplicated.
        await ac.post(
            f"/api/v1/projects/{project['id']}/creative-feedback",
            json={
                "rating": 2,
                "what_to_improve": "Hook was too slow; show the object in the first second.",
            },
        )
        learnings = (await ac.get("/api/v1/learnings")).json()
        assert len([x for x in learnings if "first second" in x["text"]]) == 1

        pinned = await ac.patch(f"/api/v1/learnings/{learnings[-1]['id']}", json={"pinned": True})
        assert pinned.json()["pinned"] is True
        assert (await ac.get("/api/v1/learnings")).json()[0]["pinned"] is True
        assert (await ac.delete(f"/api/v1/learnings/{learnings[0]['id']}")).status_code == 204

        # Every stage reads the same resolved style: briefs carry the style and the lessons.
        project_doc = await app.state.db.collection("projects").find_one({"id": project["id"]})
        style = await load_project_style(app.state.db, project_doc)
        assert style.has_style and style.grade_preset == "teal_orange"
        assert "LESSONS LEARNED" in style.storyboard_brief()
        assert "Hook formula" in style.script_brief()
        assert style.image_style_suffix().startswith(" Style:")


def test_scene_prompt_and_transition_safety_nets() -> None:
    assert ensure_visual_prompt({"visual_prompt": "", "visual_description": "A lab at night"})
    assert "lighting: neon" in ensure_visual_prompt(
        {"visual_description": "Street", "lighting": "neon"}
    )
    assert ensure_visual_prompt({}) != ""
    assert pick_scene_transition("Whip Pan", [], 0) == "whip_pan"
    assert pick_scene_transition("star wipe", ["dissolve", "cut"], 1) == "cut"
    assert pick_scene_transition("unknown", [], 0) == "crossfade"
    assert ProjectStyle().image_style_suffix() == ""


async def test_builtin_style_skills_seed_and_refresh_preserve_learning() -> None:
    db = InMemoryMongoBackend(available=True)
    assert await seed_builtin_skills(db) == len(BUILTIN_CREATIVE_SKILLS)
    col = db.collection("creative_skills")
    master = await col.find_one({"id": "builtin-style-object-documentary"})
    assert master["skill_kind"] == "master_style"
    assert master["grade_preset"] == "warm_documentary"

    # Simulate learned state + an older revision, then re-seed: content refreshes, memory stays.
    await col.update_one(
        {"id": master["id"]},
        {
            "$set": {
                "builtin_revision": 0,
                "learned_lessons": ["Keep hooks under 2s"],
                "usage_count": 3,
            }
        },
    )
    assert await seed_builtin_skills(db) == 0
    refreshed = await col.find_one({"id": master["id"]})
    assert refreshed["builtin_revision"] == 1
    assert refreshed["learned_lessons"] == ["Keep hooks under 2s"]
    assert refreshed["usage_count"] == 3
    assert refreshed["version"] == 2


def test_ai_video_scene_selection_modes() -> None:
    from app.services.autopilot_service import _wants_ai_video

    assert _wants_ai_video("off", "ai_video", 1) is False
    assert _wants_ai_video("ai_video_scenes", "ai_video", 4) is True
    assert _wants_ai_video("ai_video_scenes", "ai_image", 1) is False
    assert _wants_ai_video("hero_scenes", "ai_image", 1) is True
    assert _wants_ai_video("hero_scenes", "ai_image", 2) is False
    assert _wants_ai_video("all_image_scenes", "ai_image", 7) is True
    assert _wants_ai_video("all_image_scenes", "meme_reaction", 2) is False
