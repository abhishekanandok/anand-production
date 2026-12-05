"""Integration tests for Phase 8 FFmpeg Rendering, Subtitles, Resume/Cancel, and QA."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.main import create_app
from app.providers.ffmpeg.renderer import RenderSceneInput
from app.providers.video.adapters import make_minimal_mp4_bytes
from app.repositories.render_repo import RenderRepository
from app.schemas.render import QACheckResult
from tests.conftest import InMemoryMongoBackend


def _phase8_settings(tmp_path: Path, **overrides) -> Settings:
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
        voice_provider="mock",
        voice_model="mock-voice-v1",
        ffmpeg_executable="nonexistent-ffmpeg-binary-xyz",
    )
    defaults.update(overrides)
    return Settings(**defaults)


class _FakeFFmpegEngine:
    def __init__(self, *, fail_second_scene_once: bool = False, fail_qa: bool = False) -> None:
        self.scene_calls: list[str] = []
        self.fail_second_scene_once = fail_second_scene_once
        self.fail_qa = fail_qa
        self._did_fail = False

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
        cancel_check=None,
    ) -> Path:
        self.scene_calls.append(scene.scene_id)
        if self.fail_second_scene_once and not self._did_fail and scene.order_index == 1:
            self._did_fail = True
            raise ProviderExecutionError(
                "Simulated mid-render FFmpeg crash on scene 2",
                code="RENDER_FAILED",
                status_code=502,
            )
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
        cancel_check=None,
    ) -> Path:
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
        if self.fail_qa:
            return (
                False,
                0.0,
                [
                    QACheckResult(
                        name="audio_stream_exists",
                        passed=False,
                        detail="Missing audio stream.",
                    )
                ],
            )
        return (
            True,
            max(10.0, min_duration_seconds),
            [
                QACheckResult(name="output_file_exists", passed=True, detail="OK"),
                QACheckResult(name="audio_stream_exists", passed=True, detail="OK"),
                QACheckResult(name="video_stream_exists", passed=True, detail="OK"),
                QACheckResult(name="resolution_matches", passed=True, detail="OK"),
                QACheckResult(name="aspect_ratio_matches", passed=True, detail="OK"),
                QACheckResult(name="subtitle_file_valid", passed=True, detail="OK"),
            ],
        )


async def test_ffmpeg_missing_returns_503(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase8_settings(tmp_path), db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Black Holes"})
        pid = proj.json()["id"]
        res = await ac.post(f"/api/v1/projects/{pid}/render", json={"run_synchronously": True})
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "FFMPEG_NOT_INSTALLED"


async def test_full_render_subtitles_qa_and_resume_preserves_intermediate_scenes(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    engine = _FakeFFmpegEngine(fail_second_scene_once=True)
    app = create_app(settings=_phase8_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = engine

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

        # Create research, script, multi-speaker dialogues + audio, and 2 storyboard scenes
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")

        sc1 = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"title": "Scene 1", "duration_seconds": 5, "visual_prompt": "Black hole"},
        )
        await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"title": "Scene 2", "duration_seconds": 6, "visual_prompt": "Galaxy"},
        )
        await ac.post(f"/api/v1/scenes/{sc1.json()['id']}/generate-visual", json={})
        await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")

        # First render fails on Scene 2 AFTER completing Scene 1
        first = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"run_synchronously": True},
        )
        assert first.status_code == 200
        job1 = first.json()
        assert job1["status"] == "failed"
        assert len(job1["intermediate_scene_paths"]) == 1
        assert len(engine.scene_calls) == 2  # attempted scene 1 (ok) and scene 2 (failed)

        # Resume job: Scene 1 MUST be reused without calling render_scene_segment for Scene 1 again!
        resumed = await ac.post(f"/api/v1/jobs/{job1['id']}/resume?run_synchronously=true")
        assert resumed.status_code == 200
        j2 = resumed.json()
        assert j2["status"] == "completed"
        assert j2["progress"] == 100
        assert len(engine.scene_calls) == 3  # only Scene 2 was rendered on resume!
        assert j2["export"]["qa_passed"] is True
        assert j2["export"]["resolution"] == "1920x1080"

        # Download MP4, SRT, and ASS subtitles (verify speaker labels & Hinglish text)
        exp_id = j2["export"]["id"]
        vid_dl = await ac.get(f"/api/v1/exports/{exp_id}/download?kind=video")
        assert vid_dl.status_code == 200
        assert b"ftyp" in vid_dl.content[:32]

        srt_dl = await ac.get(f"/api/v1/exports/{exp_id}/download?kind=srt")
        assert srt_dl.status_code == 200
        assert "Narrator" in srt_dl.text
        assert "00:00:00,000 -->" in srt_dl.text

        ass_dl = await ac.get(f"/api/v1/exports/{exp_id}/download?kind=ass")
        assert ass_dl.status_code == 200
        assert "[V4+ Styles]" in ass_dl.text
        # Karaoke captions: the spoken word is highlighted yellow (#FFE600 -> &H0000E6FF).
        assert "Style: Caption" in ass_dl.text
        assert r"\c&H0000E6FF&" in ass_dl.text


async def test_duplicate_job_cancel_startup_recovery_and_qa_failure(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase8_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _FakeFFmpegEngine(fail_qa=True)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "QA Fail Test"})
        pid = proj.json()["id"]
        await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={"title": "Scene 1", "duration_seconds": 5, "visual_prompt": "Stars"},
        )
        await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")

        # QA failure marks job failed rather than completed
        qa_fail = await ac.post(f"/api/v1/projects/{pid}/render", json={"run_synchronously": True})
        assert qa_fail.json()["status"] == "failed"
        assert "audio_stream_exists" in qa_fail.json()["error_message"]

        # Seed a running job to test duplicate rejection (409), cancellation, and restart recovery
        repo = RenderRepository(db)
        active = await repo.create_render_job(
            {
                "project_id": pid,
                "job_type": "render_youtube_16_9",
                "status": "running",
                "progress": 40,
                "current_stage": "rendering_scenes",
                "resolution": "1920x1080",
                "aspect_ratio": "16:9",
                "fps": 30,
                "quality": "standard",
                "intermediate_scene_paths": [],
                "logs": ["Running"],
                "error_message": None,
                "export_id": None,
            }
        )

        dup = await ac.post(f"/api/v1/projects/{pid}/render", json={})
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "DUPLICATE_JOB"

        cancelled = await ac.post(f"/api/v1/jobs/{active['id']}/cancel")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"

        # Seed another stale running job and test startup recovery
        stale = await repo.create_render_job(
            {
                "project_id": pid,
                "job_type": "render_youtube_16_9",
                "status": "running",
                "progress": 50,
                "current_stage": "rendering_scenes",
                "resolution": "1920x1080",
                "aspect_ratio": "16:9",
                "fps": 30,
                "quality": "standard",
                "intermediate_scene_paths": [],
                "logs": [],
                "error_message": None,
                "export_id": None,
            }
        )
        recovered = await repo.recover_interrupted_jobs()
        assert recovered == 1
        stale_after = await ac.get(f"/api/v1/jobs/{stale['id']}")
        assert stale_after.json()["status"] == "failed"
        assert "restart" in stale_after.json()["error_message"].lower()


async def test_subprocess_ffmpeg_compose_pads_audio_to_full_video_duration(
    tmp_path: Path, monkeypatch
) -> None:
    from app.providers.ffmpeg.renderer import SubprocessFFmpegEngine

    engine = SubprocessFFmpegEngine(_phase8_settings(tmp_path))
    monkeypatch.setattr(engine, "check_installed", lambda: ("ffmpeg", "ffprobe"))
    commands: list[list[str]] = []

    async def _fake_run(args: list[str], timeout: int = 300) -> tuple[int, bytes, bytes]:
        commands.append(args)
        Path(args[-1]).write_bytes(make_minimal_mp4_bytes())
        return 0, b"", b""

    monkeypatch.setattr(engine, "_run_cmd", _fake_run)

    seg = tmp_path / "scene_0.mp4"
    seg.write_bytes(make_minimal_mp4_bytes())
    clip1 = tmp_path / "line1.mp3"
    clip2 = tmp_path / "line2.wav"
    clip1.write_bytes(b"ID3")
    clip2.write_bytes(b"RIFF")
    out = tmp_path / "final.mp4"

    await engine.compose_final_video(
        scene_segments=[seg],
        dialogue_audio_paths=[(clip1, 0.35), (clip2, 0.5)],
        subtitle_path=None,
        output_path=out,
        width=1920,
        height=1080,
        fps=30,
        crf=22,
        normalize_audio=True,
        fade_audio_seconds=0.5,
    )

    audio_mix_cmd = commands[1]
    assert "-filter_complex" in audio_mix_cmd
    fc_expr = audio_mix_cmd[audio_mix_cmd.index("-filter_complex") + 1]
    assert "concat=n=2:v=0:a=1" in fc_expr
    assert "loudnorm" in fc_expr

    final_cmd = commands[-1]
    assert "-af" in final_cmd
    assert final_cmd[final_cmd.index("-af") + 1] == "apad"
    assert "-shortest" in final_cmd
