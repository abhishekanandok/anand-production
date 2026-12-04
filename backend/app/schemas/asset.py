"""Schemas for centralized Phase 5 Visual Asset Generation and Management."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ApprovalStatus, AssetType


class GenerateVisualRequest(BaseModel):
    prompt_override: str | None = Field(default=None, max_length=2000)
    continuity_context: str | None = Field(default=None, max_length=600)
    asset_type: AssetType = AssetType.IMAGE
    use_character_reference: bool = True
    force_regenerate: bool = False
    is_reusable: bool = True
    override_budget: bool = False


class GenerateVideoRequest(BaseModel):
    prompt_override: str | None = Field(default=None, max_length=2000)
    duration_seconds: int | None = Field(default=None, ge=2, le=30)
    reference_asset_id: str | None = None
    use_character_reference: bool = True
    force_regenerate: bool = False
    confirm_expensive: bool = False
    override_budget: bool = False
    is_reusable: bool = True


class LipSyncRequest(BaseModel):
    character_id: str | None = None
    dialogue_id: str | None = None
    avatar_asset_id: str | None = None
    force_regenerate: bool = False


class AnimateImageRequest(BaseModel):
    image_asset_id: str | None = None
    camera_movement: str | None = Field(default=None, max_length=80)
    duration_seconds: int | None = Field(default=None, ge=2, le=30)
    fps: int = Field(default=30, ge=24, le=60)
    force_regenerate: bool = False
    is_reusable: bool = True


class AssetApprovalRequest(BaseModel):
    approval_status: ApprovalStatus


class AssetDetailResponse(BaseModel):
    id: str
    project_id: str
    scene_id: str | None = None
    asset_type: str
    provider: str
    model: str
    prompt: str | None = None
    reference_asset_ids: list[str] = Field(default_factory=list)
    cache_key: str | None = None
    cache_hit: bool = False
    output_path: str
    file_url: str
    mime_type: str
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    status: str
    approval_status: str
    cost_usd: float = 0.0
    is_reusable: bool = False
    created_at: datetime
    updated_at: datetime


class AssetListResponse(BaseModel):
    items: list[AssetDetailResponse]
    total: int
