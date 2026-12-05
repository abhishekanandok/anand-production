"""Real current date in every prompt, and live internet knowledge (news/papers/memes)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.clock import date_context_line, is_time_sensitive, set_today
from app.main import create_app
from app.providers.base import ProviderCallResult
from app.providers.executor import ProviderExecutor
from app.schemas.render import SubtitleConfig
from app.services.captions import build_source_cards, render_karaoke_ass
from app.services.web_knowledge import clean_items, knowledge_block, source_card_text
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import _autopilot_settings

TODAY = date(2026, 12, 5)


@pytest.fixture(autouse=True)
def _pinned_today() -> Iterator[None]:
    set_today(TODAY)
    yield
    set_today(None)


def test_time_sensitive_briefs_are_detected() -> None:
    assert is_time_sensitive("Today's Trump headline and the market crash")
    assert is_time_sensitive("aaj ki taaza khabar")
    assert is_time_sensitive("स्वास्थ्य: आज के नए नियम")
    assert is_time_sensitive("Best phones of 2026")
    assert not is_time_sensitive("The history of the Mughal empire")
    assert not is_time_sensitive("Why is the sky blue?")
    line = date_context_line()
    assert "Saturday, 5 December 2026" in line and "current year is 2026" in line


async def test_every_model_call_is_told_the_real_date(tmp_path: Path) -> None:
    seen: list[str] = []

    class _Adapter:
        provider_name = "mock"

        async def generate_structured(self, *, system_prompt: str, **_: object):  # type: ignore[no-untyped-def]
            seen.append(system_prompt)
            return ProviderCallResult(
                content_text="{}", parsed_json={}, provider="mock", model="m"
            )

    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=InMemoryMongoBackend())
    executor = ProviderExecutor(
        app.state.settings, app.state.provider_registry, adapter_factory=lambda _p: _Adapter()
    )

    class _Out(BaseModel):
        pass

    from app.schemas.common import TaskType

    await executor.execute_structured(
        task_type=TaskType.TEXT,
        system_prompt="Write a health video script.",
        user_prompt="New rules this year",
        response_schema=_Out,
    )
    assert seen and seen[0].startswith("Write a health video script.")
    assert "current year is 2026" in seen[0]


def test_findings_are_date_checked_and_must_come_from_the_search() -> None:
    grounding = [{"url": "https://vertexaisearch.cloud.google.com/r/1", "title": "reuters.com"}]
    raw = [
        {"kind": "news", "title": "Stocks slide", "publisher": "Reuters",
         "published": "2026-12-04", "url": "https://www.reuters.com/markets/x", "summary": "-3%"},
        {"kind": "news", "title": "Invented source", "published": "2026-12-04",
         "url": "https://made-up-news.test/a", "summary": "?"},
        {"kind": "news", "title": "Old crash", "publisher": "Reuters",
         "published": "2020-03-16", "url": "https://reuters.com/old", "summary": "covid"},
        {"kind": "news", "title": "From the future", "publisher": "Reuters",
         "published": "2027-06-01", "url": "https://reuters.com/f", "summary": "?"},
        {"kind": "news", "title": "No link", "summary": "?"},
        {"kind": "meme", "title": "Portfolio 'this is fine' jokes", "summary": "calm chaos"},
    ]
    items = clean_items(raw, grounding, time_sensitive=True)
    by_title = {k["title"]: k for k in items}
    assert set(by_title) == {"Stocks slide", "Old crash", "Portfolio 'this is fine' jokes"}
    assert by_title["Stocks slide"]["verified"] and not by_title["Stocks slide"]["stale"]
    assert by_title["Old crash"]["stale"] is True
    assert items[0]["title"] == "Stocks slide" and items[0]["id"] == "K1"
    assert source_card_text(items[0]) == "Source: Reuters · 4 Dec 2026"

    block = knowledge_block({"web_knowledge": items, "web_knowledge_date": "2026-12-05"})
    assert "Stocks slide" in block and "Old crash" not in block  # stale is never "today"
    assert "never a generated likeness of a real person" in block
    assert "never copy meme images" in block


def test_source_cards_are_burned_above_the_captions() -> None:
    scenes = [
        {"order_index": 0, "start_seconds": 0.0, "duration_seconds": 3.0,
         "source_card": "Source: Reuters · 4 Dec 2026"},
        {"order_index": 1, "start_seconds": 3.0, "duration_seconds": 2.0,
         "source_card": "Source: Reuters · 4 Dec 2026"},
        {"order_index": 2, "start_seconds": 5.0, "duration_seconds": 2.0, "source_card": ""},
    ]
    cards = build_source_cards(scenes)
    assert cards == [{"text": "Source: Reuters · 4 Dec 2026", "start": 0.0, "end": 5.0}]
    ass = render_karaoke_ass([], SubtitleConfig(), 1080, 1920, sources=cards)
    assert "Style: Source," in ass and ",Source,,0,0,0,," in ass
    assert "Source: Reuters · 4 Dec 2026" in ass


async def test_live_web_knowledge_reaches_research_and_storyboard(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    prompts: list[tuple[str, str]] = []

    class _Recording(ProviderExecutor):
        async def execute_structured(self, **kw):  # type: ignore[override]
            prompts.append((kw["system_prompt"], kw["user_prompt"]))
            res = await super().execute_structured(**kw)
            if kw["response_schema"].__name__ == "AIStoryboardOutput" and res.parsed_json:
                res.parsed_json["scenes"][0]["source_ref"] = "K1"  # the planner cites K1
            return res

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        app.state.provider_executor = _Recording(app.state.settings, app.state.provider_registry)
        pid = (
            await ac.post(
                "/api/v1/projects",
                json={"topic": "Today's Trump headline and the stock market crash"},
            )
        ).json()["id"]
        before = (await ac.get(f"/api/v1/projects/{pid}/web-knowledge")).json()
        assert before["mode"] == "auto" and before["wanted"] is True and before["items"] == []
        assert before["today"] == "2026-12-05"

        live = (await ac.post(f"/api/v1/projects/{pid}/web-knowledge")).json()
        titles = [k["title"] for k in live["items"]]
        assert "A made-up report from next year" not in titles  # impossible date dropped
        old = next(k for k in live["items"] if k["title"] == "An old story from years ago")
        assert old["stale"] is True
        assert live["gathered_on"] == "2026-12-05"
        search_system = next(s for s, _ in prompts if "newsroom researcher" in s)
        assert "Saturday, 5 December 2026" in search_system

        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        research_user = next(u for s, u in prompts if "documentary researcher" in s)
        assert "TIME-SENSITIVE TOPIC" in research_user and "LIVE WEB KNOWLEDGE" in research_user
        assert "Stocks slide after surprise tariff announcement" in research_user
        assert "An old story from years ago" not in research_user

        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        await ac.post(f"/api/v1/projects/{pid}/script", json={})
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        sb = await ac.post(f"/api/v1/projects/{pid}/storyboard", json={})
        assert sb.status_code in (200, 201), sb.text
        scenes = sorted(sb.json()["scenes"], key=lambda s: s["order_index"])
        k1 = next(k for k in live["items"] if k["id"] == "K1")
        assert scenes[0]["source_card"] == source_card_text(k1)
        assert scenes[0]["source_url"] == k1["url"]
        assert all(s["source_card"] == "" for s in scenes[1:] if s["id"] != scenes[0]["id"])

        # Off means off.
        await ac.put(f"/api/v1/projects/{pid}", json={"live_web": "off"})
        assert (await ac.get(f"/api/v1/projects/{pid}/web-knowledge")).json()["wanted"] is False
