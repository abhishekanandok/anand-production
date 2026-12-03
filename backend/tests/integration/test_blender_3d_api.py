"""Integration tests for Phase 6 Blender 3D animation and character references."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.main import create_app
from app.providers.blender.runner import BlenderTemplateSpec
from app.providers.video.adapters import make_minimal_mp4_bytes
from tests.conftest import InMemoryMongoBackend


def _phase6_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        image_provider="mock",
        image_model="mock-image-v1",
        blender_executable="nonexistent-blender-binary-xyz",
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_blender_missing_executable_and_catalog(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase6_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        catalog = await ac.get("/api/v1/templates")
        assert catalog.status_code == 200
        cdata = catalog.json()
        assert cdata["blender_installed"] is False
        assert len(cdata["templates"]) == 6

        proj = await ac.post("/api/v1/projects", json={"topic": "Black Holes"})
        pid = proj.json()["id"]
        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Black Hole Orbit",
                "visual_type": "blender_3d",
                "blender_template": "black_hole",
            },
        )
        sid = sc.json()["id"]

        # Blender missing returns clean 503 BLENDER_NOT_INSTALLED with hint
        res = await ac.post(f"/api/v1/scenes/{sid}/generate-3d", json={})
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "BLENDER_NOT_INSTALLED"


async def test_blender_render_caching_failure_and_character_reference(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase6_settings(tmp_path), db_backend=db)

    render_calls = 0

    class _FakeBlenderRunner:
        async def render_template(
            self,
            *,
            template: BlenderTemplateSpec,
            params: dict,
            output_path: Path,
            timeout_seconds: int = 300,
        ) -> Path:
            nonlocal render_calls
            if template.template_id == "science_lab" and params.get("lighting_intensity") == 999:
                raise ProviderExecutionError(
                    "Simulated Blender render error",
                    code="BLENDER_RENDER_FAILED",
                    status_code=502,
                )
            render_calls += 1
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(make_minimal_mp4_bytes())
            return output_path

    app.state.blender_runner = _FakeBlenderRunner()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Black Holes", "output_format": "YouTube 16:9"},
        )
        pid = proj.json()["id"]

        sc1 = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Black Hole Intro",
                "duration_seconds": 6,
                "visual_type": "blender_3d",
                "blender_template": "black_hole",
            },
        )
        sid1 = sc1.json()["id"]

        # Invalid template rejected (422)
        bad_tpl = await ac.post(
            f"/api/v1/scenes/{sid1}/generate-3d",
            json={"template_id": "nonexistent_template"},
        )
        assert bad_tpl.status_code == 422
        assert bad_tpl.json()["error"]["code"] == "INVALID_3D_TEMPLATE"

        # Unsupported scene parameters rejected (422)
        bad_param = await ac.post(
            f"/api/v1/scenes/{sid1}/generate-3d",
            json={"camera_distance": -5.0},
        )
        assert bad_param.status_code == 422

        # Valid 3D render succeeds and is cached on repeat
        ok = await ac.post(f"/api/v1/scenes/{sid1}/generate-3d", json={})
        assert ok.status_code == 200
        assert ok.json()["asset_type"] == "blender_render"
        assert ok.json()["cache_hit"] is False
        assert render_calls == 1

        cached = await ac.post(f"/api/v1/scenes/{sid1}/generate-3d", json={})
        assert cached.status_code == 200
        assert cached.json()["cache_hit"] is True
        assert render_calls == 1

        # Render failure on another scene fails cleanly without breaking project
        sc2 = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Lab Scene",
                "visual_type": "blender_3d",
                "blender_template": "science_lab",
            },
        )
        fail = await ac.post(
            f"/api/v1/scenes/{sc2.json()['id']}/generate-3d",
            json={"lighting_intensity": 999},
        )
        assert fail.status_code == 502
        assert fail.json()["error"]["code"] == "BLENDER_RENDER_FAILED"

        # Character reference generation & 3D model upload
        char = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={
                "speaker_key": "scientist_female",
                "name": "Dr. Meera",
                "role": "Astrophysicist",
                "gender_presentation": "female",
                "consistency_instructions": "Navy blazer, round glasses, silver watch",
            },
        )
        cid = char.json()["id"]

        ref = await ac.post(f"/api/v1/characters/{cid}/generate-reference", json={})
        assert ref.status_code == 200
        assert ref.json()["asset_type"] == "character_reference"

        glb = await ac.post(
            f"/api/v1/characters/{cid}/upload-3d-model",
            files={"file": ("meera.glb", b"glTFmockmodelbytes", "model/gltf-binary")},
        )
        assert glb.status_code == 200
        assert "meera" in glb.json()["visual_reference"] or glb.json()["visual_reference"].endswith(
            ".glb"
        )

        # Missing character fails cleanly (404)
        miss_char = await ac.post("/api/v1/characters/does-not-exist/generate-reference", json={})
        assert miss_char.status_code == 404

        # Scene saved with an unknown AI blender_template falls back cleanly instead of 422
        sc_ai = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Victorian Apothecary Bottle Orbit",
                "visual_type": "blender_3d",
                "environment": "historical museum shelf",
                "blender_template": "object_showcase_orbit",
            },
        )
        assert sc_ai.status_code == 201
        fb_ok = await ac.post(f"/api/v1/scenes/{sc_ai.json()['id']}/generate-3d", json={})
        assert fb_ok.status_code == 200
        assert fb_ok.json()["asset_type"] == "blender_render"
