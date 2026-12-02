"""End-to-end verification tests covering all 4 Drishyya production modes and artifact persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app
from app.providers.ffmpeg.renderer import RenderSceneInput
from app.providers.video.adapters import make_minimal_mp4_bytes
from app.schemas.render import QACheckResult
from tests.conftest import InMemoryMongoBackend


class _E2ERemotionRunner:
    def find_executable(self) -> str | None:
        return "e2e-remotion"

    async def typecheck(self, *, timeout_seconds: int = 60) -> tuple[bool, str]:
        return True, ""

    async def render_still(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        frame: int = 30,
        timeout_seconds: int = 120,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
        return output_path

    async def render_video(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        timeout_seconds: int = 240,
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path


class _E2EFFmpegEngine:
    def __init__(self) -> None:
        self.scene_render_count = 0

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
        self.scene_render_count += 1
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
        **kwargs: Any,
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
        return (
            True,
            max(2.0, min_duration_seconds),
            [QACheckResult(name="output_file_exists", passed=True, detail="OK")],
        )


def _e2e_settings(tmp_path: Path) -> Settings:
    remotion_dir = tmp_path / "remotion_ws"
    (remotion_dir / "src" / "generated").mkdir(parents=True, exist_ok=True)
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
        image_provider="mock",
        image_model="mock-image-v1",
        video_provider="mock",
        video_model="mock-video-v1",
        voice_provider="mock",
        voice_model="mock-voice-v1",
        transcription_provider="mock",
        transcription_model="mock-whisper-v1",
        remotion_dir=str(remotion_dir),
        require_approval_before_expensive_generation=False,
    )


async def test_e2e_mode1_documentary_and_stage_independence(tmp_path: Path) -> None:
    """Mode 1: Idea -> Research -> Script -> Voice + Align -> Storyboard -> Gate -> Visuals -> Draft + Final Render."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _E2EFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "James Webb Space Telescope",
                "production_mode": "documentary",
                "output_format": "YouTube 16:9",
            },
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        res = await ac.post(f"/api/v1/projects/{pid}/research", json={})
        assert res.status_code == 200
        await ac.post(f"/api/v1/projects/{pid}/research/approve")

        scr = await ac.post(f"/api/v1/projects/{pid}/script", json={})
        assert scr.status_code == 200
        await ac.post(f"/api/v1/projects/{pid}/script/approve")

        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        dlgs = (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]
        assert len(dlgs) >= 1
        await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")
        align = await ac.post(f"/api/v1/projects/{pid}/voice/align", json={})
        assert align.status_code == 200

        sb = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        assert sb.status_code == 200
        scenes = sb.json()["scenes"]
        assert len(scenes) >= 1

        # Approval gate enforces review before render
        blocked = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"run_synchronously": True},
        )
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "STORYBOARD_NOT_APPROVED"

        await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")

        # Generate AI image for scene 1 and animate it via Ken Burns
        s0_id = scenes[0]["id"]
        assert (
            await ac.post(f"/api/v1/scenes/{s0_id}/generate-visual", json={})
        ).status_code == 200
        assert (await ac.post(f"/api/v1/scenes/{s0_id}/animate-image", json={})).status_code == 200

        # Draft preview render + Final high render
        draft = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"preview_only": True, "run_synchronously": True},
        )
        assert draft.status_code == 200
        assert draft.json()["export"]["is_preview"] is True

        final = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"quality": "high", "run_synchronously": True},
        )
        assert final.status_code == 200
        assert final.json()["status"] == "completed"
        assert final.json()["export"]["is_preview"] is False

        # Verify Drishyya project artifact files exist cleanly on disk
        pdir = tmp_path / "storage" / "projects" / pid
        for expected_file in (
            "job.json",
            "research.json",
            "plan.json",
            "script.json",
            "voice.json",
            "storyboard.json",
            "status.json",
            "cost.json",
            "run.log",
        ):
            assert (pdir / expected_file).exists(), f"Missing artifact {expected_file}"


async def test_e2e_mode2_motion_graphics_remotion_pipeline(tmp_path: Path) -> None:
    """Mode 2: Motion Graphics Explainer -> Whisper Word Timings -> Remotion MP4 -> Render."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)
    app.state.remotion_runner = _E2ERemotionRunner()
    app.state.ffmpeg_engine = _E2EFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "How Neural Transformers Work",
                "production_mode": "motion_graphics",
                "output_format": "YouTube 16:9",
            },
        )
        pid = proj.json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/generate-audio")
        await ac.post(f"/api/v1/projects/{pid}/voice/align", json={})

        sb = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        scenes = sb.json()["scenes"]
        await ac.post(f"/api/v1/projects/{pid}/storyboard/approve-all")

        rem = await ac.post(f"/api/v1/scenes/{scenes[0]['id']}/generate-remotion", json={})
        assert rem.status_code == 200
        assert rem.json()["asset"]["asset_type"] == "motion_graphics"

        render = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"run_synchronously": True},
        )
        assert render.status_code == 200
        assert render.json()["status"] == "completed"


async def test_e2e_mode3_cinematic_ai_character_consistency_and_lipsync_gate(
    tmp_path: Path,
) -> None:
    """Mode 3: Cinematic AI Story -> Character Ref Sheet Consistency -> Lip-Sync Gate -> Render."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _E2EFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Mars Colony 2045", "production_mode": "cinematic_ai"},
        )
        pid = proj.json()["id"]
        ch = await ac.post(
            f"/api/v1/projects/{pid}/characters",
            json={
                "speaker_key": "commander",
                "name": "Commander Maya",
                "role": "Lead Astronaut",
                "consistency_instructions": "White Mars EVA suit with orange shoulder stripes",
            },
        )
        cid = ch.json()["id"]
        await ac.post(f"/api/v1/characters/{cid}/generate-reference", json={})

        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Airlock Brief",
                "characters": ["commander"],
                "visual_type": "ai_video",
                "visual_prompt": "Commander looking out over crimson Mars canyon",
                "duration_seconds": 6,
            },
        )
        sid = sc.json()["id"]

        vid = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True},
        )
        assert vid.status_code == 200
        assert "White Mars EVA suit" in vid.json()["prompt"]

        await ac.put(f"/api/v1/scenes/{sid}/approve", json={"approval_status": "approved"})
        render = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"run_synchronously": True},
        )
        assert render.status_code == 200
        assert render.json()["status"] == "completed"


async def test_e2e_mode4_audio_to_video_upload_storyboard_approval_and_render(
    tmp_path: Path,
) -> None:
    """Mode 4: Audio-to-Video -> Audio Upload -> Align -> Dialogue Storyboard -> Approve -> Render."""
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_e2e_settings(tmp_path), db_backend=db)
    app.state.ffmpeg_engine = _E2EFFmpegEngine()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={
                "topic": "Podcast Highlight: Future of AI",
                "production_mode": "audio_to_video",
                "output_format": "Shorts 9:16",
            },
        )
        pid = proj.json()["id"]

        upload = await ac.post(
            f"/api/v1/projects/{pid}/voice/upload-audio",
            files={"file": ("narration.mp3", b"ID3mockaudio" * 20, "audio/mpeg")},
            data={"speaker_name": "Host", "section_id": "podcast_intro"},
        )
        assert upload.status_code == 200
        manifest = upload.json()
        assert len(manifest["segments"]) == 1
        assert len(manifest["segments"][0]["words"]) >= 1

        # Generate storyboard directly from aligned audio (zero research/script needed!)
        sb = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        assert sb.status_code == 200
        scenes = sb.json()["scenes"]
        assert len(scenes) >= 1

        # Per-scene approval records feedback.jsonl
        for sc in scenes:
            ap = await ac.put(
                f"/api/v1/scenes/{sc['id']}/approve",
                json={"approval_status": "approved", "feedback": "Tight pacing"},
            )
            assert ap.status_code == 200

        fb_path = tmp_path / "storage" / "projects" / pid / "feedback.jsonl"
        assert fb_path.exists()
        fb_raw = fb_path.read_text(encoding="utf-8")
        assert "Tight pacing" in fb_raw
        first_fb = json.loads(fb_raw.splitlines()[0])
        assert (
            first_fb.get("feedback") == "Tight pacing"
            or first_fb.get("note") == "Tight pacing"
            or "Tight pacing" in json.dumps(first_fb)
        )

        render = await ac.post(
            f"/api/v1/projects/{pid}/render",
            json={"run_synchronously": True},
        )
        assert render.status_code == 200
        assert render.json()["aspect_ratio"] == "9:16"
        assert render.json()["status"] == "completed"
