"""Script generation, section editing, and version history schemas."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class HinglishScriptStyle(StrEnum):
    ROMAN = "roman"
    DEVANAGARI = "devanagari"


class SectionTransformAction(StrEnum):
    REGENERATE = "regenerate"
    EXPAND = "expand"
    SHORTEN = "shorten"
    IMPROVE_HOOK = "improve_hook"
    IMPROVE_STORYTELLING = "improve_storytelling"
    CHANGE_TONE = "change_tone"


class ScriptSection(BaseModel):
    section_id: str = Field(..., min_length=1, max_length=80)
    title: str = Field(..., min_length=1, max_length=200)
    purpose: str = Field(default="", max_length=400)
    narration_text: str = Field(..., min_length=1, max_length=15000)
    curiosity_moment: str = Field(default="", max_length=500)
    estimated_duration_seconds: int = Field(default=30, ge=1, le=3600)

    @field_validator("section_id", "title", "narration_text", mode="before")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Section fields cannot be empty.")
        return value.strip()


class AIScriptOutput(BaseModel):
    """Structured schema expected from AI script generation."""

    title: str = Field(..., min_length=2, max_length=200)
    video_premise: str = Field(default="", max_length=1000)
    hook: str = Field(..., min_length=5, max_length=2000)
    story_outline: list[str] = Field(default_factory=list)
    sections: list[ScriptSection] = Field(..., min_length=1)
    music_cues: list[str] = Field(default_factory=list)
    sfx_cues: list[str] = Field(default_factory=list)


class AISectionTransformOutput(BaseModel):
    """Structured schema expected when transforming a single script section."""

    title: str = Field(..., min_length=1, max_length=200)
    narration_text: str = Field(..., min_length=1, max_length=15000)
    curiosity_moment: str = Field(default="", max_length=500)
    estimated_duration_seconds: int = Field(default=45, ge=1, le=3600)


class ScriptGenerateRequest(BaseModel):
    hinglish_script_style: HinglishScriptStyle = HinglishScriptStyle.ROMAN
    additional_instructions: str | None = Field(default=None, max_length=1000)
    override_budget: bool = False


class ScriptUpdateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    hook: str = Field(..., min_length=5, max_length=2000)
    sections: list[ScriptSection] = Field(..., min_length=1)
    change_summary: str = Field(default="Manual edit", max_length=300)


class SectionTransformRequest(BaseModel):
    action: SectionTransformAction
    tone: str | None = Field(default=None, max_length=100)
    instructions: str | None = Field(default=None, max_length=500)
    override_budget: bool = False


class ScriptVersionResponse(BaseModel):
    id: str
    project_id: str
    script_id: str
    version_number: int
    change_summary: str
    title: str
    video_premise: str = ""
    hook: str
    story_outline: list[str] = Field(default_factory=list)
    sections: list[ScriptSection]
    music_cues: list[str] = Field(default_factory=list)
    sfx_cues: list[str] = Field(default_factory=list)
    word_count: int
    estimated_duration_seconds: int
    created_at: datetime


class ScriptDocumentResponse(BaseModel):
    id: str
    project_id: str
    research_id: str | None = None
    language: str
    hinglish_script_style: HinglishScriptStyle
    title: str
    video_premise: str = ""
    hook: str
    story_outline: list[str] = Field(default_factory=list)
    sections: list[ScriptSection]
    music_cues: list[str] = Field(default_factory=list)
    sfx_cues: list[str] = Field(default_factory=list)
    full_text: str
    word_count: int
    estimated_duration_seconds: int
    target_duration_seconds: int
    duration_fit_note: str
    current_version: int
    status: str
    approved_at: datetime | None = None
    provider: str
    model: str
    fallback_used: bool = False
    original_provider: str | None = None
    original_model: str | None = None
    original_error: str | None = None
    estimated_cost_usd: float = 0.0
    created_at: datetime
    updated_at: datetime


class ScriptVersionListResponse(BaseModel):
    items: list[ScriptVersionResponse]
    total: int
