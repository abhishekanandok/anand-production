"""Integration and FFmpeg composition tests for Phase 7 xfade, ducking, SFX, and draft previews."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.ffmpeg.renderer import (
    RenderSceneInput,
    SubprocessFFmpegEngine,
    build_xfade_filter_graph,
)
from app.providers.video.adapters import make_minimal_mp4_bytes
from app.schemas.render import QACheckResult
from tests.conftest import InMemoryMongoBackend


class _RecordingFFmpegEngine:
    def __init__(self) -> None:
        self.compose_calls: list[dict[str, Any]] = []

    def check_installed(self) -> tuple[str, str]:
        return ("ffmpeg", "ffprobe")

    async def render_scene_segment(
        self,
        *,
        scene: RenderSceneInput,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        cancel_check: Any = None,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path

    async def compose_final_video(
        self,
        *,
        scene_segments: list[Path],
        dialogue_audio_paths: list[tuple[Path, float]],
        subtitle_path: Path | None,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        normalize_audio: bool,
        fade_audio_seconds: float,
        cancel_check: Any = None,
        scene_transitions: list[str] | None = None,
        scene_durations: list[float] | None = None,
        background_music_path: Path | None = None,
        duck_background_music: bool = True,
        sfx_tracks: list[tuple[Path, float]] | None = None,
    ) -> Path:
        self.compose_calls.append(
            {
                "segments": len(scene_segments),
                "transitions": scene_transitions,
                "durations": scene_durations,
                "bgm": background_music_path,
                "duck": duck_background_music,
                "sfx": sfx_tracks,
                "width": width,
                "height": height,
            }
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path

    async def run_qa_checks(
        self,
        *,
        output_path: Path,
        expected_width: int,
        expected_height: int,
        expected_aspect_ratio: str,
        min_duration_seconds: float,
        scene_segments: list[Path],
        subtitle_path: Path | None,
    ) -> tuple[bool, float, list[QACheckResult]]:
        return (
            True,
            max(1.0, min_duration_seconds),
            [QACheckResult(name="output_file_exists", passed=True, detail="OK")],
        )


def _phase7_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
    )


def test_build_xfade_filter_graph_computes_offsets_and_transitions() -> None:
    graph, total_dur = build_xfade_filter_graph(
        segment_durations=[5.0, 6.0, 4.0],
        transitions=["crossfade", "dip_to_black"],
        fps=30,
        transition_duration=0.5,
    )
    assert "xfade=transition=fade:duration=0.500:offset=4.500[vx1]" in graph
    assert "xfade=transition=fadeblack:duration=0.500:offset=10.000[vxout]" in graph
    assert abs(total_dur - 14.0) < 0.01


async def test_draft_preview_export_transitions_music_ducking_and_sfx(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase7_settings(tmp_path), db_backend=db)
    rec = _RecordingFFmpegEngine()
    app.state.ffmpeg_engine = rec

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Deep Ocean Mysteries", "output_format": "YouTube 16:9"},
        )
        pid = proj.json()["id"]

        # Create 2 approved scenes with transitions & SFX tags
        await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Surface Dive",
                "duration_seconds": 5,
                "transition": "crossfade",
                "sound_effects": ["splash"],
            },
        )
        await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Mariana Trench",
                "duration_seconds": 7,
                "transition": "dip_to_black",
            },
        )
        await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")

        # Place local BGM + SFX files inside project assets folders
        music_dir = tmp_path / "storage" / "projects" / pid / "assets" / "music"
        sfx_dir = tmp_path / "storage" / "projects" / pid / "assets" / "sfx"
        music_dir.mkdir(parents=True, exist_ok=True)
        sfx_dir.mkdir(parents=True, exist_ok=True)
        bgm_file = music_dir / "ambient.mp3"
        bgm_file.write_bytes(b"ID3mockmp3")
        sfx_file = sfx_dir / "splash.wav"
        sfx_file.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")

        # Trigger fast draft preview render
        preview_res = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={
                "preview_only": True,
                "enable_transitions": True,
                "duck_background_music": True,
                "sound_effects": False,  # only the user-supplied SFX file in this test
                "run_synchronously": True,
            },
        )
        assert preview_res.status_code == 200
        job = preview_res.json()
        assert job["status"] == "completed"
        assert job["resolution"] == "1280x720"
        assert job["export"]["export_type"] == "preview_draft"
        assert job["export"]["is_preview"] is True

        assert len(rec.compose_calls) == 1
        call = rec.compose_calls[0]
        assert call["transitions"] == ["crossfade", "dip_to_black"]
        # Shot 1 is lengthened by its 0.45s crossfade overlap so picture stays synced to voice.
        assert call["durations"] == [5.45, 7.0]
        assert call["bgm"] == bgm_file
        assert call["duck"] is True
        assert call["sfx"] == [(sfx_file, 0.0)]

        # Also verifies project preview directory received the rendered file
        preview_copy_dir = tmp_path / "storage" / "projects" / pid / "renders" / "preview"
        assert any(preview_copy_dir.glob("*.mp4"))


async def test_real_ffmpeg_zero_audio_preserves_full_scene_duration(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return
    engine = SubprocessFFmpegEngine(_phase7_settings(tmp_path))
    s1 = tmp_path / "s1.mp4"
    s2 = tmp_path / "s2.mp4"
    out = tmp_path / "final.mp4"
    await engine.render_scene_segment(
        scene=RenderSceneInput("1", 0, 2.0, None, False, "Static"),
        output_path=s1,
        width=640,
        height=360,
        fps=24,
        crf=28,
    )
    await engine.render_scene_segment(
        scene=RenderSceneInput("2", 1, 2.0, None, False, "Static"),
        output_path=s2,
        width=640,
        height=360,
        fps=24,
        crf=28,
    )
    await engine.compose_final_video(
        scene_segments=[s1, s2],
        dialogue_audio_paths=[],
        subtitle_path=None,
        output_path=out,
        width=640,
        height=360,
        fps=24,
        crf=28,
        normalize_audio=False,
        fade_audio_seconds=0.0,
        scene_transitions=["crossfade", "cut"],
        scene_durations=[2.0, 2.0],
    )
    passed, dur, checks = await engine.run_qa_checks(
        output_path=out,
        expected_width=640,
        expected_height=360,
        expected_aspect_ratio="16:9",
        min_duration_seconds=3.5,
        scene_segments=[s1, s2],
        subtitle_path=None,
    )
    assert passed is True, checks
    assert dur >= 3.2
