"""Integration tests for Phase 5 Visual Asset Generation, Caching, and Management."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.main import create_app
from app.providers.image.adapters import MockImageAdapter
from app.providers.video.adapters import MockVideoAdapter
from tests.conftest import InMemoryMongoBackend


def _phase5_settings(tmp_path: Path, **overrides) -> Settings:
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
        image_provider="mock",
        image_model="mock-image-v1",
        video_provider="mock",
        video_model="mock-video-v1",
        require_approval_before_expensive_generation=True,
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_image_generation_caching_approve_reuse_upload_and_delete(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase5_settings(tmp_path), db_backend=db)

    call_count = 0

    class _CountingImageAdapter(MockImageAdapter):
        async def generate_image(self, **kwargs):
            nonlocal call_count
            call_count += 1
            return await super().generate_image(**kwargs)

    app.state.image_adapter_factory = lambda _p: _CountingImageAdapter()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Black Holes", "output_format": "YouTube 16:9"},
        )
        pid = proj.json()["id"]
        scene = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Accretion Disk",
                "duration_seconds": 10,
                "visual_type": "ai_image",
                "visual_prompt": "Glowing accretion disk around black hole",
            },
        )
        sid = scene.json()["id"]

        # First generation calls provider once and saves valid PNG
        first = await ac.post(f"/api/v1/scenes/{sid}/generate-visual", json={})
        assert first.status_code == 200
        a1 = first.json()
        assert a1["cache_hit"] is False
        assert call_count == 1

        served = await ac.get(a1["file_url"])
        assert served.status_code == 200
        assert served.content.startswith(b"\x89PNG\r\n\x1a\n")

        # Second identical call hits cache without calling provider!
        second = await ac.post(f"/api/v1/scenes/{sid}/generate-visual", json={})
        assert second.status_code == 200
        assert second.json()["cache_hit"] is True
        assert second.json()["id"] == a1["id"]
        assert call_count == 1

        # force_regenerate=True calls provider again
        third = await ac.post(
            f"/api/v1/scenes/{sid}/generate-visual", json={"force_regenerate": True}
        )
        assert third.status_code == 200
        assert third.json()["cache_hit"] is False
        assert call_count == 2

        # Approve and download asset
        appr = await ac.put(
            f"/api/v1/assets/{a1['id']}/approve",
            json={"approval_status": "approved"},
        )
        assert appr.status_code == 200
        assert appr.json()["approval_status"] == "approved"

        dl = await ac.get(f"/api/v1/assets/{a1['id']}/download")
        assert dl.status_code == 200

        # Reuse asset in a second project
        proj2 = await ac.post("/api/v1/projects", json={"topic": "Space Part 2"})
        pid2 = proj2.json()["id"]
        reusable_list = await ac.get("/api/v1/assets")
        assert reusable_list.json()["total"] >= 1
        imported = await ac.post(f"/api/v1/projects/{pid2}/assets/import/{a1['id']}")
        assert imported.status_code == 201

        # Corrupt / unsupported upload rejected cleanly (422)
        corrupt = await ac.post(
            f"/api/v1/projects/{pid}/assets/upload",
            files={"file": ("broken.png", b"NOT_A_PNG_FILE", "image/png")},
        )
        assert corrupt.status_code == 422
        assert corrupt.json()["error"]["code"] == "CORRUPT_IMAGE"

        bad_ext = await ac.post(
            f"/api/v1/projects/{pid}/assets/upload",
            files={"file": ("script.exe", b"MZ1234", "application/octet-stream")},
        )
        assert bad_ext.status_code == 422
        assert bad_ext.json()["error"]["code"] == "UNSUPPORTED_FILE_FORMAT"

        # Valid PNG upload + replace + delete
        valid_up = await ac.post(
            f"/api/v1/projects/{pid}/assets/upload",
            files={"file": ("custom_bg.png", served.content, "image/png")},
        )
        assert valid_up.status_code == 201
        up_id = valid_up.json()["id"]

        rep = await ac.post(
            f"/api/v1/assets/{up_id}/replace",
            files={"file": ("new_bg.png", served.content, "image/png")},
        )
        assert rep.status_code == 200

        d_res = await ac.delete(f"/api/v1/assets/{up_id}")
        assert d_res.status_code == 204


async def test_video_generation_approval_gate_reference_aspect_timeout_and_quota(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase5_settings(tmp_path), db_backend=db)

    class _EdgeCaseVideoAdapter(MockVideoAdapter):
        async def generate_video(self, **kwargs):
            prompt = kwargs["prompt"]
            if "TIMEOUT_VIDEO" in prompt:
                raise ProviderExecutionError(
                    "Video timed out",
                    code="PROVIDER_TIMEOUT",
                    status_code=504,
                    retryable=True,
                )
            if "QUOTA_VIDEO" in prompt:
                raise ProviderExecutionError(
                    "Video quota exceeded",
                    code="QUOTA_EXCEEDED",
                    status_code=429,
                    recovery_hint="Use Blender 3D or AI image with motion.",
                )
            return await super().generate_video(**kwargs)

    app.state.video_adapter_factory = lambda _p: _EdgeCaseVideoAdapter()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1:1 Square project -> unsupported by video provider (only 16:9 and 9:16)
        sq_proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Square Test", "output_format": "Square 1:1"},
        )
        sq_scene = await ac.post(
            f"/api/v1/projects/{sq_proj.json()['id']}/scenes",
            json={
                "title": "Square Scene",
                "visual_type": "ai_video",
                "visual_prompt": "Spinning galaxy",
            },
        )
        sq_id = sq_scene.json()["id"]

        # Blocked before approval/confirm_expensive
        gate = await ac.post(f"/api/v1/scenes/{sq_id}/generate-video", json={})
        assert gate.status_code == 409
        assert gate.json()["error"]["code"] == "APPROVAL_REQUIRED"

        # Wrong aspect ratio fails clearly with Blender alternative hint
        bad_ar = await ac.post(
            f"/api/v1/scenes/{sq_id}/generate-video",
            json={"confirm_expensive": True},
        )
        assert bad_ar.status_code == 422
        assert bad_ar.json()["error"]["code"] == "UNSUPPORTED_ASPECT_RATIO"

        # 16:9 project succeeds, handles missing ref, timeout, and quota
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Black Holes", "output_format": "YouTube 16:9"},
        )
        pid = proj.json()["id"]
        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Cosmic Flight",
                "duration_seconds": 6,
                "visual_type": "ai_video",
                "visual_prompt": "Flying into cosmic nebula",
            },
        )
        sid = sc.json()["id"]

        # Missing reference image returns 404/422 cleanly
        missing_ref = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True, "reference_asset_id": "missing-id"},
        )
        assert missing_ref.status_code == 404

        # Valid video generation returns MP4
        ok_vid = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True},
        )
        assert ok_vid.status_code == 200
        assert ok_vid.json()["asset_type"] == "video_clip"
        assert ok_vid.json()["duration_seconds"] == 6.0

        # Timeout & quota handled cleanly without breaking project
        to_vid = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True, "prompt_override": "TIMEOUT_VIDEO"},
        )
        assert to_vid.status_code == 504

        q_vid = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True, "prompt_override": "QUOTA_VIDEO"},
        )
        assert q_vid.status_code == 429
        assert "Blender" in (q_vid.json()["error"]["recovery_hint"] or "")
