"""Schemas for Autonomous AI Director (Phase 6) and Bounded Quality Evaluation (Phase 8)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DirectorPlanRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=10000)
    target_audience: str = Field(default="Curious YouTube viewers", max_length=300)
    language: str = Field(default="English", max_length=40)
    output_format: str = Field(default="YouTube 16:9", max_length=40)
    target_duration_seconds: int = Field(default=75, ge=15, le=1800)
    project_id: str | None = None
    selected_skill_ids: list[str] = Field(default_factory=list)
    allow_multi_skill_combination: bool = True
    additional_instructions: str = Field(default="", max_length=20000)
    override_budget: bool = False


class DirectorScriptSectionPayload(BaseModel):
    section_id: str
    title: str
    purpose: str
    narration_text: str
    curiosity_moment: str = ""
    estimated_duration_seconds: int = Field(default=15, ge=3, le=600)


class DirectorSceneSpecPayload(BaseModel):
    order_index: int = Field(ge=1)
    section_id: str
    title: str
    narration_excerpt: str = ""
    production_engine: str = "ai_image"  # remotion | blender_3d | ai_image | ai_video | ken_burns
    visual_prompt: str
    camera_movement: str = "push_in"
    transition_to_next: str = "crossfade"
    duration_seconds: int = Field(default=6, ge=2, le=120)
    applied_skill_names: list[str] = Field(default_factory=list)
    style_notes: str = ""


class DirectorPlanPayload(BaseModel):
    creative_direction: str
    target_audience_profile: str
    hook_strategy: str
    visual_language: str
    audio_and_music_direction: str
    script_title: str
    script_hook: str
    script_sections: list[DirectorScriptSectionPayload] = Field(min_length=1)
    scenes: list[DirectorSceneSpecPayload] = Field(min_length=1)


class DirectorPlanApproveRequest(BaseModel):
    approve: bool = True
    override_budget: bool = False
    start_autopilot: bool = False
    preview_only: bool = False


class DirectorPlanResponse(BaseModel):
    id: str
    project_id: str
    topic: str
    target_audience: str
    status: str  # awaiting_approval | approved | rejected
    selected_skills: list[dict[str, Any]] = Field(default_factory=list)
    creative_direction: str
    target_audience_profile: str
    hook_strategy: str
    visual_language: str
    audio_and_music_direction: str
    script_title: str
    script_hook: str
    script_sections: list[DirectorScriptSectionPayload] = Field(default_factory=list)
    scenes: list[DirectorSceneSpecPayload] = Field(default_factory=list)
    regeneration_attempts: int = 0
    created_at: datetime
    updated_at: datetime


class FlaggedSceneIssue(BaseModel):
    scene_index: int = Field(ge=1)
    issue_type: str
    severity: str = "medium"
    explanation: str
    recommended_action: str


class QualityEvaluationPayload(BaseModel):
    overall_score: float = Field(ge=0.0, le=1.0)
    visual_consistency_score: float = Field(ge=0.0, le=1.0)
    character_consistency_score: float = Field(ge=0.0, le=1.0)
    continuity_score: float = Field(ge=0.0, le=1.0)
    narration_sync_score: float = Field(ge=0.0, le=1.0)
    pacing_score: float = Field(ge=0.0, le=1.0)
    summary: str
    flagged_scenes: list[FlaggedSceneIssue] = Field(default_factory=list)
    skill_improvement_notes: list[str] = Field(default_factory=list)


class QualityEvaluateRequest(BaseModel):
    director_plan_id: str | None = None
    override_budget: bool = False


class RegenerateScenesRequest(BaseModel):
    scene_indices: list[int] | None = None
    approve_expensive_regeneration: bool = False
    override_budget: bool = False


class QualityEvaluationResponse(BaseModel):
    id: str
    project_id: str
    export_id: str | None = None
    director_plan_id: str | None = None
    overall_score: float
    visual_consistency_score: float
    character_consistency_score: float
    continuity_score: float
    narration_sync_score: float
    pacing_score: float
    technical_checks: list[dict[str, Any]] = Field(default_factory=list)
    black_frame_segments: list[dict[str, float]] = Field(default_factory=list)
    flagged_scenes: list[FlaggedSceneIssue] = Field(default_factory=list)
    skill_improvement_notes: list[str] = Field(default_factory=list)
    summary: str
    passed: bool
    regeneration_attempts: int = 0
    max_regeneration_attempts: int = 3
    feedback_applied_skill_versions: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
