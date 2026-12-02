"""Integration tests for Phase 4 Remotion Motion Graphics Engine."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.video.adapters import make_minimal_mp4_bytes
from tests.conftest import InMemoryMongoBackend

_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\xf8\xff\xff?"
    b"\x00\x05\xfe\x02\xfeA\x89\x95\xd7\x00\x00\x00\x00IEND\xaeB`\x82"
)


class _FakeRemotionRunner:
    def __init__(self, *, fail_typechecks: int = 0) -> None:
        self.fail_typechecks = fail_typechecks
        self.typecheck_calls = 0
        self.still_calls = 0
        self.video_calls = 0
        self.last_props: dict[str, Any] | None = None

    def find_executable(self) -> str | None:
        return "fake-remotion"

    async def typecheck(self, *, timeout_seconds: int = 60) -> tuple[bool, str]:
        self.typecheck_calls += 1
        if self.typecheck_calls <= self.fail_typechecks:
            return (
                False,
                "src/generated/scene_test.tsx(12,5): error TS2304: Cannot find name 'BadProp'.",
            )
        return True, ""

    async def render_still(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        frame: int = 30,
        timeout_seconds: int = 120,
    ) -> Path:
        self.still_calls += 1
        self.last_props = props
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(_TINY_PNG)
        return output_path

    async def render_video(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        timeout_seconds: int = 240,
    ) -> Path:
        self.video_calls += 1
        self.last_props = props
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path


def _phase4_settings(tmp_path: Path, **overrides: Any) -> Settings:
    remotion_dir = tmp_path / "remotion_ws"
    (remotion_dir / "src" / "generated").mkdir(parents=True, exist_ok=True)
    defaults: dict[str, Any] = dict(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        structure_provider="mock",
        structure_model="mock-model-v1",
        text_provider="mock",
        text_model="mock-model-v1",
        remotion_dir=str(remotion_dir),
        remotion_max_repair_attempts=2,
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_remotion_missing_cli_returns_503(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    missing_dir = tmp_path / "missing_remotion"
    missing_dir.mkdir(parents=True, exist_ok=True)
    settings = _phase4_settings(tmp_path, remotion_dir=str(missing_dir))
    app = create_app(settings=settings, db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Quantum Entanglement", "production_mode": "motion_graphics"},
        )
        pid = proj.json()["id"]
        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"title": "Title Hook", "visual_type": "remotion_motion_graphics"},
        )
        sid = sc.json()["id"]

        res = await ac.post(f"/api/v1/scenes/{sid}/generate-remotion", json={})
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "REMOTION_NOT_INSTALLED"


async def test_remotion_render_word_timings_cache_and_still_preview(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _phase4_settings(tmp_path)
    app = create_app(settings=settings, db_backend=db)
    runner = _FakeRemotionRunner()
    app.state.remotion_runner = runner

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "CRISPR Gene Editing", "production_mode": "motion_graphics"},
        )
        pid = proj.json()["id"]

        # Create character + dialogue with Whisper word timings
        char = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={"speaker_key": "narrator", "name": "Aarav", "role": "Narrator"},
        )
        assert char.status_code in (200, 201)
        cid = char.json()["id"]

        dlg = await ac.post(
            f"/api/v1/projects/{pid}/dialogues",
            json={
                "section_id": "hook",
                "speaker_id": cid,
                "text": "CRISPR edits DNA precisely.",
            },
        )
        assert dlg.status_code in (200, 201)
        dlg_id = dlg.json()["id"]
        await db.collection("dialogues").update_one(
            {"id": dlg_id},
            {
                "$set": {
                    "word_timings": [
                        {"word": "CRISPR", "start": 10.0, "end": 10.6},
                        {"word": "edits", "start": 10.65, "end": 11.1},
                        {"word": "DNA", "start": 11.15, "end": 11.8},
                    ]
                }
            },
        )

        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "CRISPR Mechanism Timeline",
                "section_id": "hook",
                "dialogue_ids": [dlg_id],
                "visual_type": "timeline_animation",
                "duration_seconds": 10,
                "on_screen_text": "CRISPR-Cas9 Molecular Scissors",
            },
        )
        assert sc.status_code in (200, 201)
        sid = sc.json()["id"]

        # Full MP4 motion graphics render
        res = await ac.post(f"/api/v1/scenes/{sid}/generate-remotion", json={})
        assert res.status_code == 200
        body = res.json()
        assert body["cached"] is False
        assert body["preview_only"] is False
        assert body["repair_attempts"] == 0
        assert body["asset"]["asset_type"] == "motion_graphics"
        assert body["asset"]["mime_type"] == "video/mp4"
        assert body["spec"]["templateType"] == "timeline"
        assert body["spec"]["wordTimings"][0] == {"word": "CRISPR", "start": 0.0, "end": 0.6}
        assert Path(body["generated_tsx_path"]).exists()
        assert runner.video_calls == 1

        # Second call hits cache with zero extra render calls
        cached_res = await ac.post(f"/api/v1/scenes/{sid}/generate-remotion", json={})
        assert cached_res.status_code == 200
        assert cached_res.json()["cached"] is True
        assert runner.video_calls == 1

        # Still frame preview renders PNG
        still_res = await ac.post(
            f"/api/v1/scenes/{sid}/generate-remotion",
            json={"preview_only": True, "frame": 45},
        )
        assert still_res.status_code == 200
        still_body = still_res.json()
        assert still_body["preview_only"] is True
        assert still_body["asset"]["asset_type"] == "image"
        assert still_body["asset"]["mime_type"] == "image/png"
        assert runner.still_calls == 1

        # Cleanup generated test dir if needed
        shutil.rmtree(settings.remotion_path, ignore_errors=True)


async def test_remotion_bounded_repair_loop_success_and_exhaustion(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _phase4_settings(tmp_path, remotion_max_repair_attempts=2)
    app = create_app(settings=settings, db_backend=db)

    # Succeeds after 2 TS errors (1 initial + 1st repair fails -> 2nd repair succeeds)
    runner_recover = _FakeRemotionRunner(fail_typechecks=2)
    app.state.remotion_runner = runner_recover

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Gravity Waves"})
        pid = proj.json()["id"]
        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"title": "Wave Chart", "visual_type": "data_visualization"},
        )
        sid = sc.json()["id"]

        ok_res = await ac.post(f"/api/v1/scenes/{sid}/generate-remotion", json={})
        assert ok_res.status_code == 200
        assert ok_res.json()["repair_attempts"] == 2
        assert runner_recover.typecheck_calls == 3

        # Exhausting max repairs returns 422 REMOTION_COMPILE_FAILED (never skips silently)
        runner_broken = _FakeRemotionRunner(fail_typechecks=10)
        app.state.remotion_runner = runner_broken
        fail_res = await ac.post(
            f"/api/v1/scenes/{sid}/generate-remotion",
            json={"force_refresh": True},
        )
        assert fail_res.status_code == 422
        assert fail_res.json()["error"]["code"] == "REMOTION_COMPILE_FAILED"
        assert fail_res.json()["error"]["details"]["repair_attempts"] == 2
