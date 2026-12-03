"""Schemas for AI multimodal scene analysis and reusable Creative Skill Library."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class SkillValidationStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


class AnalyzedSceneObservations(BaseModel):
    """Structured per-scene visual, audio, camera, and editing observations."""

    scene_summary: str = Field(min_length=3, max_length=600)
    camera_angle: str = ""
    camera_movement: str = "push_in"
    shot_type: str = ""
    subject_placement: str = ""
    composition: str = ""
    lighting: str = ""
    color_palette: list[str] = Field(default_factory=list)
    visual_effects: str = ""
    character_appearance: str = ""
    character_actions: str = ""
    facial_expressions: str = ""
    animation_style: str = ""
    motion_graphics: str = ""
    typography: str = ""
    transitions: str = "crossfade"
    editing_rhythm: str = ""
    sound_effects: str = ""
    music: str = ""
    narration_sync: str = ""
    recommended_production_engine: str = "ai_image"
    evidence_confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class ReferenceAnalyzeRequest(BaseModel):
    override_budget: bool = False
    use_temporal_clips: bool = True


class ReferenceAnalysisArtifact(BaseModel):
    reference_id: str
    provider: str
    model: str
    vision_validated: bool = True
    video_understanding_validated: bool = False
    warnings: list[str] = Field(default_factory=list)
    analyzed_scene_count: int = 0
    scenes: list[dict[str, Any]] = Field(default_factory=list)
    analyzed_at: datetime


class ExtractedSkillCandidate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=5, max_length=1000)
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
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class ExtractedSkillsBatch(BaseModel):
    skills: list[ExtractedSkillCandidate] = Field(min_length=1, max_length=8)


class SkillExtractRequest(BaseModel):
    override_budget: bool = False
    focus_notes: str | None = Field(default=None, max_length=500)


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


class SkillCompareRequest(BaseModel):
    skill_ids: list[str] = Field(min_length=2, max_length=4)


class SkillComparisonResponse(BaseModel):
    skills: list[CreativeSkillResponse]
    shared_techniques: list[str] = Field(default_factory=list)
    complementary_combinations: list[str] = Field(default_factory=list)
