"""Lip-sync word timing, word-highlight captions and the attention sound-effects plan."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.schemas.render import SubtitleConfig
from app.services.captions import build_caption_chunks, render_karaoke_ass
from app.services.motion_prompt import build_motion_prompt, lip_sync_cue
from app.services.sound_effects import LIBRARY, plan_sound_effects, sound_for
from app.services.style_context import ProjectStyle
from app.services.timeline import build_shot_timeline
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import _autopilot_settings

LINES = [
    {
        "id": "d1",
        "order_index": 0,
        "speaker_key": "kittu",
        "speaker_name": "Kittu",
        "text": "Meow! Dekho mera kamaal!",
        "duration_seconds": 2.0,
        "pause_after_ms": 500,
        "word_timings": [
            {"word": "Meow!", "start": 0.0, "end": 0.4},
            {"word": "Dekho", "start": 0.6, "end": 1.0},
            {"word": "mera", "start": 1.05, "end": 1.4},
            {"word": "kamaal!", "start": 1.45, "end": 2.0},
        ],
    },
    {
        "id": "d2",
        "order_index": 1,
        "speaker_key": "chiku",
        "speaker_name": "Chiku",
        "text": "Nice try.",
        "duration_seconds": 1.0,
        "pause_after_ms": 300,
        "word_timings": [
            {"word": "Nice", "start": 0.1, "end": 0.4},
            {"word": "try.", "start": 0.45, "end": 0.9},
        ],
    },
]


def test_timeline_records_word_times_and_the_clip_prompt_uses_them() -> None:
    scenes = [
        {"id": "s1", "title": "Jump", "dialogue_ids": ["d1"], "visual_description": "A kitchen"},
        {"id": "s2", "title": "Reply", "dialogue_ids": ["d2"], "visual_description": "A shelf"},
    ]
    shots = build_shot_timeline(scenes, LINES, on_camera_keys={"kittu", "chiku"})
    reply = shots[1]
    line = reply["spoken_lines"][0]
    # d2 starts at 2.5 s on the voice track and its shot starts there too: times are shot-local.
    assert reply["start_seconds"] == 2.5
    assert line["start"] == 0.1 and line["end"] == 0.9
    assert line["words"] == [{"w": "Nice", "t": 0.1, "e": 0.4}, {"w": "try.", "t": 0.45, "e": 0.9}]

    cue = lip_sync_cue(line)
    assert "mouth is closed until 0.1s" in cue
    assert "Nice@0.1s, try.@0.5s" in cue or "Nice@0.1s, try.@0.4s" in cue

    prompt = build_motion_prompt(reply, ProjectStyle(), {"chiku": {"name": "Chiku"}})
    assert "LIP-SYNC TIMING" in prompt
    assert 'saying: "Nice try."' in prompt


def test_captions_chunk_words_and_highlight_the_spoken_word_in_yellow() -> None:
    chunks = build_caption_chunks(LINES, max_words=3)
    # "Meow!" ends a chunk (punctuation); the rest of line 1 fits one chunk; line 2 is one chunk.
    assert [c.text for c in chunks] == ["Meow!", "Dekho mera kamaal!", "Nice try."]
    # Line 2 starts after line 1 + its pause (2.0 + 0.5) + its own first-word offset.
    assert chunks[2].words[0].start == 2.6
    assert chunks[0].end <= chunks[1].start

    ass = render_karaoke_ass(chunks, SubtitleConfig(highlight_color="#FFE600"), 1080, 1920)
    events = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(events) == 6  # one per spoken word
    second = events[2]  # "mera" is being spoken
    assert r"Dekho {\c&H0000E6FF&\fscx112\fscy112}mera{\r} kamaal!" in second
    assert "PlayResY: 1920" in ass


def test_sound_effects_plan_hits_hook_transitions_shot_cues_and_outro() -> None:
    scenes = [
        {"id": "a", "order_index": 0, "title": "Open", "start_seconds": 0.0, "duration_seconds": 3.0},
        {
            "id": "b",
            "order_index": 1,
            "title": "Chase",
            "start_seconds": 3.0,
            "duration_seconds": 4.0,
            "transition": "whip_pan",
            "sound_effects": ["cartoon bonk on the head", "unknown noise"],
        },
        {
            "id": "c",
            "order_index": 2,
            "title": "Idea",
            "start_seconds": 7.0,
            "duration_seconds": 3.0,
            "sound_effects": ["Boing"],
        },
    ]
    cues = plan_sound_effects(scenes)
    by_sound = {c["sound"]: c for c in reversed(cues)}  # earliest cue per sound
    assert cues[0] == {**cues[0], "sound": "impact", "at": 0.0}  # hook hit
    assert by_sound["whoosh"]["at"] == 2.75  # just before the whip pan
    assert any(c["sound"] == "impact" and c["at"] > 3 for c in cues)  # "bonk" from the shot plan
    assert "boing" in by_sound
    assert by_sound["ding"]["at"] == 9.0  # outro
    ats = [c["at"] for c in cues]
    assert all(b - a >= 0.6 for a, b in zip(ats, ats[1:], strict=False))
    assert sound_for("Slide whistle") == "slide_whistle" and sound_for("violin") is None
    assert len(LIBRARY) >= 10


async def test_editor_endpoints_expose_captions_and_sfx(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        pid = (await ac.post("/api/v1/projects", json={"topic": "Cats"})).json()["id"]
        for d in LINES:
            await db.collection("dialogues").insert_one({**d, "project_id": pid})
        await db.collection("scenes").insert_one(
            {
                "id": "s1",
                "project_id": pid,
                "order_index": 0,
                "title": "Open",
                "start_seconds": 0.0,
                "duration_seconds": 4.0,
                "sound_effects": ["pop"],
            }
        )

        caps = (await ac.get(f"/api/v1/projects/{pid}/captions")).json()
        assert caps["burned_in_by_default"] is True
        assert caps["chunks"][1]["text"] == "Dekho mera kamaal!"
        assert caps["chunks"][1]["words"][0] == {"word": "Dekho", "start": 0.6, "end": 1.0}

        sfx = (await ac.get(f"/api/v1/projects/{pid}/sound-effects")).json()
        assert [c["sound"] for c in sfx["cues"]][:2] == ["impact", "pop"]
        assert {s["sound"] for s in sfx["library"]} >= {"whoosh", "boing", "ding"}

        wav = await ac.get("/api/v1/sound-effects/boing")
        assert wav.status_code == 200 and wav.headers["content-type"] == "audio/wav"
        assert (await ac.get("/api/v1/sound-effects/nope")).status_code == 404


def test_captions_respect_safe_zones_and_use_a_font_that_covers_the_script() -> None:
    """Delivery rules adopted from kajisho5/ffmpeg-skill (MIT)."""
    import sys

    hindi = [
        {
            "text": "देखो मेरा कमाल!",
            "duration_seconds": 2.0,
            "pause_after_ms": 300,
            "speaker_key": "k",
            "word_timings": [
                {"word": "देखो", "start": 0.0, "end": 0.5},
                {"word": "मेरा", "start": 0.6, "end": 1.0},
                {"word": "कमाल!", "start": 1.1, "end": 2.0},
            ],
        }
    ]
    cfg = SubtitleConfig(font_name="Arial Black")
    style = next(
        line
        for line in render_karaoke_ass(build_caption_chunks(hindi), cfg, 1080, 1920).splitlines()
        if line.startswith("Style:")
    )
    fields = style.split(",")
    expected = "Nirmala UI" if sys.platform == "win32" else "Noto Sans Devanagari"
    assert fields[1] == expected  # Arial Black has no Devanagari glyphs
    assert fields[13] == "0"  # letter spacing 0 keeps Devanagari shaping intact
    # Margins L/R/V: 6 % left, 17 % right (like/share column), above the bottom 22 % band.
    assert fields[19:22] == ["65", "184", "461"]

    latin = render_karaoke_ass(build_caption_chunks(LINES), cfg, 1920, 1080)
    feed_style = next(line for line in latin.splitlines() if line.startswith("Style:")).split(",")
    assert feed_style[1] == "Arial Black"
    assert feed_style[19:21] == ["96", "96"]  # 5 % title-safe on 16:9


def test_ebur128_summary_parsing_for_the_loudness_qa_check() -> None:
    from app.providers.ffmpeg.renderer import parse_ebur128_summary

    stderr = (
        "[Parsed_ebur128_0 @ 000] t: 5.9  M: -14.2 S: -14.0 I: -13.9 LUFS\n"
        "[Parsed_ebur128_0 @ 000] Summary:\n\n  Integrated loudness:\n    I:         -14.1 LUFS\n"
        "    Threshold: -24.3 LUFS\n\n  Loudness range:\n    LRA:         2.1 LU\n\n"
        "  True peak:\n    Peak:       -1.3 dBFS\n"
    )
    assert parse_ebur128_summary(stderr) == (-14.1, -1.3)
    assert parse_ebur128_summary("no summary") == (None, None)
