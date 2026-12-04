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


class ReferenceStyleProfile(BaseModel):
    """Holistic style DNA of a whole reference video (watched end-to-end, with audio)."""

    style_name: str = ""
    # What the picture fundamentally IS: e.g. "3D Pixar-style cartoon animation",
    # "2D flat vector animation", "anime", "photoreal live-action documentary".
    animation_medium: str = ""
    characters_on_camera: bool = False
    characters_speak_on_camera: bool = False
    character_design: str = ""
    one_line_summary: str = ""
    genre_format: str = ""
    hook_formula: str = ""
    narrative_structure: list[str] = Field(default_factory=list)
    narration_style: str = ""
    script_patterns: list[str] = Field(default_factory=list)
    visual_look: str = ""
    image_prompt_style: str = ""
    negative_prompt: str = ""
    color_grade: str = ""
    grade_preset: str = "none"
    lighting: str = ""
    camera_language: str = ""
    motion_techniques: list[str] = Field(default_factory=list)
    typography_and_text: str = ""
    caption_style: str = ""
    transitions: list[str] = Field(default_factory=list)
    pacing: str = ""
    music_and_sound: str = ""
    signature_moves: list[str] = Field(default_factory=list)
    preferred_visual_types: list[str] = Field(default_factory=list)
    do_rules: list[str] = Field(default_factory=list)
    dont_rules: list[str] = Field(default_factory=list)


class ReferencePacingStats(BaseModel):
    """Measured (not inferred) editing rhythm from detected shot boundaries."""

    scene_count: int = 0
    total_seconds: float = 0.0
    avg_shot_seconds: float = 0.0
    median_shot_seconds: float = 0.0
    min_shot_seconds: float = 0.0
    max_shot_seconds: float = 0.0
    cuts_per_minute: float = 0.0
    pct_shots_under_2s: float = 0.0


class ReferenceAnalyzeRequest(BaseModel):
    override_budget: bool = False
    use_temporal_clips: bool = True
    force_reanalyze: bool = False
    analyze_full_video: bool = True


class ReferenceAnalysisArtifact(BaseModel):
    reference_id: str
    provider: str
    model: str
    vision_validated: bool = True
    video_understanding_validated: bool = False
    warnings: list[str] = Field(default_factory=list)
    analyzed_scene_count: int = 0
    failed_scene_count: int = 0
    scenes: list[dict[str, Any]] = Field(default_factory=list)
    style_profile: dict[str, Any] | None = None
    pacing: dict[str, Any] | None = None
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


class SkillCompareRequest(BaseModel):
    skill_ids: list[str] = Field(min_length=2, max_length=4)


class SkillComparisonResponse(BaseModel):
    skills: list[CreativeSkillResponse]
    shared_techniques: list[str] = Field(default_factory=list)
    complementary_combinations: list[str] = Field(default_factory=list)
