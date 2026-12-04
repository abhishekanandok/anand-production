"""Schemas for Studio Memory (lessons learned across productions) and creator feedback."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class StudioLearningResponse(BaseModel):
    id: str
    text: str
    source: str
    category: str = "general"
    project_id: str | None = None
    skill_ids: list[str] = Field(default_factory=list)
    score: float | None = None
    pinned: bool = False
    created_at: datetime


class StudioLearningCreate(BaseModel):
    text: str = Field(min_length=8, max_length=600)
    category: str = Field(default="manual", max_length=40)


class StudioLearningPinRequest(BaseModel):
    pinned: bool


class CreativeFeedbackRequest(BaseModel):
    """The creator's verdict on a finished video; it becomes durable agent memory."""

    rating: int = Field(ge=1, le=5)
    what_worked: str = Field(default="", max_length=1500)
    what_to_improve: str = Field(default="", max_length=1500)


class CreativeFeedbackResponse(BaseModel):
    project_id: str
    stored_lessons: list[StudioLearningResponse] = Field(default_factory=list)
    updated_skill_ids: list[str] = Field(default_factory=list)
