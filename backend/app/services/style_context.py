"""Turns a project's chosen Style Skills + Studio Memory into concrete generation directives.

Every generation stage (script, storyboard, image, AI video, render finishing) reads the same
`ProjectStyle`, so a style copied from a reference video shapes the whole production, not just
one prompt. Lessons learned from earlier videos (Studio Memory) ride along with it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.exceptions import NotFoundError
from app.database import DatabaseBackend
from app.repositories.learning_repo import LearningRepository
from app.repositories.skill_repo import SkillRepository
from app.schemas.skill import GRADE_PRESETS, SUPPORTED_TRANSITIONS

logger = logging.getLogger(__name__)

MAX_STYLE_SKILLS = 3
MAX_LESSONS_IN_PROMPT = 14

_VISUAL_TYPES = frozenset(
    {
        "ai_video",
        "ai_image",
        "blender_3d",
        "remotion_motion_graphics",
        "infographic",
        "map_animation",
        "timeline_animation",
        "data_visualization",
        "ui_demo",
        "motion_graphics_2d",
        "text_animation",
        "meme_reaction",
        "character_animation",
    }
)

# Photographic scenes get the cinematic finishing pass; graphics keep their exact colours.
CINEMATIC_VISUAL_TYPES = frozenset(
    {
        "ai_image",
        "ai_video",
        "blender_3d",
        "character_animation",
        "stock_footage",
        "user_uploaded",
    }
)

_ANIMATED_KEYWORDS = (
    "cartoon",
    "animation",
    "animated",
    "anime",
    "pixar",
    "2d",
    "3d anim",
    "claymation",
    "stop-motion",
    "stop motion",
    "motion graphics",
    "illustrat",
    "chibi",
)

_TRANSITION_ALIASES: dict[str, str] = {
    "hard_cut": "cut",
    "jump_cut": "cut",
    "smash_cut": "cut",
    "match_cut": "cut",
    "fade": "crossfade",
    "cross_dissolve": "dissolve",
    "fade_to_black": "dip_to_black",
    "dip_to_white": "flash_white",
    "flash": "flash_white",
    "white_flash": "flash_white",
    "whip": "whip_pan",
    "swish_pan": "whip_pan",
    "push": "slide",
    "zoom": "zoom_in",
    "zoom_transition": "zoom_in",
    "glitch": "glitch_cut",
    "iris": "circle_reveal",
    "blur": "blur_dissolve",
}


def normalize_transition(raw: str) -> str | None:
    key = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    if key in SUPPORTED_TRANSITIONS:
        return key
    if key in _TRANSITION_ALIASES:
        return _TRANSITION_ALIASES[key]
    for alias, target in _TRANSITION_ALIASES.items():
        if alias in key:
            return target
    for name in SUPPORTED_TRANSITIONS:
        if name in key:
            return name
    return None


def pick_scene_transition(raw: Any, preferred: list[str], index: int) -> str:
    """Map a planner's transition onto one the renderer supports, honouring the style palette."""
    normalized = normalize_transition(str(raw or ""))
    if preferred:
        if normalized in preferred:
            return normalized
        return preferred[index % len(preferred)]
    return normalized or "crossfade"


def ensure_visual_prompt(scene: dict[str, Any]) -> str:
    """Never leave a scene without a visual prompt: build one from its other descriptive fields.

    A missing prompt used to abort the whole visuals stage ("Scene X is missing a visual prompt").
    """
    existing = " ".join(str(scene.get("visual_prompt") or "").split())
    if existing:
        return existing[:2000]
    parts = [
        str(scene.get("visual_description") or scene.get("title") or "").strip(),
        str(scene.get("environment") or "").strip(),
        str(scene.get("foreground_elements") or "").strip(),
        f"{scene.get('camera_angle')} shot" if scene.get("camera_angle") else "",
        f"lighting: {scene.get('lighting')}" if scene.get("lighting") else "",
    ]
    prompt = ", ".join(p for p in parts if p)
    return (prompt or "Cinematic establishing shot, rich detail, dramatic lighting")[:2000]


def _clean_list(values: Any, *, limit: int = 12, item_len: int = 300) -> list[str]:
    out: list[str] = []
    for v in values or []:
        text = " ".join(str(v or "").split())[:item_len]
        if text and text not in out:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def normalize_style_fields(data: dict[str, Any]) -> dict[str, Any]:
    """Clamp LLM-produced style fields to values the engine can actually execute."""
    out = dict(data)
    if "grade_preset" in out:
        gp = (
            str(out.get("grade_preset") or "none")
            .strip()
            .lower()
            .replace(" ", "_")
            .replace("-", "_")
        )
        out["grade_preset"] = gp if gp in GRADE_PRESETS else "none"
    if "preferred_transitions" in out:
        trans: list[str] = []
        for t in out.get("preferred_transitions") or []:
            n = normalize_transition(t)
            if n and n not in trans:
                trans.append(n)
        out["preferred_transitions"] = trans[:6]
    if "preferred_visual_types" in out:
        vts: list[str] = []
        for v in out.get("preferred_visual_types") or []:
            key = str(v or "").strip().lower()
            if key in _VISUAL_TYPES and key not in vts:
                vts.append(key)
        out["preferred_visual_types"] = vts
    if out.get("target_shot_seconds") is not None:
        try:
            out["target_shot_seconds"] = round(
                min(12.0, max(0.8, float(out["target_shot_seconds"]))), 2
            )
        except (TypeError, ValueError):
            out["target_shot_seconds"] = None
    for key in ("characters_on_camera", "characters_speak_on_camera"):
        if key in out and not isinstance(out[key], bool):
            out[key] = str(out[key]).strip().lower() in {"true", "yes", "1"}
    for key in ("animation_medium", "character_design"):
        if key in out:
            out[key] = " ".join(str(out.get(key) or "").split())[:400]
    for key in ("image_prompt_style", "negative_prompt"):
        if key in out:
            out[key] = " ".join(str(out.get(key) or "").split())[:600]
    for key in (
        "script_structure",
        "signature_moves",
        "do_rules",
        "dont_rules",
        "learned_lessons",
    ):
        if key in out and out[key] is not None:
            out[key] = _clean_list(out[key], limit=20 if key == "learned_lessons" else 12)
    return out


MOTION_GRAPHICS_VISUAL_TYPES = frozenset(
    {
        "remotion_motion_graphics",
        "infographic",
        "map_animation",
        "timeline_animation",
        "data_visualization",
        "ui_demo",
        "motion_graphics_2d",
        "text_animation",
    }
)


@dataclass
class ProjectStyle:
    """Resolved style directives for one project."""

    skills: list[dict[str, Any]] = field(default_factory=list)
    lessons: list[str] = field(default_factory=list)
    template: Any = None  # video_templates.VideoTemplate | None
    # Faceless = voice-over narration; nobody on screen talks (no lip-sync).
    faceless: bool = False

    @property
    def has_style(self) -> bool:
        return bool(self.skills) or self.template is not None

    @property
    def engine(self) -> str:
        """ai_video | hybrid | motion_graphics (no template: AI video for every shot)."""
        return str(getattr(self.template, "engine", None) or "ai_video")

    def wants_motion_graphics(self, visual_type: str) -> bool:
        if self.engine == "motion_graphics":
            return True
        return self.engine == "hybrid" and visual_type in MOTION_GRAPHICS_VISUAL_TYPES

    def template_brief(self, *, budget_chars: int) -> str:
        tpl = self.template
        if tpl is None:
            return ""
        lines = [
            f"VIDEO TEMPLATE: {tpl.name} - {tpl.description}",
            f"Shot mix: {tpl.shot_mix}",
        ]
        if tpl.motion_graphics_kinds:
            lines.append("Motion-graphics shot kinds: " + ", ".join(tpl.motion_graphics_kinds))
        craft = tpl.craft(budget_chars=budget_chars)
        if craft:
            lines.append(
                "PROFESSIONAL CRAFT GUIDE for this format (apply it; ignore tool/code details):\n"
                + craft
            )
        return "\n".join(lines)

    @property
    def speech_density(self) -> float:
        """Share of the normal spoken-word budget (template-defined; 1.0 = narrated)."""
        val = getattr(self.template, "speech_density", 1.0) if self.template else 1.0
        return min(1.0, max(0.15, float(val or 1.0)))

    @property
    def casting_brief(self) -> str:
        return str(getattr(self.template, "casting_brief", "") or "") if self.template else ""

    @property
    def dialogue_brief(self) -> str:
        return str(getattr(self.template, "dialogue_brief", "") or "") if self.template else ""

    @property
    def skill_ids(self) -> list[str]:
        return [s["id"] for s in self.skills]

    @property
    def skill_names(self) -> list[str]:
        return [str(s.get("name") or "") for s in self.skills]

    def _first(self, key: str) -> Any:
        for s in self.skills:
            val = s.get(key)
            if val not in (None, "", [], {}):
                return val
        return None

    def _merged_list(self, key: str, limit: int = 10) -> list[str]:
        out: list[str] = []
        for s in self.skills:
            for item in s.get(key) or []:
                text = str(item).strip()
                if text and text not in out:
                    out.append(text)
        return out[:limit]

    @property
    def animation_medium(self) -> str:
        return str(self._first("animation_medium") or "").strip()

    @property
    def is_animated(self) -> bool:
        """True for cartoon/anime/animated looks (no film grain, no photographic grade)."""
        if self.engine == "motion_graphics":
            return True
        medium = f"{self.animation_medium} {self._first('visual_style') or ''}".lower()
        return any(k in medium for k in _ANIMATED_KEYWORDS)

    @property
    def characters_on_camera(self) -> bool:
        return any(bool(s.get("characters_on_camera")) for s in self.skills)

    @property
    def characters_speak_on_camera(self) -> bool:
        if self.faceless:
            return False
        return any(bool(s.get("characters_speak_on_camera")) for s in self.skills)

    @property
    def character_design(self) -> str:
        return str(self._first("character_design") or "").strip()

    @property
    def grade_preset(self) -> str:
        gp = str(self._first("grade_preset") or "none")
        return gp if gp in GRADE_PRESETS else "none"

    @property
    def preferred_transitions(self) -> list[str]:
        return self._merged_list("preferred_transitions", limit=6)

    @property
    def target_shot_seconds(self) -> float | None:
        val = self._first("target_shot_seconds")
        try:
            return float(val) if val is not None else None
        except (TypeError, ValueError):
            return None

    def image_style_suffix(self) -> str:
        """Appended to every image / AI-video prompt so all frames share one look."""
        parts: list[str] = []
        if self.animation_medium:
            parts.append(f"Medium: {self.animation_medium}.")
        ips = self._first("image_prompt_style")
        if ips:
            parts.append(str(ips))
        else:
            vs = self._first("visual_style")
            if vs:
                parts.append(str(vs))
        lighting = self._merged_list("lighting_rules", limit=2)
        if lighting:
            parts.append("Lighting: " + "; ".join(lighting))
        neg = self._first("negative_prompt")
        if neg:
            parts.append(f"Avoid: {neg}")
        suffix = " ".join(parts).strip()
        return f" Style: {suffix}"[:900] if suffix else ""

    def _lessons_block(self) -> str:
        skill_lessons = self._merged_list("learned_lessons", limit=10)
        merged = [*skill_lessons, *[x for x in self.lessons if x not in skill_lessons]]
        merged = merged[:MAX_LESSONS_IN_PROMPT]
        if not merged:
            return ""
        return "LESSONS LEARNED FROM PREVIOUS VIDEOS (apply them):\n" + "\n".join(
            f"- {x}" for x in merged
        )

    def script_brief(self) -> str:
        """Narrative-level directives for research focus and script writing."""
        lines: list[str] = []
        tb = self.template_brief(budget_chars=13000)
        if tb:
            lines.append(tb)
        if self.skills:
            lines.append(
                "STYLE TO REPRODUCE (copy the technique, never the source content): "
                + ", ".join(self.skill_names)
            )
            for key, label in (
                ("hook_formula", "Hook formula"),
                ("narration_style", "Narration style"),
                ("editing_rhythm", "Pacing"),
            ):
                val = self._first(key)
                if val:
                    lines.append(f"{label}: {val}")
            structure = self._merged_list("script_structure", limit=8)
            if structure:
                lines.append("Story structure beats: " + " -> ".join(structure))
            if self.characters_speak_on_camera:
                lines.append(
                    "FORMAT: character-driven. Most lines are spoken ON CAMERA by recurring "
                    "characters talking to each other or to the viewer (not an off-screen "
                    "narrator). Give the characters distinct personalities. Keep every spoken "
                    "line short: one or two sentences, under about 8 seconds."
                )
                if self.character_design:
                    lines.append(f"Character design language: {self.character_design}")
            audio = self._merged_list("audio_design_principles", limit=4)
            if audio:
                lines.append("Audio/voice: " + "; ".join(audio))
        if self.faceless:
            lines.append(
                "FORMAT: FACELESS. The video is told by an off-screen narrator voice (at most one "
                "co-host voice), speaking directly to the viewer. Nobody appears on screen "
                "talking; write narration that works over visuals of the subject itself."
            )
        lessons = self._lessons_block()
        if lessons:
            lines.append(lessons)
        return "\n".join(lines).strip()

    def storyboard_brief(self) -> str:
        """Shot-level directives for the storyboard director."""
        lines: list[str] = []
        tb = self.template_brief(budget_chars=14000)
        if tb:
            lines.append(tb)
            mg = ", ".join(sorted(MOTION_GRAPHICS_VISUAL_TYPES))
            if self.engine == "ai_video":
                lines.append(
                    "ENGINE: every scene is an AI-animated video clip; use visual_type "
                    "'character_animation' when a character speaks on camera, else 'ai_video'."
                )
            elif self.engine == "motion_graphics":
                lines.append(
                    "ENGINE: every scene is code-animated motion graphics; use visual_type "
                    f"from [{mg}] and describe the exact on-screen words/numbers in on_screen_text."
                )
            else:
                lines.append(
                    "ENGINE: hybrid. People, places and real things are AI-animated clips "
                    "(visual_type 'ai_video' or 'character_animation'); text, numbers, charts, "
                    f"maps, chats and diagrams are code-animated motion graphics (visual_type from [{mg}]) "
                    "with their exact display copy in on_screen_text. Follow the shot mix."
                )
        if self.skills:
            lines.append(
                "VISUAL STYLE TO REPRODUCE ACROSS EVERY SCENE: " + ", ".join(self.skill_names)
            )
            if self.animation_medium:
                lines.append(
                    f"MEDIUM (mandatory for every scene): {self.animation_medium}. Every scene is "
                    "an animated video clip with real motion and acting, never a still image."
                )
            if self.characters_on_camera:
                lines.append(
                    "Characters appear on camera in most scenes; describe what they DO "
                    "(character_actions) and their facial_expressions in every scene."
                )
            if self.characters_speak_on_camera:
                lines.append(
                    "When a character speaks a line, that character is on screen speaking it "
                    "(lip-synced), framed medium or close-up."
                )
            if self.character_design:
                lines.append(f"Character design: {self.character_design}")
            for key, label in (
                ("visual_style", "Look"),
                ("camera_language", "Camera language"),
                ("editing_rhythm", "Editing rhythm"),
            ):
                val = self._first(key)
                if val:
                    lines.append(f"{label}: {val}")
            if self.target_shot_seconds:
                lines.append(
                    f"Target average shot length: ~{self.target_shot_seconds:.1f}s "
                    "(split long narration into several shots rather than holding one frame)."
                )
            for key, label in (
                ("composition_rules", "Composition"),
                ("lighting_rules", "Lighting"),
                ("animation_techniques", "Motion"),
                ("motion_graphics_techniques", "On-screen graphics"),
                ("signature_moves", "Signature moves (use several)"),
                ("do_rules", "Always"),
                ("dont_rules", "Never"),
            ):
                items = self._merged_list(key, limit=6)
                if items:
                    lines.append(f"{label}: " + "; ".join(items))
            vts = self._merged_list("preferred_visual_types", limit=6)
            if vts:
                lines.append("Preferred scene visual_type values: " + ", ".join(vts))
            if self.preferred_transitions:
                lines.append("Use transitions from: " + ", ".join(self.preferred_transitions))
            prompts = self._merged_list("reusable_prompts", limit=3)
            if prompts:
                lines.append("Reference prompt phrasing: " + " | ".join(prompts))
        if self.faceless:
            lines.append(
                "FACELESS FORMAT (overrides any on-camera speaking above): every line is "
                "voice-over. Never show anyone talking or a face lip-syncing. Show the subject, "
                "actions, objects, places, hands, silhouettes, close-ups of details, animated "
                "diagrams and text-free b-roll. Leave speakers out of each scene's characters."
            )
        lines.append(
            "SOUND DESIGN: in each scene's sound_effects list 0-2 accent sounds that land a "
            "visual beat, chosen from: whoosh, swish, pop, boing, impact, ding, slide whistle, "
            "sparkle, click, riser (e.g. 'boing' on a bounce, 'impact' on a fall, 'ding' on an "
            "idea, 'sparkle' on a reveal). Leave it empty for calm or emotional moments."
            + (
                " This format is gag-driven: most scenes get one."
                if self.speech_density < 1.0
                else ""
            )
        )
        lessons = self._lessons_block()
        if lessons:
            lines.append(lessons)
        return "\n".join(lines).strip()


async def load_project_style(db: DatabaseBackend, project: dict[str, Any]) -> ProjectStyle:
    """Resolve a project's template, style skills and the studio's learned lessons."""
    from app.services.video_templates import find_template  # local: avoid import cycle

    skill_repo = SkillRepository(db)
    skills: list[dict[str, Any]] = []
    template = find_template(project.get("template_id"))
    for sid in list(project.get("style_skill_ids") or [])[:MAX_STYLE_SKILLS]:
        try:
            sk = await skill_repo.get_skill(str(sid))
        except NotFoundError:
            logger.warning("[Style] Project %s references missing skill %s", project.get("id"), sid)
            continue
        if sk.get("validation_status") != "rejected":
            skills.append(sk)

    lessons: list[str] = []
    try:
        for doc in await LearningRepository(db).list_learnings(limit=MAX_LESSONS_IN_PROMPT):
            text = str(doc.get("text") or "").strip()
            if text:
                lessons.append(text)
    except Exception as exc:  # Studio Memory must never block generation.
        logger.warning("[Style] Could not load studio learnings: %s", exc)
    return ProjectStyle(
        skills=skills,
        lessons=lessons,
        template=template,
        faceless=bool(project.get("faceless")),
    )
