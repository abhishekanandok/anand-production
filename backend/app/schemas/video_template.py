"""Schemas for video templates: the recipe a new video is produced with."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ai_video: every shot is an AI-animated clip (characters, real-world scenes).
# hybrid: AI clips for people/places + code-animated motion graphics for text/data/maps.
# motion_graphics: every shot is code-animated motion graphics (Remotion).
TemplateEngine = Literal["ai_video", "hybrid", "motion_graphics"]


class TemplateSkillRef(BaseModel):
    id: str
    name: str
    description: str = ""


class VideoTemplateResponse(BaseModel):
    id: str
    name: str
    tagline: str
    description: str
    category: str
    engine: TemplateEngine
    default_format: str = "Shorts 9:16"
    default_seconds: int = 60
    style_skill_id: str | None = None
    shot_mix: str = ""
    motion_graphics_kinds: list[str] = Field(default_factory=list)
    craft_skills: list[TemplateSkillRef] = Field(default_factory=list)
    example_topics: list[str] = Field(default_factory=list)
    accent: str = "#fe6e58"
