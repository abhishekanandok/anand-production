"""Human review gate: autopilot pauses after the shot plan for approval or feedback."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.providers.executor import ProviderExecutor
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import (
    _autopilot_settings,
    _FakeAutopilotFFmpeg,
)


async def test_autopilot_pauses_for_review_revises_with_feedback_then_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AUTOPILOT_STORYBOARD_REVIEW", "true")
    settings = _autopilot_settings(tmp_path)
    settings.music_provider = "mock"
    settings.music_model = "mock-music-v1"
    assert settings.autopilot_storyboard_review is True
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=settings, db_backend=db)
    app.state.ffmpeg_engine = _FakeAutopilotFFmpeg()
    prompts: list[tuple[str, str]] = []

    class _Recording(ProviderExecutor):
        async def execute_structured(self, **kw):  # type: ignore[override]
            prompts.append((kw["system_prompt"], kw["user_prompt"]))
            return await super().execute_structured(**kw)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        app.state.provider_executor = _Recording(settings, app.state.provider_registry)
        pid = (
            await ac.post(
                "/api/v1/projects", json={"topic": "Why is the sky blue?", "autonomous_mode": True}
            )
        ).json()["id"]

        # 1. Autopilot stops after the shot plan, before any expensive generation.
        ap = (
            await ac.post(
                f"/api/v1/projects/{pid}/autopilot",
                json={"youtube_trend_strategy": False, "run_synchronously": True},
            )
        ).json()
        assert ap["status"] == "awaiting_review", ap.get("error_message")
        assert ap["current_step"] == "storyboard_review"
        assert "storyboard" in ap["completed_steps"]
        assets = (await ac.get(f"/api/v1/projects/{pid}/assets")).json()["items"]
        assert not any(a["asset_type"] in {"image", "video_clip", "audio"} for a in assets)
        assert (await ac.get(f"/api/v1/projects/{pid}/storyboard")).status_code == 200

        # Feedback needs words.
        empty = await ac.post(
            f"/api/v1/projects/{pid}/storyboard/review", json={"action": "revise", "feedback": ""}
        )
        assert empty.status_code == 409 or empty.status_code == 422

        # 2. "Shots" feedback: only the shot plan is re-planned, with the note in the prompt.
        prompts.clear()
        rev = (
            await ac.post(
                f"/api/v1/projects/{pid}/storyboard/review",
                json={
                    "action": "revise",
                    "scope": "shots",
                    "feedback": "Show the sunset sky in the opening shot",
                    "run_synchronously": True,
                },
            )
        ).json()
        assert rev["status"] == "awaiting_review"
        storyboard_users = [u for s, u in prompts if "SHOT RULES" in u or "storyboard" in s.lower()]
        assert any("Show the sunset sky in the opening shot" in u for u in storyboard_users)
        assert not any("documentary researcher" in s for s, _u in prompts)  # research kept

        # 3. "Facts" feedback: research, script and voice lines are redone with the correction.
        prompts.clear()
        old_lines = {d["id"] for d in (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]}
        rev2 = (
            await ac.post(
                f"/api/v1/projects/{pid}/storyboard/review",
                json={
                    "action": "revise",
                    "scope": "facts",
                    "feedback": "Rayleigh scattering is the cause, not reflection from the ocean",
                    "run_synchronously": True,
                },
            )
        ).json()
        assert rev2["status"] == "awaiting_review"
        research_user = next(u for s, u in prompts if "documentary researcher" in s)
        assert "CREATOR REVIEW FEEDBACK" in research_user
        assert "Rayleigh scattering is the cause" in research_user
        assert "Show the sunset sky" in research_user  # earlier notes are kept
        new_lines = {d["id"] for d in (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]}
        assert new_lines and not (new_lines & old_lines)
        project = (await ac.get(f"/api/v1/projects/{pid}")).json()
        assert len(project["review_notes"]) == 2

        # 4. Approval resumes production to the finished video.
        done = (
            await ac.post(
                f"/api/v1/projects/{pid}/storyboard/review",
                json={"action": "approve", "run_synchronously": True},
            )
        ).json()
        assert done["status"] == "completed", done.get("error_message")
        assert done["export_id"]
        sb_doc = await db.collection("storyboards").find_one({"project_id": pid})
        assert sb_doc["human_approved_at"] is not None


async def test_review_is_refused_without_a_shot_plan(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        pid = (await ac.post("/api/v1/projects", json={"topic": "Cats"})).json()["id"]
        res = await ac.post(f"/api/v1/projects/{pid}/storyboard/review", json={"action": "approve"})
        assert res.status_code in (409, 422)
        assert res.json()["error"]["code"] == "STORYBOARD_MISSING"
