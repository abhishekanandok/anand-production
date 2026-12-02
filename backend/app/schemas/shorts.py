"""Schemas for Phase 9 Shorts and Social Media Repurposing."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class ShortPlatformPreset(StrEnum):
    YOUTUBE_SHORTS = "youtube_shorts"
    INSTAGRAM_REELS = "instagram_reels"
    FACEBOOK_REELS = "facebook_reels"


class ReframingStrategy(StrEnum):
    VERTICAL_RERENDER = "vertical_rerender"
    SMART_REFRAME_9_16 = "smart_reframe_9_16"
    SPLIT_SCREEN_FOCUS = "split_screen_focus"


class AIShortHighlightItem(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    hook_text: str = Field(..., min_length=2, max_length=300)
    middle_summary: str = Field(..., min_length=2, max_length=500)
    ending_curiosity_gap: str = Field(..., min_length=2, max_length=300)
    caption: str = Field(..., min_length=2, max_length=2000)
    hashtags: list[str] = Field(default_factory=list)
    source_start_seconds: float = Field(default=0.0, ge=0.0)
    source_end_seconds: float = Field(default=30.0, gt=1.0)
    scene_ids: list[str] = Field(default_factory=list)
    reframing_strategy: ReframingStrategy = ReframingStrategy.VERTICAL_RERENDER


class AIShortsExtractionOutput(BaseModel):
    shorts: list[AIShortHighlightItem] = Field(..., min_length=1)


class ShortsGenerateRequest(BaseModel):
    target_duration_seconds: int = Field(default=30)
    platform_preset: ShortPlatformPreset = ShortPlatformPreset.YOUTUBE_SHORTS
    count: int = Field(default=2, ge=1, le=6)
    override_budget: bool = False

    @field_validator("target_duration_seconds")
    @classmethod
    def _validate_duration(cls, value: int) -> int:
        if value not in {15, 30, 45, 60}:
            raise ValueError("Short duration must be 15, 30, 45, or 60 seconds.")
        return value


class ShortUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    caption: str | None = Field(default=None, min_length=2, max_length=2000)
    hashtags: list[str] | None = None
    hook_text: str | None = Field(default=None, min_length=2, max_length=300)
    source_start_seconds: float | None = Field(default=None, ge=0.0)
    source_end_seconds: float | None = Field(default=None, gt=1.0)
    reframing_strategy: ReframingStrategy | None = None
    approval_status: str | None = Field(default=None, pattern="^(pending|approved|rejected)$")


class ShortRenderRequest(BaseModel):
    run_synchronously: bool = False


class ShortClipResponse(BaseModel):
    id: str
    project_id: str
    title: str
    caption: str
    hashtags: list[str]
    hook_text: str
    middle_summary: str
    ending_curiosity_gap: str
    platform_preset: ShortPlatformPreset
    target_duration_seconds: int
    source_start_seconds: float
    source_end_seconds: float
    scene_ids: list[str]
    reframing_strategy: ReframingStrategy
    approval_status: str
    aspect_ratio: str
    resolution: str
    render_status: str
    export_id: str | None = None
    file_url: str | None = None
    subtitle_srt_url: str | None = None
    subtitle_ass_url: str | None = None
    qa_passed: bool | None = None
    created_at: datetime
    updated_at: datetime


class ShortClipListResponse(BaseModel):
    items: list[ShortClipResponse]
    total: int
