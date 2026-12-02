"""Integration tests for Phase 4 Storyboard and Scene Planning."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.base import ProviderCallResult
from app.providers.executor import ProviderExecutor
from app.providers.json_utils import parse_structured_response
from app.providers.registry import ProviderRegistry
from app.schemas.storyboard import AIStoryboardOutput
from tests.conftest import InMemoryMongoBackend


def _sb_settings(tmp_path: Path) -> Settings:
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


async def test_storyboard_generation_ordering_locking_and_warnings(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _sb_settings(tmp_path)
    app = create_app(settings=settings, db_backend=db)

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

        # Prerequisites: Research -> Approve -> Script -> Dialogues
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})

        # Generate storyboard
        sb_resp = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        assert sb_resp.status_code == 200
        sb = sb_resp.json()
        scenes = sb["scenes"]
        assert len(scenes) == 3
        assert [s["order_index"] for s in scenes] == [0, 1, 2]
        assert scenes[0]["visual_type"] == "blender_3d"
        assert scenes[0]["aspect_ratio"] == "16:9"
        assert len(scenes[0]["dialogue_ids"]) >= 1
        assert sb["validation_warnings"] == []

        # Lock scene 0 and verify it cannot be edited, regenerated, or deleted
        lock_res = await ac.put(f"/api/v1/scenes/{scenes[0]['id']}/lock", json={"locked": True})
        assert lock_res.status_code == 200
        assert lock_res.json()["is_locked"] is True

        blocked_edit = await ac.put(
            f"/api/v1/scenes/{scenes[0]['id']}", json={"title": "Overwrite Attempt"}
        )
        assert blocked_edit.status_code == 409
        assert blocked_edit.json()["error"]["code"] == "SCENE_LOCKED"

        blocked_regen = await ac.post(f"/api/v1/scenes/{scenes[0]['id']}/regenerate", json={})
        assert blocked_regen.status_code == 409

        blocked_del = await ac.delete(f"/api/v1/scenes/{scenes[0]['id']}")
        assert blocked_del.status_code == 409

        # Regenerating storyboard preserves locked scene 0 intact!
        regen_sb = await ac.post(
            f"/api/v1/projects/{pid}/storyboard",
            json={"preserve_locked_scenes": True},
        )
        assert regen_sb.status_code == 200
        assert regen_sb.json()["scenes"][0]["id"] == scenes[0]["id"]
        assert regen_sb.json()["scenes"][0]["is_locked"] is True

        # Single-scene regeneration on unlocked scene 1 does NOT alter scene 2
        unlocked_scenes = regen_sb.json()["scenes"]
        scene1_id = unlocked_scenes[1]["id"]
        scene2_title = unlocked_scenes[2]["title"]
        regen_one = await ac.post(f"/api/v1/scenes/{scene1_id}/regenerate", json={})
        assert regen_one.status_code == 200
        assert regen_one.json()["title"] == "Regenerated Space Scene"
        after_one = await ac.get(f"/api/v1/projects/{pid}/storyboard")
        assert after_one.json()["scenes"][2]["title"] == scene2_title

        # Invalid duration rejected (422)
        bad_dur = await ac.put(f"/api/v1/scenes/{scene1_id}", json={"duration_seconds": 0})
        assert bad_dur.status_code == 422

        # Missing visual prompt & missing dialogue ref detected as warnings
        await ac.put(
            f"/api/v1/scenes/{scene1_id}",
            json={
                "visual_type": "ai_image",
                "visual_prompt": "",
                "dialogue_ids": ["non-existent-dialogue-id"],
            },
        )
        warned = await ac.get(f"/api/v1/projects/{pid}/storyboard")
        codes = {w["code"] for w in warned.json()["validation_warnings"]}
        assert "MISSING_VISUAL_PROMPT" in codes
        assert "MISSING_DIALOGUE_REFERENCE" in codes

        # Reorder scenes and verify persistence across backend restart
        all_scenes = warned.json()["scenes"]
        new_order = [s["id"] for s in reversed(all_scenes)]
        last_title = all_scenes[-1]["title"]
        reordered = await ac.put(
            f"/api/v1/projects/{pid}/scenes/reorder",
            json={"scene_ids": new_order},
        )
        assert reordered.status_code == 200

    app2 = create_app(settings=settings, db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as ac2:
        persisted = await ac2.get(f"/api/v1/projects/{pid}/storyboard")
        assert persisted.status_code == 200
        assert [s["id"] for s in persisted.json()["scenes"]] == new_order
        assert persisted.json()["scenes"][0]["title"] == last_title


async def test_invalid_storyboard_json_is_rejected_safely(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _sb_settings(tmp_path)
    app = create_app(settings=settings, db_backend=db)

    class _BadStoryboardAdapter:
        provider_name = "mock"

        async def generate_structured(self, **kwargs) -> ProviderCallResult:
            schema = kwargs["response_schema"]
            if schema is AIStoryboardOutput:
                # Invalid JSON / schema failure goes through parse_structured_response
                parse_structured_response(
                    '{"scenes": [{"title": "X", "duration_seconds": -5, "visual_type": "invalid_type"}]}',
                    schema,
                    provider="mock",
                    model="mock-model-v1",
                )
            from app.providers.mock_adapter import MockTextAdapter

            return await MockTextAdapter().generate_structured(**kwargs)

    app.state.provider_executor = ProviderExecutor(
        settings,
        ProviderRegistry(settings),
        adapter_factory=lambda _p: _BadStoryboardAdapter(),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Mars"})
        pid = proj.json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})

        bad_sb = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        assert bad_sb.status_code == 502
        assert bad_sb.json()["error"]["code"] == "INVALID_PROVIDER_SCHEMA"


async def test_storyboard_approval_enforced_in_backend_and_artifacts_saved(
    tmp_path: Path,
) -> None:
    from tests.integration.test_render_api import _FakeFFmpegEngine

    db = InMemoryMongoBackend(available=True)
    settings = _sb_settings(tmp_path)
    app = create_app(settings=settings, db_backend=db)
    app.state.ffmpeg_engine = _FakeFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Tectonic Plates"})
        pid = proj.json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        sb = (await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})).json()
        scenes = sb["scenes"]
        assert len(scenes) == 3

        # Verify storyboard.json & individual scene-XXX.json files on disk
        pdir = tmp_path / "storage" / "projects" / pid
        assert (pdir / "storyboard.json").is_file()
        assert (pdir / "scenes" / "scene-001.json").is_file()

        # Backend MUST reject rendering when any scene is pending approval
        blocked_render = await ac.post(
            f"/api/v1/projects/{pid}/render", json={"run_synchronously": True}
        )
        assert blocked_render.status_code == 409
        assert blocked_render.json()["error"]["code"] == "STORYBOARD_NOT_APPROVED"

        # Approve Scene 1 with feedback -> feedback.jsonl updated, render STILL blocked
        ap1 = await ac.put(
            f"/api/v1/scenes/{scenes[0]['id']}/approve",
            json={"approval_status": "approved", "feedback": "Tight camera framing looks great"},
        )
        assert ap1.status_code == 200
        assert ap1.json()["approval_status"] == "approved"
        assert "Tight camera framing looks great" in ap1.json()["feedback_notes"]
        assert "Tight camera framing looks great" in (pdir / "feedback.jsonl").read_text(
            encoding="utf-8"
        )

        still_blocked = await ac.post(
            f"/api/v1/projects/{pid}/render", json={"run_synchronously": True}
        )
        assert still_blocked.status_code == 409

        # Approve all remaining scenes -> unlocks backend render cleanly
        all_ap = await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")
        assert all_ap.status_code == 200
        assert all_ap.json()["status"] == "approved"
        assert all(s["approval_status"] == "approved" for s in all_ap.json()["scenes"])

        ok_render = await ac.post(
            f"/api/v1/projects/{pid}/render", json={"run_synchronously": True}
        )
        assert ok_render.status_code == 200
        assert ok_render.json()["status"] == "completed"
