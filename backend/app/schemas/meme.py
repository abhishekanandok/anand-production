"""Schemas for Phase 7 Meme and Reaction Scene Engine."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class MemeCategory(StrEnum):
    REACTION = "Reaction"
    CONFUSION = "Confusion"
    SHOCK = "Shock"
    COMEDY = "Comedy"
    SARCASM = "Sarcasm"
    SUSPENSE = "Suspense"
    DRAMATIC = "Dramatic"
    CELEBRATION = "Celebration"
    FAILURE = "Failure"
    SURPRISE = "Surprise"


class MemeLicenseType(StrEnum):
    ORIGINAL_ANIMATION = "original_animation"
    USER_OWNED = "user_owned"
    ROYALTY_FREE = "royalty_free"
    CREATIVE_COMMONS = "creative_commons"
    CUSTOM_LICENSED = "custom_licensed"


class AudioSyncMode(StrEnum):
    DUCK_NARRATION = "duck_narration"
    SFX_OVERLAY = "sfx_overlay"
    INSERT_PAUSE = "insert_pause"


class OriginalReactionPreset(StrEnum):
    DRAMATIC_ZOOM = "dramatic_zoom"
    SARCASTIC_CAPTION = "sarcastic_caption"
    CONFUSION_TILT = "confusion_tilt"
    SHOCK_POP = "shock_pop"
    CELEBRATION_BURST = "celebration_burst"


class CreateOriginalMemeRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    category: MemeCategory = MemeCategory.REACTION
    reaction_preset: OriginalReactionPreset = OriginalReactionPreset.DRAMATIC_ZOOM
    duration_seconds: float = Field(default=2.5, gt=0.2, le=15.0)
    aspect_ratio: str = Field(default="16:9")
    tags: list[str] = Field(default_factory=lambda: ["original", "reaction"])
    caption_default: str = Field(default="Wait... what?!", max_length=160)

    @field_validator("aspect_ratio")
    @classmethod
    def _validate_ar(cls, v: str) -> str:
        if v not in {"16:9", "9:16", "1:1"}:
            raise ValueError("Aspect ratio must be 16:9, 9:16, or 1:1.")
        return v


class MemeAssetResponse(BaseModel):
    id: str
    name: str
    category: MemeCategory
    file_path: str
    file_url: str
    mime_type: str
    duration_seconds: float
    aspect_ratio: str
    tags: list[str]
    has_audio: bool
    license_type: MemeLicenseType
    source_info: str
    usage_restrictions: str
    is_original_animation: bool
    reaction_preset: str | None = None
    created_at: datetime
    updated_at: datetime


class MemeAssetListResponse(BaseModel):
    items: list[MemeAssetResponse]
    total: int


class AIMemeSuggestionItem(BaseModel):
    scene_id: str
    category: MemeCategory = MemeCategory.REACTION
    reaction_preset: OriginalReactionPreset = OriginalReactionPreset.DRAMATIC_ZOOM
    caption_text: str = Field(..., min_length=2, max_length=200)
    rationale: str = Field(..., min_length=3, max_length=500)
    start_offset_seconds: float = Field(default=1.0, ge=0.0, le=300.0)
    duration_seconds: float = Field(default=2.5, gt=0.2, le=10.0)
    audio_sync_mode: AudioSyncMode = AudioSyncMode.SFX_OVERLAY


class AIMemeSuggestionsOutput(BaseModel):
    suggestions: list[AIMemeSuggestionItem] = Field(default_factory=list)


class MemeSuggestRequest(BaseModel):
    max_suggestions: int = Field(default=3, ge=1, le=10)
    override_budget: bool = False


class MemePlacementApprovalRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(approved|rejected|pending)$")
    caption_text: str | None = Field(default=None, max_length=200)
    duration_seconds: float | None = Field(default=None, gt=0.2, le=15.0)
    audio_sync_mode: AudioSyncMode | None = None
    meme_asset_id: str | None = None


class MemePlacementResponse(BaseModel):
    id: str
    project_id: str
    scene_id: str
    scene_title: str
    meme_asset_id: str | None = None
    meme_asset_name: str | None = None
    category: MemeCategory
    reaction_preset: str
    caption_text: str
    rationale: str
    start_offset_seconds: float
    duration_seconds: float
    audio_sync_mode: AudioSyncMode
    approval_status: str
    created_at: datetime
    updated_at: datetime


class MemePlacementListResponse(BaseModel):
    items: list[MemePlacementResponse]
    total: int
