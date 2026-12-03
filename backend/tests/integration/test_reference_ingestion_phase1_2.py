"""Integration tests for Reference Video Learning Studio Phase 1 & 2: ingestion, metadata, scenes, and keyframes."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from tests.conftest import InMemoryMongoBackend


def _ref_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        transcription_provider="mock",
        transcription_model="mock-whisper-v1",
        max_upload_mb=25,
    )


def _make_multicut_mp4(out_path: Path) -> None:
    """Generate a real 3-second two-scene MP4 + silent AAC audio using FFmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=#087F7F:s=320x180:d=1.5:r=24",
        "-f",
        "lavfi",
        "-i",
        "color=c=#FFD21F:s=320x180:d=1.5:r=24",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=16000:cl=mono:d=3.0",
        "-filter_complex",
        "[0:v][1:v]concat=n=2:v=1:a=0[v]",
        "-map",
        "[v]",
        "-map",
        "2:a",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, check=False)
    assert res.returncode == 0, res.stderr.decode("utf-8", errors="ignore")


async def test_reference_upload_real_ffmpeg_metadata_scenes_and_keyframes(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")

    sample_mp4 = tmp_path / "two_cuts.mp4"
    _make_multicut_mp4(sample_mp4)

    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_ref_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        col_res = await ac.post(
            "/api/v1/references/collections",
            json={"name": "Tech Commercials", "description": "High-craft launches"},
        )
        assert col_res.status_code == 201
        col_id = col_res.json()["id"]

        up_res = await ac.post(
            "/api/v1/references/upload",
            files={"file": ("launch_film.mp4", sample_mp4.read_bytes(), "video/mp4")},
            data={
                "name": "Swaasta Visual Benchmark",
                "description": "Fast teal to yellow transition test",
                "collection_id": col_id,
                "auto_process": "true",
                "run_synchronously": "true",
            },
        )
        assert up_res.status_code == 201
        ref = up_res.json()
        ref_id = ref["id"]
        assert ref["status"] == "ingested"
        assert ref["progress_pct"] == 100
        assert ref["technical_metadata"]["width"] == 320
        assert ref["technical_metadata"]["height"] == 180
        assert ref["technical_metadata"]["has_audio"] is True
        assert ref["scene_count"] >= 2
        assert ref["keyframe_count"] >= 2
        assert len(ref["transcript_text"]) > 0

        scenes_res = await ac.get(f"/api/v1/references/{ref_id}/scenes")
        assert scenes_res.status_code == 200
        scenes = scenes_res.json()["items"]
        assert len(scenes) >= 2
        first_kf_url = scenes[0]["keyframe_url"]
        assert first_kf_url is not None

        img_res = await ac.get(first_kf_url)
        assert img_res.status_code == 200
        assert img_res.content.startswith(b"\xff\xd8\xff")

        sse_res = await ac.get(f"/api/v1/references/{ref_id}/stream")
        assert sse_res.status_code == 200
        assert '"status": "ingested"' in sse_res.text


async def test_reference_url_import_and_collection_update_delete(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")

    sample_mp4 = tmp_path / "url_clip.mp4"
    _make_multicut_mp4(sample_mp4)

    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_ref_settings(tmp_path), db_backend=db)

    async def _fake_downloader(url: str, dest_dir: Path, max_bytes: int) -> str:
        target = dest_dir / "imported_spot.mp4"
        target.write_bytes(sample_mp4.read_bytes())
        return str(target)

    app.state.reference_url_downloader = _fake_downloader

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Reject private/unsafe URL when default downloader runs
        bad_app = create_app(settings=_ref_settings(tmp_path / "bad"), db_backend=db)
        async with AsyncClient(transport=ASGITransport(app=bad_app), base_url="http://test") as bad_ac:
            bad = await bad_ac.post(
                "/api/v1/references/from-url",
                json={"url": "http://127.0.0.1:9999/secret.mp4", "name": "Bad"},
            )
            assert bad.status_code == 422

        imp = await ac.post(
            "/api/v1/references/from-url",
            json={
                "url": "https://cdn.example.com/reel.mp4",
                "name": "External Brand Film",
                "run_synchronously": True,
            },
        )
        assert imp.status_code == 201
        ref_id = imp.json()["id"]
        assert imp.json()["source_type"] == "url"
        assert imp.json()["status"] == "ingested"

        upd = await ac.patch(
            f"/api/v1/references/{ref_id}",
            json={"name": "Renamed Brand Film", "description": "Updated notes"},
        )
        assert upd.status_code == 200
        assert upd.json()["name"] == "Renamed Brand Film"

        del_res = await ac.delete(f"/api/v1/references/{ref_id}")
        assert del_res.status_code == 204
        assert (await ac.get(f"/api/v1/references/{ref_id}")).status_code == 404
