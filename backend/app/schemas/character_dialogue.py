"""Schemas for Characters, Voice Profiles, and Multi-Speaker Dialogues."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class GenderPresentation(StrEnum):
    MALE = "male"
    FEMALE = "female"
    NON_BINARY = "non_binary"
    UNSPECIFIED = "unspecified"


class VoiceSettingsSchema(BaseModel):
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    pitch: float = Field(default=0.0, ge=-20.0, le=20.0)
    stability: float = Field(default=0.5, ge=0.0, le=1.0)
    similarity_boost: float = Field(default=0.75, ge=0.0, le=1.0)
    style: float = Field(default=0.0, ge=0.0, le=1.0)


class CharacterCreate(BaseModel):
    speaker_key: str = Field(..., min_length=1, max_length=60)
    name: str = Field(..., min_length=1, max_length=120)
    role: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    gender_presentation: GenderPresentation = GenderPresentation.UNSPECIFIED
    age_range: str = Field(default="Adult", max_length=60)
    personality: str = Field(default="", max_length=500)
    language: str = Field(default="Hinglish", max_length=40)
    voice_id: str | None = Field(default=None, max_length=120)
    voice_provider: str | None = Field(default=None, max_length=40)
    voice_model: str | None = Field(default=None, max_length=120)
    voice_settings: VoiceSettingsSchema = Field(default_factory=VoiceSettingsSchema)
    visual_reference: str = Field(default="", max_length=1000)
    consistency_instructions: str = Field(default="", max_length=1000)
    is_reusable: bool = True

    @field_validator("speaker_key", "name", "role", mode="before")
    @classmethod
    def _clean_required(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Field cannot be empty.")
        return value.strip()


class CharacterUpdate(BaseModel):
    speaker_key: str | None = Field(default=None, min_length=1, max_length=60)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    role: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    gender_presentation: GenderPresentation | None = None
    age_range: str | None = Field(default=None, max_length=60)
    personality: str | None = Field(default=None, max_length=500)
    language: str | None = Field(default=None, max_length=40)
    voice_id: str | None = Field(default=None, max_length=120)
    voice_provider: str | None = Field(default=None, max_length=40)
    voice_model: str | None = Field(default=None, max_length=120)
    voice_settings: VoiceSettingsSchema | None = None
    visual_reference: str | None = Field(default=None, max_length=1000)
    consistency_instructions: str | None = Field(default=None, max_length=1000)
    is_reusable: bool | None = None


class CharacterResponse(BaseModel):
    id: str
    project_id: str | None = None
    speaker_key: str
    name: str
    role: str
    description: str
    gender_presentation: GenderPresentation
    age_range: str
    personality: str
    language: str
    voice_id: str | None = None
    voice_provider: str | None = None
    voice_model: str | None = None
    voice_settings: VoiceSettingsSchema
    visual_reference: str
    consistency_instructions: str
    on_camera: bool = True
    voice_direction: str = ""
    is_reusable: bool
    created_at: datetime
    updated_at: datetime


class CharacterListResponse(BaseModel):
    items: list[CharacterResponse]
    total: int


class VoiceProfileResponse(BaseModel):
    voice_id: str
    name: str
    provider: str
    gender: str
    languages: list[str]
    supports_emotion: bool
    supports_speed: bool
    supports_pitch: bool
    sample_description: str = ""


class VoiceListResponse(BaseModel):
    provider: str
    api_key_configured: bool
    voices: list[VoiceProfileResponse]


class VoicePreviewRequest(BaseModel):
    provider: str = Field(..., min_length=1, max_length=40)
    voice_id: str = Field(..., min_length=1, max_length=120)
    text: str = Field(
        default="Namaste! Imagine karo ek aisi duniya jahan physics ke niyam badal jaate hain.",
        min_length=2,
        max_length=500,
    )
    language: str = Field(default="Hinglish", max_length=40)
    emotion: str = Field(default="neutral", max_length=40)
    model: str | None = None
    voice_settings: VoiceSettingsSchema = Field(default_factory=VoiceSettingsSchema)


class VoicePreviewResponse(BaseModel):
    provider: str
    voice_id: str
    mime_type: str
    duration_seconds: float
    audio_base64: str
    warnings: list[str] = Field(default_factory=list)


class DialogueCreate(BaseModel):
    section_id: str = Field(..., min_length=1, max_length=80)
    speaker_id: str = Field(..., min_length=1, max_length=120)
    text: str = Field(..., min_length=1, max_length=6000)
    emotion: str = Field(default="neutral", max_length=40)
    pause_after_ms: int = Field(default=350, ge=0, le=5000)
    delivery_notes: str = Field(default="", max_length=300)

    @field_validator("text", "section_id", "speaker_id", mode="before")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Field cannot be empty.")
        return value.strip()


class DialogueUpdate(BaseModel):
    speaker_id: str | None = Field(default=None, min_length=1, max_length=120)
    text: str | None = Field(default=None, min_length=1, max_length=6000)
    emotion: str | None = Field(default=None, max_length=40)
    pause_after_ms: int | None = Field(default=None, ge=0, le=5000)
    delivery_notes: str | None = Field(default=None, max_length=300)

    @field_validator("text", mode="before")
    @classmethod
    def _clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Dialogue text cannot be empty.")
        return cleaned


class DialogueReorderRequest(BaseModel):
    dialogue_ids: list[str] = Field(..., min_length=1)


class AICastMember(BaseModel):
    """One character the casting director invents for THIS video."""

    speaker_key: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(default="Character", max_length=120)
    gender: str = "unspecified"
    age_range: str = "Adult"
    personality: str = ""
    appearance: str = ""
    on_camera: bool = True
    voice_id: str = ""
    voice_direction: str = ""


class AICastPlan(BaseModel):
    characters: list[AICastMember] = Field(min_length=1, max_length=6)


class AIDialogueEntry(BaseModel):
    section_id: str
    speaker_key: str
    text: str
    emotion: str = "neutral"
    pause_after_ms: int = 350


class AIDialogueConversionOutput(BaseModel):
    dialogues: list[AIDialogueEntry] = Field(..., min_length=1)


class DialoguesFromScriptRequest(BaseModel):
    auto_create_default_cast: bool = True
    override_budget: bool = False


class WordTimingItem(BaseModel):
    word: str
    start: float = Field(..., ge=0.0)
    end: float = Field(..., ge=0.0)


class VoiceSegmentManifest(BaseModel):
    id: str
    dialogue_id: str | None = None
    speaker_id: str
    speaker_key: str
    speaker_name: str
    text: str
    audio_file: str | None = None
    start: float = 0.0
    end: float = 0.0
    duration_seconds: float = 0.0
    words: list[WordTimingItem] = Field(default_factory=list)
    alignment_source: str = "unaligned"


class VoiceManifestResponse(BaseModel):
    project_id: str
    total_duration_seconds: float = 0.0
    alignment_provider: str | None = None
    segments: list[VoiceSegmentManifest] = Field(default_factory=list)


class VoiceAlignRequest(BaseModel):
    overwrite_existing: bool = False
    override_budget: bool = False


class DialogueResponse(BaseModel):
    id: str
    project_id: str
    script_id: str | None = None
    section_id: str
    order_index: int
    speaker_id: str
    speaker_name: str
    speaker_key: str
    text: str
    emotion: str
    pause_after_ms: int
    delivery_notes: str
    voice_id: str | None = None
    voice_provider: str | None = None
    voice_model: str | None = None
    audio_file_path: str | None = None
    audio_url: str | None = None
    duration_seconds: float | None = None
    word_timings: list[WordTimingItem] = Field(default_factory=list)
    alignment_provider: str | None = None
    audio_status: str
    last_error: str | None = None
    cost_usd: float = 0.0
    created_at: datetime
    updated_at: datetime


class DialogueListResponse(BaseModel):
    items: list[DialogueResponse]
    total: int


class BatchAudioResultItem(BaseModel):
    dialogue_id: str
    status: str
    audio_url: str | None = None
    duration_seconds: float | None = None
    error: str | None = None


class BatchAudioGenerationResponse(BaseModel):
    project_id: str
    succeeded: int
    failed: int
    results: list[BatchAudioResultItem]
