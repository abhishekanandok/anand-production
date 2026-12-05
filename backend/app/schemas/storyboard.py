"""Schemas for Phase 4 Storyboard and Scene Planning."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class SceneVisualType(StrEnum):
    AI_VIDEO = "ai_video"
    AI_IMAGE = "ai_image"
    BLENDER_3D = "blender_3d"
    REMOTION_MOTION_GRAPHICS = "remotion_motion_graphics"
    INFOGRAPHIC = "infographic"
    MAP_ANIMATION = "map_animation"
    TIMELINE_ANIMATION = "timeline_animation"
    DATA_VISUALIZATION = "data_visualization"
    UI_DEMO = "ui_demo"
    MOTION_GRAPHICS_2D = "motion_graphics_2d"
    TEXT_ANIMATION = "text_animation"
    STOCK_FOOTAGE = "stock_footage"
    USER_UPLOADED = "user_uploaded"
    MEME_REACTION = "meme_reaction"
    CHARACTER_ANIMATION = "character_animation"


CAMERA_MOVEMENTS: tuple[str, ...] = (
    "Slow push-in",
    "Pull-out",
    "Orbit",
    "Pan",
    "Tilt",
    "Tracking",
    "Dolly",
    "Aerial fly-through",
    "Close-up",
    "Wide shot",
    "Over-the-shoulder",
    "Establishing shot",
    "Static",
)


def aspect_ratio_for_output_format(output_format: str) -> str:
    fmt = (output_format or "").lower()
    if "9:16" in fmt or "shorts" in fmt or "reels" in fmt:
        return "9:16"
    if "1:1" in fmt or "square" in fmt:
        return "1:1"
    return "16:9"


class AISceneItem(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    duration_seconds: int = Field(..., ge=2, le=600)
    section_id: str = Field(default="intro", max_length=80)
    dialogue_ids: list[str] = Field(default_factory=list)
    characters: list[str] = Field(default_factory=list)
    visual_type: SceneVisualType = SceneVisualType.AI_IMAGE
    visual_description: str = Field(..., min_length=3, max_length=1500)
    visual_prompt: str = Field(default="", max_length=2000)
    character_reference: str = Field(default="", max_length=1000)
    camera_movement: str = Field(default="Slow push-in", max_length=80)
    camera_angle: str = Field(default="Eye-level", max_length=80)
    animation_type: str = Field(default="Cinematic motion", max_length=120)
    character_actions: str = Field(default="", max_length=500)
    facial_expressions: str = Field(default="", max_length=300)
    lighting: str = Field(default="Dramatic volumetric", max_length=120)
    environment: str = Field(default="Deep space", max_length=200)
    foreground_elements: str = Field(default="", max_length=300)
    background_elements: str = Field(default="", max_length=300)
    on_screen_text: str = Field(default="", max_length=300)
    # Id of a LIVE WEB KNOWLEDGE item (e.g. "K2") this shot states; shown as a source card.
    source_ref: str = Field(default="", max_length=10)
    background_music: str = Field(default="Ambient tension", max_length=200)
    sound_effects: list[str] = Field(default_factory=list)
    transition: str = Field(default="crossfade", max_length=60)
    production_decision_reason: str = Field(default="", max_length=500)
    blender_template: str | None = Field(default=None, max_length=120)


class AIStoryboardOutput(BaseModel):
    scenes: list[AISceneItem] = Field(..., min_length=1)


class StoryboardGenerateRequest(BaseModel):
    preserve_locked_scenes: bool = True
    additional_instructions: str | None = Field(default=None, max_length=1000)
    override_budget: bool = False


class SceneCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    duration_seconds: int = Field(default=8, ge=1, le=600)
    section_id: str = Field(default="custom", max_length=80)
    dialogue_ids: list[str] = Field(default_factory=list)
    characters: list[str] = Field(default_factory=list)
    visual_type: SceneVisualType = SceneVisualType.AI_IMAGE
    visual_description: str = Field(default="", max_length=1500)
    visual_prompt: str = Field(default="", max_length=2000)
    character_reference: str = Field(default="", max_length=1000)
    camera_movement: str = Field(default="Slow push-in", max_length=80)
    camera_angle: str = Field(default="Eye-level", max_length=80)
    animation_type: str = Field(default="Subtle camera motion", max_length=120)
    character_actions: str = Field(default="", max_length=500)
    facial_expressions: str = Field(default="", max_length=300)
    lighting: str = Field(default="Cinematic", max_length=120)
    environment: str = Field(default="Studio", max_length=200)
    foreground_elements: str = Field(default="", max_length=300)
    background_elements: str = Field(default="", max_length=300)
    on_screen_text: str = Field(default="", max_length=300)
    background_music: str = Field(default="Ambient", max_length=200)
    sound_effects: list[str] = Field(default_factory=list)
    transition: str = Field(default="crossfade", max_length=60)
    aspect_ratio: str | None = Field(default=None, max_length=20)
    production_decision_reason: str = Field(default="", max_length=500)
    blender_template: str | None = Field(default=None, max_length=120)

    @field_validator("title", mode="before")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Scene title cannot be empty.")
        return value.strip()


class SceneUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    duration_seconds: float | None = Field(default=None, ge=0.5, le=600)
    section_id: str | None = Field(default=None, max_length=80)
    dialogue_ids: list[str] | None = None
    characters: list[str] | None = None
    visual_type: SceneVisualType | None = None
    visual_description: str | None = Field(default=None, max_length=1500)
    visual_prompt: str | None = Field(default=None, max_length=2000)
    character_reference: str | None = Field(default=None, max_length=1000)
    camera_movement: str | None = Field(default=None, max_length=80)
    camera_angle: str | None = Field(default=None, max_length=80)
    animation_type: str | None = Field(default=None, max_length=120)
    character_actions: str | None = Field(default=None, max_length=500)
    facial_expressions: str | None = Field(default=None, max_length=300)
    lighting: str | None = Field(default=None, max_length=120)
    environment: str | None = Field(default=None, max_length=200)
    foreground_elements: str | None = Field(default=None, max_length=300)
    background_elements: str | None = Field(default=None, max_length=300)
    on_screen_text: str | None = Field(default=None, max_length=300)
    background_music: str | None = Field(default=None, max_length=200)
    sound_effects: list[str] | None = None
    transition: str | None = Field(default=None, max_length=60)
    aspect_ratio: str | None = Field(default=None, max_length=20)
    production_decision_reason: str | None = Field(default=None, max_length=500)
    blender_template: str | None = Field(default=None, max_length=120)


class SceneLockRequest(BaseModel):
    locked: bool


class SceneApprovalRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(pending|approved|needs_revision)$")
    feedback: str | None = Field(default=None, max_length=1000)


class SceneReorderRequest(BaseModel):
    scene_ids: list[str] = Field(..., min_length=1)


class SceneRegenerateRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=500)
    override_budget: bool = False


class SceneValidationWarning(BaseModel):
    scene_id: str
    code: str
    message: str


class SceneResponse(BaseModel):
    id: str
    project_id: str
    storyboard_id: str
    order_index: int
    title: str
    duration_seconds: float
    section_id: str
    dialogue_ids: list[str]
    characters: list[str]
    visual_type: SceneVisualType
    visual_description: str
    visual_prompt: str
    character_reference: str
    camera_movement: str
    camera_angle: str = "Eye-level"
    animation_type: str
    character_actions: str = ""
    facial_expressions: str = ""
    lighting: str
    environment: str
    foreground_elements: str = ""
    background_elements: str = ""
    on_screen_text: str = ""
    # Burned-in citation for a live-web fact, e.g. "Source: Reuters · 4 Dec 2026".
    source_card: str = ""
    source_url: str = ""
    background_music: str
    sound_effects: list[str]
    transition: str
    aspect_ratio: str
    is_locked: bool
    approval_status: str = "pending"
    feedback_notes: list[str] = Field(default_factory=list)
    audio_segment_ids: list[str] = Field(default_factory=list)
    remotion_spec: dict[str, Any] | None = None
    production_decision_reason: str
    blender_template: str | None = None
    start_seconds: float = 0.0
    spoken_lines: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class StoryboardResponse(BaseModel):
    id: str
    project_id: str
    script_id: str
    total_duration_seconds: float
    status: str
    approved_at: datetime | None = None
    provider: str
    model: str
    fallback_used: bool = False
    original_provider: str | None = None
    original_model: str | None = None
    original_error: str | None = None
    estimated_cost_usd: float = 0.0
    scenes: list[SceneResponse]
    validation_warnings: list[SceneValidationWarning] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
