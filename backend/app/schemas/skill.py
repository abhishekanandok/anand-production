"""Schemas for the style/technique skill library."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class SkillValidationStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"




# Colour-grade presets the FFmpeg finishing pass knows how to apply.
GRADE_PRESETS: tuple[str, ...] = (
    "none",
    "warm_documentary",
    "teal_orange",
    "noir_mono",
    "vintage_film",
    "clean_natural",
    "neon_night",
    "cold_thriller",
)

# Transition names the renderer maps onto real FFmpeg xfade effects.
SUPPORTED_TRANSITIONS: tuple[str, ...] = (
    "cut",
    "crossfade",
    "dissolve",
    "dip_to_black",
    "flash_white",
    "whip_pan",
    "slide",
    "wipe",
    "zoom_in",
    "glitch_cut",
    "circle_reveal",
    "blur_dissolve",
)
















class SkillApprovalRequest(BaseModel):
    status: SkillValidationStatus
    notes: str | None = Field(default=None, max_length=600)


class SkillUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, min_length=5, max_length=1000)
    visual_style: str | None = None
    camera_language: str | None = None
    composition_rules: list[str] | None = None
    lighting_rules: list[str] | None = None
    animation_techniques: list[str] | None = None
    motion_graphics_techniques: list[str] | None = None
    transition_rules: list[str] | None = None
    editing_rhythm: str | None = None
    audio_design_principles: list[str] | None = None
    reusable_prompts: list[str] | None = None
    remotion_templates: list[str] | None = None
    blender_templates: list[str] | None = None
    animation_medium: str | None = None
    characters_on_camera: bool | None = None
    characters_speak_on_camera: bool | None = None
    character_design: str | None = None
    image_prompt_style: str | None = None
    negative_prompt: str | None = None
    grade_preset: str | None = None
    preferred_transitions: list[str] | None = None
    preferred_visual_types: list[str] | None = None
    target_shot_seconds: float | None = None
    narration_style: str | None = None
    hook_formula: str | None = None
    script_structure: list[str] | None = None
    signature_moves: list[str] | None = None
    do_rules: list[str] | None = None
    dont_rules: list[str] | None = None
    learned_lessons: list[str] | None = None
    edit_notes: str | None = Field(default=None, max_length=500)


class CreativeSkillResponse(BaseModel):
    id: str
    skill_id: str
    version: int = 1
    name: str
    description: str
    visual_style: str = ""
    camera_language: str = ""
    composition_rules: list[str] = Field(default_factory=list)
    lighting_rules: list[str] = Field(default_factory=list)
    animation_techniques: list[str] = Field(default_factory=list)
    motion_graphics_techniques: list[str] = Field(default_factory=list)
    transition_rules: list[str] = Field(default_factory=list)
    editing_rhythm: str = ""
    audio_design_principles: list[str] = Field(default_factory=list)
    reusable_prompts: list[str] = Field(default_factory=list)
    example_scenes: list[str] = Field(default_factory=list)
    remotion_templates: list[str] = Field(default_factory=list)
    blender_templates: list[str] = Field(default_factory=list)
    observed_characteristics: list[str] = Field(default_factory=list)
    inferred_techniques: list[str] = Field(default_factory=list)
    verified_methods: list[str] = Field(default_factory=list)
    skill_kind: str = "technique"
    animation_medium: str = ""
    characters_on_camera: bool = False
    characters_speak_on_camera: bool = False
    character_design: str = ""
    image_prompt_style: str = ""
    negative_prompt: str = ""
    grade_preset: str = "none"
    preferred_transitions: list[str] = Field(default_factory=list)
    preferred_visual_types: list[str] = Field(default_factory=list)
    target_shot_seconds: float | None = None
    narration_style: str = ""
    hook_formula: str = ""
    script_structure: list[str] = Field(default_factory=list)
    signature_moves: list[str] = Field(default_factory=list)
    do_rules: list[str] = Field(default_factory=list)
    dont_rules: list[str] = Field(default_factory=list)
    learned_lessons: list[str] = Field(default_factory=list)
    style_profile: dict[str, Any] = Field(default_factory=dict)
    usage_count: int = 0
    confidence: float = 0.0
    validation_status: SkillValidationStatus = SkillValidationStatus.DRAFT
    source_references: list[dict[str, str]] = Field(default_factory=list)
    feedback_notes: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CreativeSkillVersionResponse(BaseModel):
    id: str
    skill_id: str
    version_number: int
    snapshot: dict[str, Any]
    change_note: str = ""
    created_at: datetime



