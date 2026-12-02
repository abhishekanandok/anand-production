"""Integration tests for Phase 7 Meme and Reaction Scene Engine."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.image.adapters import make_deterministic_png
from tests.conftest import InMemoryMongoBackend


def _phase7_settings(tmp_path: Path) -> Settings:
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
    )


async def test_meme_library_validation_reusability_and_scene_suggestions(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase7_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Create an original reaction asset
        orig = await ac.post(
            "/api/v1/memes/original",
            json={
                "name": "Dramatic Zoom Shock",
                "category": "Shock",
                "reaction_preset": "dramatic_zoom",
                "duration_seconds": 2.5,
                "aspect_ratio": "16:9",
            },
        )
        assert orig.status_code == 201
        meme_id = orig.json()["id"]
        assert orig.json()["is_original_animation"] is True

        served = await ac.get(orig.json()["file_url"])
        assert served.status_code == 200
        assert served.content.startswith(b"\x89PNG\r\n\x1a\n")

        # 2. Missing source metadata rejected (422)
        png = make_deterministic_png(120, 90, "meme")
        missing_src = await ac.post(
            "/api/v1/memes/upload",
            data={
                "name": "My Reaction",
                "category": "Comedy",
                "duration_seconds": "2.0",
                "source_info": "",
            },
            files={"file": ("react.png", png, "image/png")},
        )
        assert missing_src.status_code == 422
        assert missing_src.json()["error"]["code"] == "MISSING_SOURCE_METADATA"

        # 3. Unsupported file format rejected (422)
        bad_fmt = await ac.post(
            "/api/v1/memes/upload",
            data={
                "name": "Bad File",
                "category": "Comedy",
                "duration_seconds": "2.0",
                "source_info": "Self-recorded",
            },
            files={"file": ("malware.exe", b"MZ1234", "application/octet-stream")},
        )
        assert bad_fmt.status_code == 422
        assert bad_fmt.json()["error"]["code"] == "UNSUPPORTED_FILE_FORMAT"

        # 4. Invalid duration rejected (422)
        bad_dur = await ac.post(
            "/api/v1/memes/upload",
            data={
                "name": "Too Long Meme",
                "category": "Comedy",
                "duration_seconds": "90.0",
                "source_info": "Self-recorded",
            },
            files={"file": ("react.png", png, "image/png")},
        )
        assert bad_dur.status_code == 422
        assert bad_dur.json()["error"]["code"] == "INVALID_MEME_DURATION"

        # 5. Valid upload with full license metadata succeeds and is reusable
        good_up = await ac.post(
            "/api/v1/memes/upload",
            data={
                "name": "Confused Math Reaction",
                "category": "Confusion",
                "duration_seconds": "3.0",
                "tags": "math,hinglish",
                "license_type": "user_owned",
                "source_info": "Original creator footage",
            },
            files={"file": ("confused.png", png, "image/png")},
        )
        assert good_up.status_code == 201
        listed = await ac.get("/api/v1/memes?tag=hinglish")
        assert listed.json()["total"] == 1

        # 6. Scene-aware meme suggestions & audio sync settings
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "Black Holes",
                "humor_level": "Moderate",
                "meme_usage_enabled": True,
            },
        )
        pid = proj.json()["id"]
        scene = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Light Escape Hook",
                "duration_seconds": 10,
                "visual_type": "ai_image",
                "visual_prompt": "Black hole horizon",
            },
        )
        sid = scene.json()["id"]

        sug = await ac.post(f"/api/v1/projects/{pid}/memes/suggest", json={})
        assert sug.status_code == 200
        placements = sug.json()["items"]
        assert len(placements) == 1
        assert placements[0]["scene_id"] == sid
        assert placements[0]["audio_sync_mode"] == "sfx_overlay"

        # Approve & adjust audio synchronization
        appr = await ac.put(
            f"/api/v1/meme-placements/{placements[0]['id']}/approve",
            json={
                "approval_status": "approved",
                "audio_sync_mode": "duck_narration",
                "meme_asset_id": meme_id,
            },
        )
        assert appr.status_code == 200
        assert appr.json()["approval_status"] == "approved"
        assert appr.json()["audio_sync_mode"] == "duck_narration"

        # 7. User can disable memes per project
        await ac.put(f"/api/v1/projects/{pid}", json={"meme_usage_enabled": False})
        disabled = await ac.post(f"/api/v1/projects/{pid}/memes/suggest", json={})
        assert disabled.status_code == 409
        assert disabled.json()["error"]["code"] == "MEMES_DISABLED"

        # 8. Sensitive topic guardrail blocks comedic memes
        sens_proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "History of a tragic genocide memorial",
                "humor_level": "Moderate",
                "meme_usage_enabled": True,
            },
        )
        blocked_sens = await ac.post(
            f"/api/v1/projects/{sens_proj.json()['id']}/memes/suggest", json={}
        )
        assert blocked_sens.status_code == 409
        assert blocked_sens.json()["error"]["code"] == "SENSITIVE_CONTENT_GUARDRAIL"
