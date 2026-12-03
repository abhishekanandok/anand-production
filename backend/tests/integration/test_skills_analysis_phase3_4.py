"""Integration tests for Phase 3 (AI scene analysis & capability validation) and Phase 4 (skill extraction & versioning)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.base import AICapability
from app.providers.executor import ProviderExecutor
from app.providers.registry import ProviderRegistry
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_reference_ingestion_phase1_2 import _make_multicut_mp4


def _skills_settings(tmp_path: Path, research_provider: str = "mock") -> Settings:
    return Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        text_provider="mock",
        text_model="mock-model-v1",
        research_provider=research_provider,
        research_model="mock-model-v1" if research_provider == "mock" else "gpt-4o-mini",
        structure_provider="mock",
        structure_model="mock-model-v1",
        transcription_provider="mock",
        transcription_model="mock-whisper-v1",
        openai_api_key="sk-test" if research_provider == "openai" else None,
        gemini_api_key="test-gemini-key",
    )


async def test_capability_validation_rejects_video_understanding_on_openai_and_non_vision_provider(
    tmp_path: Path,
) -> None:
    # OpenAI lacks VIDEO_UNDERSTANDING; ElevenLabs lacks VISION_ANALYSIS
    s = _skills_settings(tmp_path, research_provider="openai")
    reg = ProviderRegistry(s)
    assert reg.supports_capability("gemini", "gemini-4-carbon", AICapability.VIDEO_UNDERSTANDING)[0] is True
    assert reg.supports_capability("openai", "gpt-4o", AICapability.VISION_ANALYSIS)[0] is True
    assert reg.supports_capability("openai", "gpt-4o", AICapability.VIDEO_UNDERSTANDING)[0] is False
    assert reg.supports_capability("elevenlabs", "eleven_multilingual_v2", AICapability.VISION_ANALYSIS)[0] is False

    executor = ProviderExecutor(s, reg)
    from pydantic import BaseModel

    class Dummy(BaseModel):
        ok: bool

    with pytest.raises(Exception) as exc_info:
        await executor.execute_multimodal_structured(
            system_prompt="Analyze",
            user_prompt="Clip",
            response_schema=Dummy,
            require_video_understanding=True,
        )
    assert "VIDEO_UNDERSTANDING" in str(exc_info.value) or "video_understanding" in str(exc_info.value)


async def test_reference_analysis_skill_extraction_immutable_versioning_and_compare(
    tmp_path: Path,
) -> None:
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
            data={
                "name": "Cinema Reference A",
                "description": "Clean motion design launch style",
                "auto_process": "true",
                "run_synchronously": "true",
            },
        )
        assert up.status_code == 201
        ref_id = up.json()["id"]

        # Phase 3: AI Scene Analysis
        an_res = await ac.post(f"/api/v1/references/{ref_id}/analyze", json={})
        assert an_res.status_code == 200
        artifact = an_res.json()
        assert artifact["vision_validated"] is True
        assert artifact["video_understanding_validated"] is True
        assert artifact["analyzed_scene_count"] >= 2
        first_obs = artifact["scenes"][0]["observations"]
        assert first_obs["camera_angle"]
        assert first_obs["lighting"]
        assert first_obs["editing_rhythm"]

        art_get = await ac.get(f"/api/v1/references/{ref_id}/analysis")
        assert art_get.status_code == 200

        # Phase 4: Extract reusable skills with 3-tier evidence separation
        ex_res = await ac.post(f"/api/v1/references/{ref_id}/extract-skills", json={})
        assert ex_res.status_code == 200
        skills = ex_res.json()
        assert len(skills) >= 1
        sk = skills[0]
        sid = sk["id"]
        assert sk["validation_status"] == "draft"
        assert sk["version"] == 1
        assert len(sk["observed_characteristics"]) >= 1
        assert len(sk["inferred_techniques"]) >= 1
        assert len(sk["verified_methods"]) >= 1
        assert "kinetic_text" in sk["remotion_templates"]
        assert "abstract_data_viz" in sk["blender_templates"]

        # Approve v1
        ap = await ac.post(
            f"/api/v1/skills/{sid}/approve",
            json={"status": "approved", "notes": "Great hook style"},
        )
        assert ap.status_code == 200
        assert ap.json()["validation_status"] == "approved"

        # Editing approved skill creates v2 while preserving immutable v1 snapshot
        upd = await ac.patch(
            f"/api/v1/skills/{sid}",
            json={
                "camera_language": "Crisp push_in medium framing paired with pan reveals",
                "edit_notes": "Tightened camera framing instructions",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["version"] == 2

        vers = (await ac.get(f"/api/v1/skills/{sid}/versions")).json()
        assert [v["version_number"] for v in vers] == [2, 1]
        assert vers[1]["snapshot"]["version"] == 1

        # Create a second skill from second extraction to verify side-by-side comparison
        ex2 = await ac.post(f"/api/v1/references/{ref_id}/extract-skills", json={"focus_notes": "Motion"})
        sid2 = ex2.json()[0]["id"]
        cmp_res = await ac.post("/api/v1/skills/compare", json={"skill_ids": [sid, sid2]})
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["skills"]) == 2
        assert len(cmp_res.json()["shared_techniques"]) >= 1


async def test_builtin_creative_skills_seed_idempotently_and_list_cleanly(
    tmp_path: Path,
) -> None:
    from app.services.builtin_skills import BUILTIN_CREATIVE_SKILLS, seed_builtin_skills

    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_skills_settings(tmp_path), db_backend=db)

    # Seed twice and verify zero duplicates
    await db.connect()
    first = await seed_builtin_skills(db)
    second = await seed_builtin_skills(db)
    assert first == len(BUILTIN_CREATIVE_SKILLS)
    assert second == 0

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        listed = await ac.get("/api/v1/skills?status=approved")
        assert listed.status_code == 200
        ids = {item["id"] for item in listed.json()}
        for item in BUILTIN_CREATIVE_SKILLS:
            assert item["id"] in ids
