"""Integration and unit tests for Phase 5 AI Video Engine, Runway, Capability Gating, and Ken Burns."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.main import create_app
from app.providers.ffmpeg.renderer import (
    RenderSceneInput,
    build_finishing_filter,
    build_ken_burns_filter,
    build_xfade_filter_graph,
)
from app.providers.registry import ProviderRegistry
from app.providers.video.adapters import (
    MockVideoAdapter,
    RunwayVideoAdapter,
    make_minimal_mp4_bytes,
)
from app.schemas.common import TaskType
from tests.conftest import InMemoryMongoBackend


class _FakeKenBurnsFFmpeg:
    def __init__(self) -> None:
        self.calls: list[RenderSceneInput] = []

    def check_installed(self) -> tuple[str, str]:
        return "ffmpeg", "ffprobe"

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
        self.calls.append(scene)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(make_minimal_mp4_bytes())
        return output_path


def _phase5_settings(tmp_path: Path, **overrides: Any) -> Settings:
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


def test_build_ken_burns_filter_covers_camera_presets() -> None:
    vf_push, used_zp = build_ken_burns_filter(
        camera_movement="Slow push-in",
        width=1920,
        height=1080,
        fps=30,
        duration_seconds=6.0,
    )
    assert used_zp is True
    # Eased (smoothstep) push-in from 1.0 to 1.32 over the 180-frame shot.
    assert "zoompan=z='1.0+0.32*(3*pow(on/180,2)-2*pow(on/180,3))'" in vf_push
    assert "s=1920x1080:fps=30" in vf_push
    assert "scale=5760:3240" in vf_push  # 3x oversampling against zoompan jitter

    vf_pan, pan_zp = build_ken_burns_filter(
        camera_movement="Pan",
        width=1080,
        height=1920,
        fps=30,
        duration_seconds=4.0,
    )
    assert pan_zp is True
    assert "zoompan=z='1.22'" in vf_pan
    assert "s=1080x1920" in vf_pan

    vf_static, static_zp = build_ken_burns_filter(
        camera_movement="Static",
        width=1920,
        height=1080,
        fps=30,
        duration_seconds=5.0,
    )
    assert static_zp is False
    assert "zoompan" not in vf_static
    assert "crop=1920:1080" in vf_static  # fills the frame instead of letterboxing


def test_finishing_filter_and_transition_mapping() -> None:
    warm = build_finishing_filter(grade_preset="warm_documentary", grain_strength=7)
    assert warm.startswith("colorbalance=")
    assert "vignette=" in warm
    assert "noise=alls=7:allf=t+u" in warm
    assert build_finishing_filter(grade_preset="none", grain_strength=0, vignette=False) == ""
    assert "hue=s=0" in build_finishing_filter(grade_preset="noir_mono")

    graph, total = build_xfade_filter_graph(
        segment_durations=[3.0, 3.0, 3.0, 3.0],
        transitions=["whip_pan", "glitch_cut", "flash_white", "crossfade"],
        fps=30,
    )
    assert "transition=smoothleft" in graph
    assert "transition=pixelize" in graph
    assert "transition=fadewhite" in graph
    assert total < 12.0


def test_registry_runway_capability_and_mismatch_detection(tmp_path: Path) -> None:
    ok_settings = _phase5_settings(
        tmp_path,
        video_provider="runway",
        video_model="gen4_turbo",
        runway_api_key="rw-test-key",
    )
    reg_ok = ProviderRegistry(ok_settings).evaluate_task(TaskType.VIDEO)
    assert reg_ok.is_valid is True
    assert reg_ok.status == "configured"

    # OpenAI has no VIDEO_GENERATION capability -> explicitly rejected
    bad_cap_settings = _phase5_settings(
        tmp_path,
        video_provider="openai",
        video_model="gen4_turbo",
        openai_api_key="sk-test",
    )
    reg_bad = ProviderRegistry(bad_cap_settings).evaluate_task(TaskType.VIDEO)
    assert reg_bad.is_valid is False
    assert reg_bad.status == "unsupported_capability"

    # Missing RUNWAY_API_KEY
    missing_key = _phase5_settings(
        tmp_path,
        video_provider="runway",
        video_model="gen4_turbo",
        runway_api_key=None,
    )
    reg_missing = ProviderRegistry(missing_key).evaluate_task(TaskType.VIDEO)
    assert reg_missing.is_valid is False
    assert reg_missing.status == "missing_api_key"


async def test_animate_image_ken_burns_and_capability_guards(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_phase5_settings(tmp_path), db_backend=db)
    fake_ffmpeg = _FakeKenBurnsFFmpeg()
    app.state.ffmpeg_engine = fake_ffmpeg

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post(
            "/api/v1/projects",
            json={"topic": "Tectonic Plates", "output_format": "Shorts 9:16"},
        )
        pid = proj.json()["id"]
        sc = await ac.post(
            f"/api/v1/projects/{pid}/scenes",
            json={
                "title": "Continental Drift",
                "visual_type": "ai_image",
                "visual_prompt": "Animated earth continents shifting over oceans",
                "camera_movement": "Orbit",
                "duration_seconds": 6,
            },
        )
        sid = sc.json()["id"]

        # Animating before an image exists fails cleanly with 422 MISSING_SOURCE_IMAGE
        missing_res = await ac.post(f"/api/v1/scenes/{sid}/animate-image", json={})
        assert missing_res.status_code == 422
        assert missing_res.json()["error"]["code"] == "MISSING_SOURCE_IMAGE"

        # Generate scene image then animate via Ken Burns
        img_res = await ac.post(f"/api/v1/scenes/{sid}/generate-visual", json={})
        assert img_res.status_code == 200
        img_id = img_res.json()["id"]

        kb_res = await ac.post(f"/api/v1/scenes/{sid}/animate-image", json={})
        assert kb_res.status_code == 200
        kb = kb_res.json()
        assert kb["cache_hit"] is False
        assert kb["provider"] == "ffmpeg_ken_burns"
        assert kb["mime_type"] == "video/mp4"
        assert kb["width"] == 1080
        assert kb["height"] == 1920
        assert kb["reference_asset_ids"] == [img_id]
        assert len(fake_ffmpeg.calls) == 1
        assert fake_ffmpeg.calls[0].camera_movement == "Orbit"

        # Second call returns cached Ken Burns clip without invoking FFmpeg
        kb_cached = await ac.post(f"/api/v1/scenes/{sid}/animate-image", json={})
        assert kb_cached.status_code == 200
        assert kb_cached.json()["cache_hit"] is True
        assert len(fake_ffmpeg.calls) == 1

        # Image-to-video on an adapter without supports_image_to_video fails explicitly (422)
        class _TextOnlyVideoAdapter(MockVideoAdapter):
            supports_image_to_video = False

        app.state.video_adapter_factory = lambda _p: _TextOnlyVideoAdapter()
        cap_fail = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True, "reference_asset_id": img_id},
        )
        assert cap_fail.status_code == 422
        assert cap_fail.json()["error"]["code"] == "UNSUPPORTED_CAPABILITY"

    # Unsupported VIDEO_PROVIDER without custom factory rejects cleanly without silent fallback
    bad_app = create_app(
        settings=_phase5_settings(tmp_path, video_provider="openai", video_model="gpt-image-2"),
        db_backend=db,
    )
    async with AsyncClient(transport=ASGITransport(app=bad_app), base_url="http://test") as ac:
        res = await ac.post(
            f"/api/v1/scenes/{sid}/generate-video",
            json={"confirm_expensive": True},
        )
        assert res.status_code in (400, 422, 502)
        assert res.json()["error"]["code"] == "UNSUPPORTED_CAPABILITY"


async def test_runway_video_adapter_polling_and_quota(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def _fast_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.providers.video.adapters.asyncio.sleep", _fast_sleep)

    def _handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path == "/v1/image_to_video":
            return httpx.Response(200, json={"id": "task-rw-1"})
        if request.url.path == "/v1/tasks/task-rw-1":
            return httpx.Response(
                200,
                json={"status": "SUCCEEDED", "output": ["https://cdn.example.test/out.mp4"]},
            )
        if request.url.host == "cdn.example.test":
            return httpx.Response(200, content=make_minimal_mp4_bytes())
        return httpx.Response(429, json={"error": "rate limit"})

    transport = httpx.MockTransport(_handler)
    orig_async_client = httpx.AsyncClient

    def _patched_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr("app.providers.video.adapters.httpx.AsyncClient", _patched_client)

    adapter = RunwayVideoAdapter("rw-test-key")
    res = await adapter.generate_video(
        prompt="Slow cinematic zoom over Himalayan peaks",
        aspect_ratio="16:9",
        duration_seconds=5,
        model="gen4_turbo",
        reference_image_bytes=b"\x89PNG\r\n\x1a\nmock",
    )
    assert res.provider == "runway"
    assert res.mime_type == "video/mp4"
    assert b"ftyp" in res.video_bytes
    assert "POST /v1/image_to_video" in calls

    # Quota 429 on /v1/text_to_video raises structured QUOTA_EXCEEDED
    def _quota_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="quota exceeded")

    monkeypatch.setattr(
        "app.providers.video.adapters.httpx.AsyncClient",
        lambda *a, **kw: orig_async_client(
            *a, **{**kw, "transport": httpx.MockTransport(_quota_handler)}
        ),
    )
    with pytest.raises(ProviderExecutionError) as exc_info:
        await adapter.generate_video(
            prompt="Another prompt",
            aspect_ratio="16:9",
            duration_seconds=5,
            model="gen4_turbo",
        )
    assert exc_info.value.code == "QUOTA_EXCEEDED"
