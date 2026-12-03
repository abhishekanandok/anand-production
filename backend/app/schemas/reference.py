"""Schemas for Reference Video Learning Studio ingestion, metadata, and scene breakdown."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class ReferenceSourceType(StrEnum):
    UPLOAD = "upload"
    URL = "url"


class ReferenceProcessingStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    INGESTED = "ingested"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    FAILED = "failed"


class ReferenceCollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=600)


class ReferenceCollectionResponse(BaseModel):
    id: str
    name: str
    description: str = ""
    reference_count: int = 0
    created_at: datetime
    updated_at: datetime


class ReferenceImportUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2000)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    collection_id: str | None = None
    auto_process: bool = True
    run_synchronously: bool = False


class ReferenceMetadataUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    collection_id: str | None = None


class ReferenceTechnicalMetadata(BaseModel):
    duration_seconds: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    has_audio: bool = False
    bitrate_kbps: int = 0
    file_size_bytes: int = 0


class ReferenceTranscriptSegment(BaseModel):
    start_seconds: float
    end_seconds: float
    text: str
    word_count: int = 0


class ReferenceSceneRecord(BaseModel):
    id: str
    reference_id: str
    scene_index: int
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    motion_score: float = 0.0
    needs_temporal_analysis: bool = False
    keyframe_path: str | None = None
    keyframe_url: str | None = None
    sampled_frame_paths: list[str] = Field(default_factory=list)
    sampled_frame_urls: list[str] = Field(default_factory=list)
    clip_path: str | None = None
    clip_url: str | None = None
    transcript_excerpt: str = ""
    analysis: dict | None = None


class ReferenceProcessRequest(BaseModel):
    run_synchronously: bool = False
    scene_threshold: float = Field(default=0.28, ge=0.05, le=0.9)
    max_extra_frames_per_scene: int = Field(default=3, ge=0, le=6)
    transcribe_audio: bool = True


class ReferenceVideoResponse(BaseModel):
    id: str
    name: str
    description: str = ""
    collection_id: str | None = None
    source_type: ReferenceSourceType
    source_url: str | None = None
    source_filename: str
    status: ReferenceProcessingStatus
    progress_pct: int = 0
    current_step: str = "queued"
    detail: str = ""
    technical_metadata: ReferenceTechnicalMetadata = Field(
        default_factory=ReferenceTechnicalMetadata
    )
    transcript_text: str = ""
    transcript_segments: list[ReferenceTranscriptSegment] = Field(default_factory=list)
    scene_count: int = 0
    keyframe_count: int = 0
    analysis_artifact_path: str | None = None
    error_message: str | None = None
    recent_logs: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ReferenceVideoListResponse(BaseModel):
    items: list[ReferenceVideoResponse]
    total: int


class ReferenceSceneListResponse(BaseModel):
    reference_id: str
    items: list[ReferenceSceneRecord]
    total: int
