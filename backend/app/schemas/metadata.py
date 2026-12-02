"""Schemas for Phase 10 YouTube Thumbnails, Publishing Metadata, and Audit Logs."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AIMetadataOutput(BaseModel):
    youtube_title: str = Field(..., min_length=3, max_length=120)
    alternative_titles: list[str] = Field(default_factory=list)
    description: str = Field(..., min_length=10, max_length=5000)
    tags: list[str] = Field(default_factory=list)
    hashtags: list[str] = Field(default_factory=list)
    pinned_comment: str = Field(default="", max_length=1000)
    short_form_captions: list[str] = Field(default_factory=list)
    thumbnail_overlay_text: str = Field(default="", max_length=60)
    thumbnail_prompt: str = Field(..., min_length=10, max_length=2000)


class MetadataGenerateRequest(BaseModel):
    channel_identity: str = Field(
        default="Cinematic science & mystery documentary style, dark high-contrast gold & cyan accents",
        max_length=300,
    )
    override_budget: bool = False


class MetadataUpdateRequest(BaseModel):
    youtube_title: str | None = Field(default=None, min_length=3, max_length=120)
    alternative_titles: list[str] | None = None
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    tags: list[str] | None = None
    hashtags: list[str] | None = None
    pinned_comment: str | None = Field(default=None, max_length=1000)
    short_form_captions: list[str] | None = None
    thumbnail_overlay_text: str | None = Field(default=None, max_length=60)
    thumbnail_prompt: str | None = Field(default=None, min_length=10, max_length=2000)
    approval_status: str | None = Field(default=None, pattern="^(pending|approved|rejected)$")


class ThumbnailGenerateRequest(BaseModel):
    prompt_override: str | None = Field(default=None, max_length=2000)
    override_budget: bool = False


class PublishingMetadataResponse(BaseModel):
    id: str
    project_id: str
    youtube_title: str
    alternative_titles: list[str]
    description: str
    tags: list[str]
    hashtags: list[str]
    pinned_comment: str
    short_form_captions: list[str]
    thumbnail_overlay_text: str
    thumbnail_prompt: str
    thumbnail_asset_id: str | None = None
    thumbnail_url: str | None = None
    approval_status: str
    provider: str
    model: str
    estimated_cost_usd: float = 0.0
    created_at: datetime
    updated_at: datetime


class AuditLogResponse(BaseModel):
    id: str
    project_id: str
    action: str
    actor: str
    details: dict
    created_at: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogResponse]
    total: int
