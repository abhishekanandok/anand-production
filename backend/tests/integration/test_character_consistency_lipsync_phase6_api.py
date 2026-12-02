"""Integration tests for Phase 6 character consistency, lip-sync gating, and Blender 3D hardening."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.image.adapters import MockImageAdapter
from app.providers.video.adapters import MockVideoAdapter, make_minimal_mp4_bytes
from tests.conftest import InMemoryMongoBackend


def _phase6_settings(tmp_path: Path, **overrides: Any) -> Settings:
    defaults: dict[str, Any] = dict(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        image_provider="mock",
        image_model="mock-image-v1",
        video_provider="mock",
        video_model="mock-video-v1",
        require_approval_before_expensive_generation=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_character_consistency_injected_across_visuals_and_video(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase6_settings(tmp_path), db_backend=db)

    seen_image_prompts: list[str] = []
    seen_video_refs: list[bytes | None] = []

    class _SpyImageAdapter(MockImageAdapter):
        async def generate_image(self, **kwargs: Any):
            seen_image_prompts.append(kwargs["prompt"])
            return await super().generate_image(**kwargs)

    class _SpyVideoAdapter(MockVideoAdapter):
        async def generate_video(self, **kwargs: Any):
            seen_video_refs.append(kwargs.get("reference_image_bytes"))
            return await super().generate_video(**kwargs)

    app.state.image_adapter_factory = lambda _p: _SpyImageAdapter()
    app.state.video_adapter_factory = lambda _p: _SpyVideoAdapter()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Quantum Computing"})
        pid = proj.json()["id"]

        char_res = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={
                "speaker_key": "dr_meera",
                "name": "Dr. Meera",
                "role": "Physicist",
                "consistency_instructions": "Round glasses, cobalt blazer, silver watch",
            },
        )
        cid = char_res.json()["id"]

        # Generate locked character reference sheet
        ref_res = await ac.post(f"/api/v1/characters/{cid}/generate-reference", json={})
        assert ref_res.status_code == 200
        ref_id = ref_res.json()["id"]

        sc_res = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Lab Explanation",
                "characters": ["dr_meera"],
                "visual_type": "ai_image",
                "visual_prompt": "Scientist explaining qubits inside modern observatory",
            },
        )
        sid = sc_res.json()["id"]

        # Visual image prompt automatically inherits character consistency lock + ref asset id
        vis_res = await ac.post(f"/api/v1/scenes/{sid}/generate-visual", json={})
        assert vis_res.status_code == 200
        vis_data = vis_res.json()
        assert ref_id in vis_data["reference_asset_ids"]
        assert "Round glasses, cobalt blazer, silver watch" in vis_data["prompt"]
        assert any("Character consistency lock" in p for p in seen_image_prompts)

        # AI video automatically receives character reference bytes when scene uses character
        vid_res = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True},
        )
        assert vid_res.status_code == 200
        assert ref_id in vid_res.json()["reference_asset_ids"]
        assert seen_video_refs[0] is not None


async def test_lipsync_capability_gated_and_executed_when_configured(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase6_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Spaceflight"})
        pid = proj.json()["id"]

        char = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={"speaker_key": "host", "name": "Kabir", "role": "Host"},
        )
        cid = char.json()["id"]
        await ac.post(f"/api/v1/characters/{cid}/generate-reference", json={})

        dlg = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={"section_id": "hook", "speaker_id": cid, "text": "Welcome aboard."},
        )
        dlg_id = dlg.json()["id"]

        # Create dummy audio asset on disk and attach to dialogue
        audio_dir = tmp_path / "storage" / "projects" / pid / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        audio_file = audio_dir / "host_01.wav"
        audio_file.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")
        await db.collection("dialogues").update_one(
            {"id": dlg_id},
            {"$set": {"audio_file_path": str(audio_file.relative_to(tmp_path))}},
        )

        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Host Welcome",
                "characters": ["host"],
                "dialogue_ids": [dlg_id],
                "visual_type": "character_animation",
                "visual_prompt": "Host greeting camera",
            },
        )
        sid = sc.json()["id"]

        # Without lip-sync provider configured -> explicit 422 LIPSYNC_NOT_CONFIGURED (never fakes!)
        gated = await ac.post(f"/api/v1/scenes/{sid}/lip-sync", json={})
        assert gated.status_code == 422
        assert gated.json()["error"]["code"] == "LIPSYNC_NOT_CONFIGURED"
        assert "recovery_hint" in gated.json()["error"]

        # With injected lip-sync adapter configured -> executes cleanly and saves MP4 clip
        @dataclass
        class _FakeLipSyncResult:
            video_bytes: bytes
            mime_type: str
            width: int
            height: int
            duration_seconds: float
            provider: str
            model: str
            estimated_cost_usd: float

        class _FakeLipSyncAdapter:
            async def generate_lip_sync(self, **_kwargs: Any) -> _FakeLipSyncResult:
                return _FakeLipSyncResult(
                    video_bytes=make_minimal_mp4_bytes(),
                    mime_type="video/mp4",
                    width=1080,
                    height=1080,
                    duration_seconds=4.0,
                    provider="synclabs",
                    model="lipsync-v2",
                    estimated_cost_usd=0.12,
                )

        app.state.lipsync_adapter_factory = lambda _p: _FakeLipSyncAdapter()
        ok = await ac.post(f"/api/v1/scenes/{sid}/lip-sync", json={})
        assert ok.status_code == 200
        assert ok.json()["provider"] == "synclabs"
        assert ok.json()["mime_type"] == "video/mp4"
