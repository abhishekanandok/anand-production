"""Creator-written scripts are used word for word; phone numbers and on-screen text are locked."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.providers.base import ProviderCallResult
from app.providers.executor import ProviderExecutor
from app.schemas.render import SubtitleConfig
from app.services.captions import build_title_overlays, render_karaoke_ass
from app.services.creator_script import (
    enforce_numbers,
    extract_creator_script,
    filter_screen_text,
    locked_numbers,
)
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import _autopilot_settings

# A made-up shop (not a real business): the same shape as a real creator brief.
BRIEF = """# VIDEO MASTER PROMPT – GUPTA HARDWARE, RAMPUR
Create a cinematic advertisement for GUPTA HARDWARE, RAMPUR, a hardware shop serving Sonpur village.

## Scene 1 – Hook (0–5 seconds)
Aerial drone shot of a Bihar village and a house being built.
Bhojpuri voiceover:
"रुकऽ! घर बनवावे के सोचतानी? तऽ पहिले ई बात जान लीं!"
On-screen text:
"घर बनावत बानी?"

## Scene 2 – Call to action (5–12 seconds)
The shop front at golden hour.
Bhojpuri voiceover:
"आज ही फोन करीं – 9123456780!"
On-screen text:
- CALL NOW: 9123456780
- भरोसेमंद सेवा

## Important Restrictions
- Do not change the phone number or shop name.
"""


def _result(payload: dict[str, Any]) -> ProviderCallResult:
    return ProviderCallResult(
        provider="mock",
        model="mock-model-v1",
        parsed_json=payload,
        content_text="",
        input_units=1,
        output_units=1,
        estimated_cost_usd=0.0,
    )


class _ExtractingExecutor:
    """Returns an extraction with typical model drift: a changed digit, a 'tidied' line and an
    invented claim. Verification must restore the brief's exact text and drop the claim."""

    async def execute_structured(self, **kw: Any) -> ProviderCallResult:
        return _result(
            {
                "has_script": True,
                "voice_direction": "Confident male Bhojpuri voice",
                "scenes": [
                    {
                        "title": "Hook",
                        "visual_direction": "Aerial drone shot of a Bihar village",
                        "voiceover_lines": [
                            "रुकऽ! घर बनवावे के सोचतानी? तऽ पहिले ई बात जान लीं!",
                            "सबसे सस्ता दाम, 50% छूट!",  # invented: not in the brief
                        ],
                        "on_screen_text": ["घर बनावत बानी?", "WHITE HYDRAULIC TRUCKS"],
                    },
                    {
                        "title": "Call",
                        "visual_direction": "The shop front",
                        "voiceover_lines": ["आज ही फोन करीं – 9123456780!"],
                        "on_screen_text": ["CALL NOW: 9123456780", "भरोसेमंद सेवा"],
                    },
                ],
                "final_screen_text": [],
            }
        )


async def test_extraction_keeps_only_what_the_creator_wrote() -> None:
    project = {"topic": "Gupta Hardware", "additional_instructions": BRIEF}
    creator = await extract_creator_script(_ExtractingExecutor(), project)
    assert creator is not None
    hook, call = creator["scenes"]
    assert hook["voiceover_lines"] == ["रुकऽ! घर बनवावे के सोचतानी? तऽ पहिले ई बात जान लीं!"]
    assert hook["on_screen_text"] == ["घर बनावत बानी?"]  # invented truck claim dropped
    assert call["voiceover_lines"] == ["आज ही फोन करीं – 9123456780!"]
    assert creator["locked_numbers"] == ["9123456780"]
    assert creator["voice_direction"] == "Confident male Bhojpuri voice"


def test_numbers_and_screen_text_are_locked() -> None:
    locked = locked_numbers(BRIEF)
    assert locked == ["9123456780"]
    assert enforce_numbers("Call 9123456870 today", locked) == "Call 9123456780 today"
    assert enforce_numbers("Call 91234 56780", locked) == "Call 91234 56780"  # same digits
    creator = {
        "scenes": [{"on_screen_text": ["CALL NOW: 9123456780", "भरोसेमंद सेवा"]}],
        "final_screen_text": [],
    }
    assert (
        filter_screen_text("CALL NOW: 9123456780\nWHITE HYDRAULIC TRUCKS", creator, locked)
        == "CALL NOW: 9123456780"
    )
    # Without a creator script only numbers are repaired.
    assert filter_screen_text("Call: 9123456700", None, locked) == "Call: 9123456780"


def test_on_screen_text_is_burned_as_exact_title_boxes() -> None:
    scenes = [
        {"order_index": 0, "start_seconds": 0.0, "duration_seconds": 3.0, "on_screen_text": "घर बनावत बानी?"},
        {"order_index": 1, "start_seconds": 3.0, "duration_seconds": 2.0, "on_screen_text": "CALL NOW: 9123456780\n📞 भरोसेमंद सेवा"},
        {"order_index": 2, "start_seconds": 5.0, "duration_seconds": 2.0, "on_screen_text": "CALL NOW: 9123456780\n📞 भरोसेमंद सेवा"},
        {"order_index": 3, "start_seconds": 7.0, "duration_seconds": 1.0, "on_screen_text": ""},
    ]
    titles = build_title_overlays(scenes)
    assert [t["text"] for t in titles] == ["घर बनावत बानी?", "CALL NOW: 9123456780\nभरोसेमंद सेवा"]
    assert titles[1]["start"] == 3.0 and titles[1]["end"] == 7.0  # split shot merged
    ass = render_karaoke_ass([], SubtitleConfig(), 1080, 1920, titles=titles)
    events = [line for line in ass.splitlines() if line.startswith("Dialogue: 1")]
    assert len(events) == 2
    assert "CALL NOW: 9123456780{\\r}\\Nभरोसेमंद सेवा" in events[1]
    style = next(line for line in ass.splitlines() if line.startswith("Style: Title"))
    assert style.split(",")[15] == "3"  # opaque box behind the text


async def test_gemini_tts_receives_only_the_line_never_an_instruction() -> None:
    """Regression: an accent instruction prefix was read ALOUD before every Bhojpuri line."""
    from types import SimpleNamespace

    from app.providers.voice.base import VoiceSettings
    from app.providers.voice.gemini_tts_adapter import GeminiVoiceAdapter

    sent: list[Any] = []

    class _Models:
        async def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
            sent.append(contents)
            pcm = b"\x00\x00" * 24000  # 1 s of silence, 24 kHz mono
            part = SimpleNamespace(
                inline_data=SimpleNamespace(data=pcm, mime_type="audio/L16;rate=24000")
            )
            return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    adapter = GeminiVoiceAdapter.__new__(GeminiVoiceAdapter)
    adapter._api_key = "k"
    adapter._client = SimpleNamespace(aio=SimpleNamespace(models=_Models()))
    line = "तऽ अब चिंता छोड़ दीं!"
    res = await adapter.synthesize(
        text=line,
        voice_id="Fenrir",
        language="Bhojpuri",
        emotion="neutral",
        settings=VoiceSettings(),
        model="gemini-tts",
    )
    assert sent == [line]
    assert res.duration_seconds == 1.0


def test_implausibly_long_voice_clips_are_detected() -> None:
    from app.services.character_dialogue_service import max_plausible_seconds, speakable_text

    line = speakable_text("तऽ अब चिंता छोड़ दीं!")  # 4 words
    assert max_plausible_seconds(line) < 6.0
    assert 11.45 > max_plausible_seconds(line)  # the broken clip (instruction read aloud)
    long_line = speakable_text("फोन करीं – 7485022641!")  # digits are spoken one by one
    assert max_plausible_seconds(long_line) > 8.0


async def test_creator_script_flows_verbatim_into_script_and_voice_lines(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    extractor = _ExtractingExecutor()

    class _Exec(ProviderExecutor):
        async def execute_structured(self, **kw):  # type: ignore[override]
            if kw["response_schema"].__name__ == "AICreatorScript":
                return await extractor.execute_structured(**kw)
            return await super().execute_structured(**kw)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        app.state.provider_executor = _Exec(app.state.settings, app.state.provider_registry)
        pid = (
            await ac.post(
                "/api/v1/projects",
                json={
                    "topic": "Gupta Hardware ad",
                    "language": "Bhojpuri",
                    "additional_instructions": BRIEF,
                },
            )
        ).json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        script = (await ac.post(f"/api/v1/projects/{pid}/script", json={})).json()
        assert script["provider"] == "creator"
        assert [s["narration_text"] for s in script["sections"]] == [
            "रुकऽ! घर बनवावे के सोचतानी? तऽ पहिले ई बात जान लीं!",
            "आज ही फोन करीं – 9123456780!",
        ]
        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        lines = (await ac.get(f"/api/v1/projects/{pid}/dialogues")).json()["items"]
        assert [d["text"] for d in lines] == [
            "रुकऽ! घर बनवावे के सोचतानी? तऽ पहिले ई बात जान लीं!",
            "आज ही फोन करीं – 9123456780!",
        ]
