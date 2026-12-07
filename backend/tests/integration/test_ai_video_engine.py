"""AI-video engine: voice-locked shot timeline, AI casting, motion prompts, Omni adapter, music."""

from __future__ import annotations

import base64
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.providers.video.adapters import GeminiVideoAdapter, make_minimal_mp4_bytes
from app.services.motion_prompt import build_motion_prompt
from app.services.style_context import ProjectStyle
from app.services.timeline import build_shot_timeline
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import (
    _autopilot_settings,
    _FakeAutopilotFFmpeg,
)


def _line(i: int, key: str, text: str, dur: float, pause_ms: int = 300) -> dict[str, Any]:
    words = text.split()
    step = dur / len(words)
    return {
        "id": f"d{i}",
        "order_index": i,
        "speaker_key": key,
        "speaker_name": key.title(),
        "text": text,
        "duration_seconds": dur,
        "pause_after_ms": pause_ms,
        "word_timings": [
            {"word": w, "start": j * step, "end": (j + 1) * step} for j, w in enumerate(words)
        ],
    }


def test_timeline_locks_shots_to_voice_and_splits_long_lines() -> None:
    lines = [
        _line(0, "tara", "Hello friends today we learn something", 3.0),
        _line(1, "bolt", "Beep boop " * 8, 11.0),  # too long for one AI clip
        _line(2, "tara", "Bye", 1.0),
    ]
    scenes = [
        {"title": "Intro", "dialogue_ids": ["d0"], "duration_seconds": 9},
        {"title": "Cutaway", "dialogue_ids": [], "duration_seconds": 4},
        {"title": "Robot", "dialogue_ids": ["d1"], "duration_seconds": 3},
        {"title": "Outro", "dialogue_ids": [], "duration_seconds": 5},  # absorbs d2
    ]
    shots = build_shot_timeline(scenes, lines, on_camera_keys={"tara", "bolt"})
    total_voice = sum(d["duration_seconds"] + d["pause_after_ms"] / 1000 for d in lines)
    assert sum(s["duration_seconds"] for s in shots) == pytest.approx(total_voice, abs=0.01)
    # Every shot fits one AI video clip.
    assert max(s["duration_seconds"] for s in shots) <= 8.0
    # Shots are contiguous on the voice track.
    for a, b in zip(shots, shots[1:], strict=False):
        assert b["start_seconds"] == pytest.approx(a["start_seconds"] + a["duration_seconds"], abs=0.01)
    # The long robot line was split into parts, each knowing its own words.
    robot_parts = [s for s in shots if s["title"].startswith("Robot")]
    assert len(robot_parts) == 2
    assert all(p["spoken_lines"] and p["spoken_lines"][0]["on_camera"] for p in robot_parts)
    # The cutaway shares the intro line's time as voice-over (nobody lip-syncs there).
    cut = next(s for s in shots if s["title"] == "Cutaway")
    assert cut["spoken_lines"] and not any(x["on_camera"] for x in cut["spoken_lines"])


def test_timeline_untouched_without_voice_durations() -> None:
    scenes = [{"title": "A", "dialogue_ids": [], "duration_seconds": 5}]
    assert build_shot_timeline(scenes, [{"id": "x", "duration_seconds": None}]) == scenes


def test_motion_prompt_directs_lip_sync_only_for_on_camera_speaker() -> None:
    style = ProjectStyle(
        skills=[{"id": "s", "name": "Toon", "animation_medium": "3D Pixar-style cartoon animation"}]
    )
    chars = {"tara": {"name": "Tara", "on_camera": True, "consistency_instructions": "yellow coat"}}
    scene = {
        "visual_description": "Tara in her lab",
        "characters": ["tara"],
        "character_actions": "waves",
        "spoken_lines": [
            {"speaker_name": "Tara", "speaker_key": "tara", "text": "Namaste!", "on_camera": True}
        ],
    }
    prompt = build_motion_prompt(scene, style, chars)
    assert prompt.startswith("3D Pixar-style cartoon animation video.")
    assert 'saying: "Namaste!"' in prompt
    assert "yellow coat" in prompt
    assert "Absolutely no text, letters, numbers" in prompt

    vo = build_motion_prompt(
        {**scene, "spoken_lines": [{"speaker_name": "Narrator", "text": "Once", "on_camera": False}]},
        style,
        chars,
    )
    assert "off-screen (voice-over)" in vo
    assert "saying:" not in vo
    assert style.is_animated is True


async def test_omni_adapter_image_to_video_polls_until_complete() -> None:
    calls: dict[str, Any] = {}

    class _Interactions:
        async def create(self, **kwargs: Any) -> Any:
            calls["create"] = kwargs
            return SimpleNamespace(id="it-1", status="in_progress")

        async def get(self, interaction_id: str, **_: Any) -> Any:
            calls["polled"] = interaction_id
            return SimpleNamespace(
                id=interaction_id,
                status="completed",
                model="gemini-omni-1.1-flash",
                output_video=SimpleNamespace(data=base64.b64encode(make_minimal_mp4_bytes()).decode()),
            )

    adapter = GeminiVideoAdapter.__new__(GeminiVideoAdapter)
    adapter._client = SimpleNamespace(aio=SimpleNamespace(interactions=_Interactions()))
    import app.providers.video.adapters as mod

    real_sleep = mod.asyncio.sleep

    async def _no_sleep(_s: float) -> None:
        await real_sleep(0)

    mod.asyncio.sleep = _no_sleep  # type: ignore[assignment]
    try:
        res = await adapter.generate_video(
            prompt="Tara waves",
            aspect_ratio="9:16",
            duration_seconds=14,
            model="gemini-omni-flash-preview",
            reference_image_bytes=b"\xff\xd8\xff\xe0jpeg",
        )
    finally:
        mod.asyncio.sleep = real_sleep  # type: ignore[assignment]
    fmt = calls["create"]["response_format"]
    assert fmt["duration"] == "10s"  # clamped to the model's max clip length
    assert fmt["aspect_ratio"] == "9:16"
    assert calls["create"]["input"][0]["type"] == "image"
    assert calls["create"]["input"][0]["mime_type"] == "image/jpeg"
    assert calls["polled"] == "it-1"
    assert res.model == "gemini-omni-1.1-flash"
    assert b"ftyp" in res.video_bytes


async def test_autopilot_casts_characters_animates_every_shot_and_scores_music(
    tmp_path: Path,
) -> None:
    settings = _autopilot_settings(tmp_path)
    settings.music_provider = "mock"
    settings.music_model = "mock-music-v1"
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=settings, db_backend=db)
    app.state.ffmpeg_engine = _FakeAutopilotFFmpeg()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        pid = (
            await ac.post(
                "/api/v1/projects",
                json={"topic": "Why is the sky blue?", "autonomous_mode": True, "faceless": False},
            )
        ).json()["id"]
        ap = (
            await ac.post(
                f"/api/v1/projects/{pid}/autopilot",
                json={"youtube_trend_strategy": False, "run_synchronously": True},
            )
        ).json()
        assert ap["status"] == "completed", ap.get("error_message")

        # AI casting replaced the fixed starter cast (mock casting director invents Tara & Bolt).
        names = {c["name"] for c in ap["characters"]}
        assert {"Tara", "Bolt"} <= names
        chars = (await ac.get(f"/api/v1/projects/{pid}/characters")).json()["items"]
        on_cam = [c for c in chars if c["on_camera"]]
        assert on_cam and all(c["visual_reference"] for c in on_cam)

        # Every shot was produced as an AI video clip and reported live.
        assert ap["scenes"] and all(s["stage"] == "ready" for s in ap["scenes"])
        assert all(s["clip_url"] and s["image_url"] for s in ap["scenes"])
        assets = (await ac.get(f"/api/v1/projects/{pid}/assets")).json()["items"]
        clips = [a for a in assets if a["asset_type"] == "video_clip" and a["provider"] == "mock"]
        assert len(clips) == len(ap["scenes"])
        assert not any(a["provider"] == "ffmpeg_ken_burns" for a in assets)

        # A background score was generated.
        assert ap["music_url"]
        assert any(a["asset_type"] == "audio" for a in assets)

        # Shots follow the voice track exactly.
        sb = (await ac.get(f"/api/v1/projects/{pid}/storyboard")).json()
        dialogues = (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]
        voice_total = sum(
            float(d["duration_seconds"]) + d["pause_after_ms"] / 1000 for d in dialogues
        )
        assert sum(s["duration_seconds"] for s in sb["scenes"]) == pytest.approx(voice_total, abs=0.05)


def test_timeline_recovers_when_planner_piles_every_line_on_one_scene() -> None:
    """Run-1 regression: every scene listed the whole section, so shot 1 swallowed all lines."""
    lines = [_line(i, "tara" if i % 2 == 0 else "kittu", "Ek do teen chaar", 2.5) for i in range(8)]
    all_ids = [d["id"] for d in lines]
    scenes = [{"title": f"S{i}", "dialogue_ids": list(all_ids), "duration_seconds": 4} for i in range(8)]
    shots = build_shot_timeline(scenes, lines, on_camera_keys={"tara", "kittu"})
    # Each shot now carries its own line(s), spoken on camera, not equal-split cutaways.
    assert len(shots) == 8
    assert all(s["dialogue_ids"] for s in shots)
    assert all(any(x["on_camera"] for x in s["spoken_lines"]) for s in shots)
    assert [s["spoken_lines"][0]["speaker_key"] for s in shots] == [d["speaker_key"] for d in lines]


async def test_engine_goes_family_safe_after_a_safety_refusal() -> None:
    from app.core.exceptions import ProviderExecutionError
    from app.services.production_engine import ProductionEngine

    calls: list[str] = []

    class _Assets:
        async def generate_scene_visual(self, sid, payload):
            return SimpleNamespace(id="img", file_url="/img.jpg")

        async def generate_scene_video(self, sid, payload):
            calls.append(payload.prompt_override)
            if len(calls) == 1:
                raise ProviderExecutionError("Request blocked due to prohibited content", code="X")
            return SimpleNamespace(id="clip", file_url="/clip.mp4")

    class _Cast:
        async def list_project_characters(self, pid):
            return []

    engine = ProductionEngine.__new__(ProductionEngine)
    engine._assets = _Assets()
    engine._cd_repo = _Cast()
    stages: list[str] = []

    async def _progress(sid, upd):
        stages.append(upd.get("stage"))

    scene = {
        "id": "s1",
        "project_id": "p1",
        "title": "Jump",
        "visual_description": "A cat jumps off a tall roof",
        "duration_seconds": 3,
        "spoken_lines": [{"speaker_name": "Milo", "text": "Watch me!", "on_camera": True}],
    }
    failed = await engine.produce_all([scene], ProjectStyle(), override_budget=True, progress=_progress)
    assert failed == []
    assert len(calls) == 2
    assert "Wholesome, family-friendly" in calls[1]  # safe prompt after the refusal
    assert '"Watch me!"' not in calls[1]
    assert stages[-1] == "ready"


async def test_quota_exhaustion_trips_breaker_and_uses_camera_motion() -> None:
    from app.core.exceptions import ProviderExecutionError
    from app.services.production_engine import ProductionEngine

    keyframes: list[str] = []
    video_calls: list[str] = []
    animated: list[str] = []

    class _Assets:
        async def generate_scene_visual(self, sid, payload):
            keyframes.append(sid)
            return SimpleNamespace(id=f"img-{sid}", file_url=f"/{sid}.jpg")

        async def generate_scene_video(self, sid, payload):
            video_calls.append(sid)
            raise ProviderExecutionError(
                "Gemini Omni is rate-limited or busy (RESOURCE_EXHAUSTED).",
                code="RATE_LIMIT_EXCEEDED",
                retryable=True,
            )

        async def animate_scene_image(self, sid, payload):
            animated.append(sid)

    class _Cast:
        async def list_project_characters(self, pid):
            return []

    engine = ProductionEngine.__new__(ProductionEngine)
    engine._assets = _Assets()
    engine._cd_repo = _Cast()
    updates: dict[str, dict] = {}

    async def _progress(sid, upd):
        updates.setdefault(sid, {}).update(upd)

    scenes = [
        {"id": f"s{i}", "project_id": "p", "title": f"S{i}", "visual_description": "x", "duration_seconds": 3}
        for i in range(5)
    ]
    failed = await engine.produce_all(
        scenes, ProjectStyle(), override_budget=True, progress=_progress, concurrency=1
    )
    assert failed == []
    assert engine.quota_exhausted is True
    assert sorted(keyframes) == [s["id"] for s in scenes]  # every shot still gets its keyframe
    assert video_calls == ["s0"]  # breaker stops further video calls
    assert sorted(animated) == [s["id"] for s in scenes]
    assert all(u["stage"] == "ready" and u.get("fallback") and u.get("image_url") for u in updates.values())


async def test_resilience_retries_then_falls_back_and_respects_safety() -> None:
    from app.core.exceptions import ProviderExecutionError
    from app.providers.resilience import run_with_fallback

    seen: list[str] = []

    async def _call(model: str) -> str:
        seen.append(model)
        if model == "gemini-a":
            raise ProviderExecutionError("Rate limit hit", code="RATE_LIMIT_EXCEEDED", status_code=429, retryable=True)
        if model == "gemini-b":
            raise ProviderExecutionError("Model 'gemini-b' not found", code="X", status_code=404)
        return "ok"

    result, used = await run_with_fallback(["gemini-a", "gemini-b", "gemini-c"], _call, label="t")
    assert (result, used) == ("ok", "gemini-c")
    # A per-minute limit moves straight on to a model with quota; a 404 is skipped.
    assert seen == ["gemini-a", "gemini-b", "gemini-c"]

    # With no other model to take the call, a per-minute limit is retried with back-off.
    flaky: list[str] = []

    async def _flaky(model: str) -> str:
        flaky.append(model)
        if len(flaky) < 3:
            raise ProviderExecutionError("Rate limit hit", code="RATE_LIMIT_EXCEEDED", status_code=429, retryable=True)
        return "ok"

    assert await run_with_fallback(["gemini-solo"], _flaky, label="t") == ("ok", "gemini-solo")
    assert flaky == ["gemini-solo"] * 3

    async def _blocked(model: str) -> str:
        raise ProviderExecutionError("Request blocked due to prohibited content", code="X")

    with pytest.raises(ProviderExecutionError):
        await run_with_fallback(["gemini-a", "gemini-c"], _blocked, label="t")


async def test_motion_graphics_mode_scripts_without_research(tmp_path: Path) -> None:
    settings = _autopilot_settings(tmp_path)
    app = create_app(settings=settings, db_backend=InMemoryMongoBackend(available=True))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        pid = (
            await ac.post(
                "/api/v1/projects",
                json={"topic": "Phone etiquette", "production_mode": "motion_graphics"},
            )
        ).json()["id"]
        res = await ac.post(f"/api/v1/projects/{pid}/script", json={})
        assert res.status_code == 200, res.text


async def test_resilience_publishes_retry_and_fallback_events_to_the_production() -> None:
    from app.core.exceptions import ProviderExecutionError
    from app.providers.resilience import EVENT_LISTENER, run_with_fallback

    events: list[dict] = []
    token = EVENT_LISTENER.set(events.append)
    try:

        async def _call(model: str) -> str:
            if model == "gemini-a":
                raise ProviderExecutionError("busy", code="X", status_code=503, retryable=True)
            return "ok"

        await run_with_fallback(["gemini-a", "gemini-b"], _call, label="voice line 3", retries=1)
    finally:
        EVENT_LISTENER.reset(token)
    kinds = [e["kind"] for e in events]
    assert kinds == ["retry", "fallback", "recovered"]
    assert events[0]["label"] == "voice line 3" and events[1]["model"] == "gemini-b"
