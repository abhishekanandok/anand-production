"""Integration tests for Phase 10 Thumbnail/Metadata/Audit + E2E Scenarios 1-5."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.blender.runner import BlenderTemplateSpec
from app.providers.executor import ProviderExecutor
from app.providers.image.adapters import MockImageAdapter
from app.providers.mock_adapter import MockTextAdapter
from app.providers.registry import ProviderRegistry
from app.providers.video.adapters import make_minimal_mp4_bytes
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_render_api import _FakeFFmpegEngine


def _e2e_settings(tmp_path: Path, **overrides) -> Settings:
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
        voice_provider="mock",
        voice_model="mock-voice-v1",
        require_approval_before_expensive_generation=True,
    )
    defaults.update(overrides)
    return Settings(**defaults)


class _FakeBlenderRunner:
    async def render_template(
        self,
        *,
        template: BlenderTemplateSpec,
        params: dict,
        output_path: Path,
        timeout_seconds: int = 300,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path


async def test_phase10_metadata_thumbnail_approval_audit_and_cascade_delete(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Quantum Entanglement", "language": "Hinglish"},
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})

        # Missing metadata before generation -> 404
        missing = await ac.get(f"/api/v1/projects/{pid}/metadata")
        assert missing.status_code == 404

        # Generate metadata
        gen = await ac.post(
            f"/api/v1/projects/{pid}/metadata",
            json={"channel_identity": "Dark gold & cyan science documentary"},
        )
        assert gen.status_code == 200
        meta = gen.json()
        assert len(meta["youtube_title"]) >= 3
        assert len(meta["alternative_titles"]) >= 2
        assert len(meta["tags"]) >= 3
        assert len(meta["hashtags"]) >= 2
        assert len(meta["short_form_captions"]) >= 2
        assert meta["approval_status"] == "pending"

        # Generate 16:9 thumbnail image
        thumb = await ac.post(f"/api/v1/projects/{pid}/metadata/thumbnail", json={})
        assert thumb.status_code == 200
        tdata = thumb.json()
        assert tdata["thumbnail_asset_id"] is not None
        assert tdata["thumbnail_url"] is not None

        thumb_img = await ac.get(tdata["thumbnail_url"])
        assert thumb_img.status_code == 200
        assert thumb_img.content.startswith(b"\x89PNG\r\n\x1a\n")

        # Update metadata and approve -> advances project stage to completed
        upd = await ac.put(
            f"/api/v1/projects/{pid}/metadata",
            json={
                "youtube_title": "Quantum Entanglement Explained in Hinglish!",
                "approval_status": "approved",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["approval_status"] == "approved"
        assert upd.json()["youtube_title"] == "Quantum Entanglement Explained in Hinglish!"

        proj_after = await ac.get(f"/api/v1/projects/{pid}")
        assert proj_after.status_code == 200
        assert proj_after.json()["current_stage"] == "completed"

        # Audit logs track metadata generation, thumbnail creation, and approval
        logs = await ac.get(f"/api/v1/projects/{pid}/audit-logs")
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()["items"]]
        assert "metadata_generated" in actions
        assert "thumbnail_generated" in actions
        assert "metadata_approved_for_publishing" in actions

        # Cascade delete removes project, metadata, and audit logs cleanly
        deleted = await ac.delete(f"/api/v1/projects/{pid}")
        assert deleted.status_code == 204
        assert await db.collection("publishing_metadata").count_documents({"project_id": pid}) == 0
        assert await db.collection("audit_logs").count_documents({"project_id": pid}) == 0


async def test_e2e_scenario_1_hinglish_research_script_edit_restart(tmp_path: Path) -> None:
    """Scenario 1: topic -> Hinglish research -> approve -> script -> edit -> restart."""
    db = InMemoryMongoBackend(available=True)
    settings = _e2e_settings(tmp_path)
    app1 = create_app(settings=settings, db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://test") as c1:
        proj = await c1.post(
            "/api/v1/projects",
            json={
                "topic": "James Webb Telescope Discoveries",
                "category": "Science",
                "language": "Hinglish",
                "target_duration_seconds": 240,
            },
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        res = await c1.post(f"/api/v1/projects/{pid}/research", json={})
        assert res.status_code == 200
        assert res.json()["status"] == "draft"
        assert len(res.json()["sources"]) >= 1

        appr = await c1.post(f"/api/v1/projects/{pid}/research/approve")
        assert appr.status_code == 200

        sc = await c1.post(
            f"/api/v1/projects/{pid}/script",
            json={"hinglish_script_style": "roman"},
        )
        assert sc.status_code == 200
        script_data = sc.json()
        assert script_data["language"] == "Hinglish"

        sections = script_data["sections"]
        sections[0]["narration_text"] = "Swagat hai doston! JWST ki sabse badi khoj."
        upd = await c1.put(
            f"/api/v1/projects/{pid}/script",
            json={
                "title": script_data["title"],
                "hook": "JWST ne universe ki shuruaat dikha di.",
                "sections": sections,
                "change_summary": "Scenario 1 custom edit",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["current_version"] == 2

    # Simulate backend restart with a fresh FastAPI instance backed by the same DB
    app2 = create_app(settings=settings, db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as c2:
        persisted_script = await c2.get(f"/api/v1/projects/{pid}/script")
        assert persisted_script.status_code == 200
        pdata = persisted_script.json()
        assert pdata["current_version"] == 2
        assert pdata["hook"] == "JWST ne universe ki shuruaat dikha di."
        assert (
            pdata["sections"][0]["narration_text"] == "Swagat hai doston! JWST ki sabse badi khoj."
        )


async def test_e2e_scenario_2_multi_character_voices(tmp_path: Path) -> None:
    """Scenario 2: 3 characters with distinct voices generate distinct playable audio files."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "AI Revolution", "language": "Hinglish"},
        )
        pid = proj.json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})

        conv = await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        assert conv.status_code == 200

        chars = await ac.get(f"/api/v1/projects/{pid}/characters")
        assert chars.status_code == 200
        char_items = chars.json()["items"]
        assert len(char_items) == 3
        assert len({c["voice_id"] for c in char_items}) == 3

        gen_audio = await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")
        assert gen_audio.status_code == 200
        assert gen_audio.json()["succeeded"] == 3

        dialogues = (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]
        assert len({d["voice_id"] for d in dialogues}) == 3
        for item in dialogues:
            assert item["audio_status"] == "completed"
            wav = await ac.get(item["audio_url"])
            assert wav.status_code == 200
            assert wav.content[:4] == b"RIFF"


async def test_e2e_scenario_3_hybrid_storyboard_blender_and_sample_render(
    tmp_path: Path,
) -> None:
    """Scenario 3: AI image scene + AI video scene + Blender 3D scene -> draft sample render."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)
    app.state.blender_runner = _FakeBlenderRunner()
    app.state.ffmpeg_engine = _FakeFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Wormholes", "language": "Hinglish", "output_format": "YouTube 16:9"},
        )
        pid = proj.json()["id"]

        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")

        s1 = (
            await ac.post(
                f"/api/v1/projects/{pid}/scenes",
                json={
                    "title": "Opening Artwork",
                    "duration_seconds": 5,
                    "visual_type": "ai_image",
                    "visual_prompt": "Glowing wormhole bridge across galaxies",
                },
            )
        ).json()
        s2 = (
            await ac.post(
                f"/api/v1/projects/{pid}/scenes",
                json={
                    "title": "Spacetime Warp Clip",
                    "duration_seconds": 6,
                    "visual_type": "ai_video",
                    "visual_prompt": "Camera flying through cosmic tunnel",
                },
            )
        ).json()
        s3 = (
            await ac.post(
                f"/api/v1/projects/{pid}/scenes",
                json={
                    "title": "3D Singularity Orbit",
                    "duration_seconds": 6,
                    "visual_type": "blender_3d",
                    "blender_template": "black_hole",
                },
            )
        ).json()

        img_res = await ac.post(f"/api/v1/scenes/{s1['id']}/generate-visual", json={})
        assert img_res.status_code == 200
        assert img_res.json()["asset_type"] == "image"

        vid_res = await ac.post(
            f"/api/v1/scenes/{s2['id']}/generate-video",
            json={"confirm_expensive": True},
        )
        assert vid_res.status_code == 200
        assert vid_res.json()["asset_type"] == "video_clip"

        b3d_res = await ac.post(f"/api/v1/scenes/{s3['id']}/generate-3d", json={})
        assert b3d_res.status_code == 200
        assert b3d_res.json()["asset_type"] == "blender_render"

        await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")

        sample_render = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={
                "quality": "draft",
                "resolution": "1280x720",
                "run_synchronously": True,
            },
        )
        assert sample_render.status_code == 200
        rdata = sample_render.json()
        assert rdata["status"] == "completed"
        assert rdata["quality"] == "draft"
        assert rdata["resolution"] == "1280x720"
        assert rdata["export"]["qa_passed"] is True


async def test_e2e_scenario_4_long_form_to_vertical_short(tmp_path: Path) -> None:
    """Scenario 4: extract 30-45s vertical 9:16 Short with captions from long-form project."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _FakeFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Dark Matter", "language": "Hinglish", "output_format": "YouTube 16:9"},
        )
        pid = proj.json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Dark Matter Halo",
                "duration_seconds": 10,
                "visual_prompt": "Galaxy halo",
            },
        )

        extracted = await ac.post(
            f"/api/v1/projects/{pid}/shorts",
            json={
                "target_duration_seconds": 45,
                "platform_preset": "instagram_reels",
                "count": 1,
            },
        )
        assert extracted.status_code == 200
        short = extracted.json()["items"][0]
        assert short["aspect_ratio"] == "9:16"
        assert short["resolution"] == "1080x1920"

        rendered = await ac.post(f"/api/v1/shorts/{short['id']}/render")
        assert rendered.status_code == 200
        rdata = rendered.json()
        assert rdata["render_status"] == "completed"
        assert rdata["resolution"] == "1080x1920"
        assert rdata["export_id"] is not None

        srt = await ac.get(f"/api/v1/exports/{rdata['export_id']}/download?kind=srt")
        assert srt.status_code == 200
        assert "00:00:00,000 -->" in srt.text


async def test_e2e_scenario_5_per_task_model_routing_and_cost_tracking(tmp_path: Path) -> None:
    """Scenario 5: each task routes to its configured Gemini model and costs are tracked per model."""
    db = InMemoryMongoBackend(available=True)
    settings = _e2e_settings(
        tmp_path,
        gemini_api_key="test-gemini-key",
        research_provider="gemini",
        research_model="gemini-2.5-flash",
        text_provider="gemini",
        text_model="gemini-2.5-flash",
        structure_provider="gemini",
        structure_model="gemini-3.5-flash",
        image_provider="gemini",
        image_model="gemini-nano-banana-2.1",
    )
    app = create_app(settings=settings, db_backend=db)

    class _NamedTextAdapter(MockTextAdapter):
        def __init__(self, provider_name: str) -> None:
            self.provider_name = provider_name

        async def generate_structured(self, **kwargs):
            res = await super().generate_structured(**kwargs)
            res.provider = self.provider_name
            return res

    registry = ProviderRegistry(settings)
    app.state.provider_executor = ProviderExecutor(
        settings,
        registry,
        adapter_factory=lambda provider: _NamedTextAdapter(provider),
    )

    class _NamedImageAdapter(MockImageAdapter):
        def __init__(self, provider_name: str) -> None:
            self.provider_name = provider_name

        async def generate_image(self, **kwargs):
            res = await super().generate_image(**kwargs)
            res.provider = self.provider_name
            return res

    app.state.image_adapter_factory = lambda provider: _NamedImageAdapter(provider)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Neutron Stars", "language": "Hinglish"},
        )
        pid = proj.json()["id"]

        res = await ac.post(f"/api/v1/projects/{pid}/research", json={})
        assert res.status_code == 200
        assert res.json()["provider"] == "gemini"
        assert res.json()["model"] == "gemini-2.5-flash"

        await ac.post(f"/api/v1/projects/{pid}/research/approve")

        script = await ac.post(f"/api/v1/projects/{pid}/script", json={})
        assert script.status_code == 200
        assert script.json()["provider"] == "gemini"
        assert script.json()["model"] == "gemini-2.5-flash"

        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})

        sb = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        assert sb.status_code == 200
        scene_id = sb.json()["scenes"][0]["id"]

        img = await ac.post(f"/api/v1/scenes/{scene_id}/generate-visual", json={})
        assert img.status_code == 200
        assert img.json()["provider"] == "gemini"
        assert img.json()["model"] == "gemini-nano-banana-2.1"

        costs = await ac.get(f"/api/v1/projects/{pid}/costs")
        assert costs.status_code == 200
        cdata = costs.json()
        assert list(cdata["by_provider"]) == ["gemini"]
        assert "gemini-2.5-flash" in cdata["by_model"]
        assert "gemini-3.5-flash" in cdata["by_model"]
        assert "gemini-nano-banana-2.1" in cdata["by_model"]


async def test_thumbnail_matches_format_uses_cast_and_becomes_the_cover(tmp_path: Path) -> None:
    """A Shorts video gets a vertical cover drawn with its cast; cards show it as the cover."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)

    calls: list[dict] = []

    class _RecordingImageAdapter(MockImageAdapter):
        async def generate_image(self, **kwargs):  # type: ignore[override]
            calls.append(kwargs)
            return await super().generate_image(**kwargs)

    app.state.image_adapter_factory = lambda _provider: _RecordingImageAdapter()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Why cats land on their feet", "output_format": "Shorts 9:16"},
        )
        pid = proj.json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        assert (await ac.post(f"/api/v1/projects/{pid}/metadata", json={})).status_code == 200

        # A character sheet from production
        sheet = tmp_path / "storage" / "projects" / pid / "assets" / "kittu_sheet.png"
        sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.write_bytes(b"sheet-bytes")
        await db.collection("assets").insert_one(
            {
                "id": "char-1",
                "project_id": pid,
                "scene_id": None,
                "asset_type": "character_reference",
                "output_path": str(sheet),
                "mime_type": "image/png",
                "created_at": "2026-12-05T10:00:00Z",
            }
        )

        thumb = await ac.post(f"/api/v1/projects/{pid}/metadata/thumbnail", json={})
        assert thumb.status_code == 200
        assert calls[-1]["aspect_ratio"] == "9:16"
        assert calls[-1]["reference_images"] == [b"sheet-bytes"]
        assert "thumbnail/cover" in calls[-1]["prompt"]

        listed = (await ac.get("/api/v1/projects")).json()["items"]
        assert listed[0]["cover_url"] == thumb.json()["thumbnail_url"]

        # The thumbnail asset downloads as an attachment.
        dl = await ac.get(f"/api/v1/assets/{thumb.json()['thumbnail_asset_id']}/download")
        assert dl.status_code == 200
        assert "attachment" in dl.headers.get("content-disposition", "")
