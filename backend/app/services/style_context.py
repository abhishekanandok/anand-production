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
        gp = str(out.get("grade_preset") or "none").strip().lower().replace(" ", "_").replace("-", "_")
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


@dataclass
class ProjectStyle:
    """Resolved style directives for one project."""

    skills: list[dict[str, Any]] = field(default_factory=list)
    lessons: list[str] = field(default_factory=list)

    @property
    def has_style(self) -> bool:
        return bool(self.skills)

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
            audio = self._merged_list("audio_design_principles", limit=4)
            if audio:
                lines.append("Audio/voice: " + "; ".join(audio))
        lessons = self._lessons_block()
        if lessons:
            lines.append(lessons)
        return "\n".join(lines).strip()

    def storyboard_brief(self) -> str:
        """Shot-level directives for the storyboard director."""
        lines: list[str] = []
        if self.skills:
            lines.append(
                "VISUAL STYLE TO REPRODUCE ACROSS EVERY SCENE: " + ", ".join(self.skill_names)
            )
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
        lessons = self._lessons_block()
        if lessons:
            lines.append(lessons)
        return "\n".join(lines).strip()


async def load_project_style(db: DatabaseBackend, project: dict[str, Any]) -> ProjectStyle:
    """Resolve a project's selected style skills and the studio's learned lessons."""
    skill_repo = SkillRepository(db)
    skills: list[dict[str, Any]] = []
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
    return ProjectStyle(skills=skills, lessons=lessons)
