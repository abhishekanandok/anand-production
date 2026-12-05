"""Video templates, vendored motion skills, built-in styles and Studio Memory feedback."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.services.builtin_skills import BUILTIN_CREATIVE_SKILLS, seed_builtin_skills
from app.services.motion_skills import all_skills, craft_brief
from app.services.style_context import (
    ProjectStyle,
    ensure_visual_prompt,
    load_project_style,
    pick_scene_transition,
)
from app.services.video_templates import TEMPLATES
from tests.conftest import InMemoryMongoBackend
from tests.integration.test_autopilot_long_prompt_api import _autopilot_settings


def test_vendored_motion_skills_load_as_condensed_craft() -> None:
    skills = all_skills()
    assert len(skills) >= 30
    kt = skills["kinetic-typography-skills/kinetic-typography"]
    assert kt.name == "kinetic-typography"
    assert "```" not in kt.craft  # code samples stripped
    assert "Deliver & verify" not in kt.craft  # agent tooling steps stripped
    brief = craft_brief(["tiktok-video-skills/short-form-video", "nope/missing"], budget_chars=3000)
    assert brief.startswith("### Craft skill: short-form-video")
    assert len(brief) < 3400


def test_every_template_references_real_skills_and_styles() -> None:
    builtin_ids = {s["id"] for s in BUILTIN_CREATIVE_SKILLS}
    skills = all_skills()
    for tpl in TEMPLATES:
        assert tpl.engine in {"ai_video", "hybrid", "motion_graphics"}
        assert tpl.craft_skill_ids and all(sid in skills for sid in tpl.craft_skill_ids), tpl.id
        assert tpl.style_skill_id is None or tpl.style_skill_id in builtin_ids, tpl.id
        if tpl.engine != "ai_video":
            assert tpl.motion_graphics_kinds, tpl.id
            assert "Craft skill" in tpl.motion_graphics_craft()


async def test_project_from_template_carries_style_engine_and_craft(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    await seed_builtin_skills(db)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        listed = (await ac.get("/api/v1/video-templates")).json()
        assert {t["id"] for t in listed} >= {"data-story", "talking-cartoon-story", "text-message-story"}
        assert (await ac.get("/api/v1/video-templates/nope")).status_code == 404

        data = (
            await ac.post("/api/v1/projects", json={"topic": "UPI growth", "template_id": "data-story"})
        ).json()
        assert data["template_id"] == "data-story"
        assert data["style_skill_ids"] == ["builtin-style-data-story"]

        chat = (
            await ac.post(
                "/api/v1/projects", json={"topic": "Wrong number", "template_id": "text-message-story"}
            )
        ).json()
        assert chat["production_mode"] == "motion_graphics"

        bad = await ac.post("/api/v1/projects", json={"topic": "x y", "template_id": "nope"})
        assert bad.status_code == 404

        # The reference-video upload/analysis API is gone.
        assert (await ac.get("/api/v1/references")).status_code == 404

        doc = await db.collection("projects").find_one({"id": data["id"]})
        style = await load_project_style(db, doc)
        assert style.engine == "hybrid"
        assert style.wants_motion_graphics("data_visualization") is True
        assert style.wants_motion_graphics("ai_video") is False
        brief = style.storyboard_brief()
        assert "VIDEO TEMPLATE: Data Story" in brief
        assert "Craft skill: chart-animation" in brief
        assert "ENGINE: hybrid" in brief
        assert "Craft skill" in style.script_brief()

        # Creator feedback still teaches the template's style.
        fb = await ac.post(
            f"/api/v1/projects/{data['id']}/creative-feedback",
            json={"rating": 5, "what_worked": "The bar chart race was great."},
        )
        assert fb.json()["updated_skill_ids"] == ["builtin-style-data-story"]


def test_scene_prompt_and_transition_safety_nets() -> None:
    assert ensure_visual_prompt({"visual_prompt": "", "visual_description": "A lab at night"})
    assert "lighting: neon" in ensure_visual_prompt(
        {"visual_description": "Street", "lighting": "neon"}
    )
    assert ensure_visual_prompt({}) != ""
    assert pick_scene_transition("Whip Pan", [], 0) == "whip_pan"
    assert pick_scene_transition("star wipe", ["dissolve", "cut"], 1) == "cut"
    assert pick_scene_transition("unknown", [], 0) == "crossfade"
    assert ProjectStyle().image_style_suffix() == ""


async def test_builtin_style_skills_seed_and_refresh_preserve_learning() -> None:
    db = InMemoryMongoBackend(available=True)
    assert await seed_builtin_skills(db) == len(BUILTIN_CREATIVE_SKILLS)
    col = db.collection("creative_skills")
    master = await col.find_one({"id": "builtin-style-object-documentary"})
    assert master["skill_kind"] == "master_style"
    assert master["grade_preset"] == "warm_documentary"

    # Simulate learned state + an older revision, then re-seed: content refreshes, memory stays.
    await col.update_one(
        {"id": master["id"]},
        {
            "$set": {
                "builtin_revision": 0,
                "learned_lessons": ["Keep hooks under 2s"],
                "usage_count": 3,
            }
        },
    )
    assert await seed_builtin_skills(db) == 0
    refreshed = await col.find_one({"id": master["id"]})
    assert refreshed["builtin_revision"] == 1
    assert refreshed["learned_lessons"] == ["Keep hooks under 2s"]
    assert refreshed["usage_count"] == 3
    assert refreshed["version"] == 2


def test_ai_video_scene_selection_modes() -> None:
    from app.services.autopilot_service import _wants_ai_video

    assert _wants_ai_video("off", "ai_video", 1) is False
    assert _wants_ai_video("ai_video_scenes", "ai_video", 4) is True
    assert _wants_ai_video("ai_video_scenes", "ai_image", 1) is False
    assert _wants_ai_video("hero_scenes", "ai_image", 1) is True
    assert _wants_ai_video("hero_scenes", "ai_image", 2) is False
    assert _wants_ai_video("all_image_scenes", "ai_image", 7) is True
    assert _wants_ai_video("all_image_scenes", "meme_reaction", 2) is False


def test_music_offset_puts_cuts_on_beats() -> None:
    from app.services.music_analysis import BeatGrid, choose_offset

    beats = [0.3 + 0.6 * i for i in range(60)]  # 100 BPM, first beat at 0.3 s
    grid = BeatGrid(tempo_bpm=100, beats=beats, downbeats=beats[::4], duration=36.0)
    cuts = [0.0, 2.4, 4.8, 7.2]  # every 4 beats
    grid = choose_offset(grid, cuts)
    # Starting the score 0.3 s in moves a beat onto every cut.
    assert abs(grid.offset - 0.3) < 0.02 or abs((grid.offset - 0.3) % 0.6) < 0.02
    assert grid.alignment == 1.0
    frames = grid.shot_beat_frames(2.4, 2.4, 30, 20.0)
    assert frames[0] == 0 and frames[1] == 18  # beats every 0.6 s = 18 frames


def test_generated_scene_validator_blocks_unsafe_code() -> None:
    from app.services.remotion_scene_writer import validate_scene_source

    good = (
        'import React from "react";\n'
        'import { AbsoluteFill, useCurrentFrame } from "remotion";\n'
        "export const GeneratedScene: React.FC = () => { useCurrentFrame(); return <AbsoluteFill />; };"
    )
    assert validate_scene_source(good) is None
    assert "Only imports" in validate_scene_source(good.replace('"react"', '"fs"'))
    assert "Forbidden" in validate_scene_source(good + "\nconst x = Math.random();")
    assert "Forbidden" in validate_scene_source(good + "\nfetch('http://x');")
    assert "export" in validate_scene_source(good.replace("GeneratedScene", "Other"))


async def test_slapstick_chase_template_drives_story_casting_dialogue_and_score(
    tmp_path: Path,
) -> None:
    """Cat-and-mouse style slapstick: studio craft skills, sparse words, gag pauses, lively score."""
    from app.providers.executor import ProviderExecutor
    from app.services.production_engine import music_prompt_for
    from app.services.video_templates import find_template

    tpl = find_template("slapstick-chase-cartoon")
    assert tpl is not None and tpl.style_skill_id == "builtin-style-slapstick-chase"
    craft = tpl.craft(budget_chars=13000)
    # Both studio-authored skills fit whole in the script budget (fair-share allocation).
    assert "Rule of three" in craft and "Family-safe comedy" in craft
    assert "three-stage gag beat" in craft
    assert "Craft skill: slapstick-chase-story" in craft

    db = InMemoryMongoBackend(available=True)
    await seed_builtin_skills(db)
    app = create_app(settings=_autopilot_settings(tmp_path), db_backend=db)

    prompts: list[tuple[str, str]] = []

    class _Recording(ProviderExecutor):
        async def execute_structured(self, **kw):  # type: ignore[override]
            prompts.append((kw["system_prompt"], kw["user_prompt"]))
            return await super().execute_structured(**kw)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        app.state.provider_executor = _Recording(app.state.settings, app.state.provider_registry)
        listed = {t["id"]: t for t in (await ac.get("/api/v1/video-templates")).json()}
        assert {s["name"] for s in listed["slapstick-chase-cartoon"]["craft_skills"]} == {
            "slapstick-chase-story",
            "cartoon-comic-timing",
        }

        pid = (
            await ac.post(
                "/api/v1/projects",
                json={
                    "topic": "Why is ice slippery?",
                    "template_id": "slapstick-chase-cartoon",
                    "target_duration_seconds": 60,
                    "language": "English",
                },
            )
        ).json()["id"]
        await ac.post(f"/api/v1/projects/{pid}/research", json={})
        await ac.post(f"/api/v1/projects/{pid}/research/approve")
        assert (await ac.post(f"/api/v1/projects/{pid}/script", json={})).status_code == 200
        script_user = next(u for s, u in prompts if "scriptwriter" in s)
        # 60 s narrated would be ~140 words; slapstick keeps ~30% for gags to breathe.
        assert "about 42 spoken words" in script_user
        assert "VIDEO TEMPLATE: Slapstick Chase Cartoon" in script_user

        await ac.post(f"/api/v1/projects/{pid}/dialogues/from-script", json={})
        casting = [u for s, u in prompts if "casting director" in s]
        dialogue = [s for s, _u in prompts if "Split the script" in s]
        assert casting and "HUNTER" in casting[-1] and "TRICKSTER" in casting[-1]
        assert dialogue and "SLAPSTICK TIMING" in dialogue[-1]

        doc = await db.collection("projects").find_one({"id": pid})
        style = await load_project_style(db, doc)
        assert style.speech_density == 0.3
        music = music_prompt_for(doc, style, [])
        assert "The music leads" in music and "steady tempo" not in music
