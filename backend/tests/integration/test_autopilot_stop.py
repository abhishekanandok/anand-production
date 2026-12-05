"""Stop button: cancel a running production, keep finished work, resume where it stopped."""

from __future__ import annotations

import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.providers.executor import ProviderExecutor
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import (
    _autopilot_settings,
    _FakeAutopilotFFmpeg,
)


async def test_stop_cancels_the_running_production_and_resume_finishes_it(tmp_path: Path) -> None:
    settings = _autopilot_settings(tmp_path)
    settings.music_provider = "mock"
    settings.music_model = "mock-music-v1"
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=settings, db_backend=db)
    app.state.ffmpeg_engine = _FakeAutopilotFFmpeg()

    reached_script = asyncio.Event()
    hold = {"script": True}

    class _Blocking(ProviderExecutor):
        async def execute_structured(self, **kw):  # type: ignore[override]
            if hold["script"] and "scriptwriter" in kw["system_prompt"]:
                reached_script.set()
                await asyncio.Event().wait()  # hangs until the task is cancelled
            return await super().execute_structured(**kw)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        app.state.provider_executor = _Blocking(settings, app.state.provider_registry)
        pid = (
            await ac.post("/api/v1/projects", json={"topic": "Why is the sky blue?"})
        ).json()["id"]

        started = (
            await ac.post(
                f"/api/v1/projects/{pid}/autopilot", json={"youtube_trend_strategy": False}
            )
        ).json()
        assert started["status"] == "running"
        await asyncio.wait_for(reached_script.wait(), timeout=10)

        stopped = (await ac.post(f"/api/v1/projects/{pid}/autopilot/stop")).json()
        assert stopped["status"] == "stopped"
        assert stopped["current_step"] == "script"
        assert "research" in stopped["completed_steps"]  # finished work is kept
        assert "Stopped by you" in stopped["detail"]
        # It stays stopped (not reported as an interrupted/failed worker).
        again = (await ac.get(f"/api/v1/projects/{pid}/autopilot")).json()
        assert again["status"] == "stopped"

        # Stopping an idle project is harmless.
        assert (await ac.post(f"/api/v1/projects/{pid}/autopilot/stop")).status_code == 200

        # Resume continues from the script and finishes the video.
        hold["script"] = False
        done = (
            await ac.post(
                f"/api/v1/projects/{pid}/autopilot",
                json={"youtube_trend_strategy": False, "run_synchronously": True},
            )
        ).json()
        assert done["status"] == "completed", done.get("error_message")
        assert done["export_id"]
