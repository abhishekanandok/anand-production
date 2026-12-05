"""Creator context: reference images and websites a video should be based on."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ReferenceRole = Literal["subject", "style", "logo", "person", "other"]


class AIImageNote(BaseModel):
    index: int = Field(..., ge=1)
    role: ReferenceRole = "other"
    description: str = Field(default="", max_length=600)
    colors: list[str] = Field(default_factory=list, max_length=6)


class AIImageNotes(BaseModel):
    images: list[AIImageNote] = Field(default_factory=list)


class AIContextBrief(BaseModel):
    summary: str = Field(default="", max_length=1500)
    brand_name: str = Field(default="", max_length=120)
    key_facts: list[str] = Field(default_factory=list, max_length=12)
    brand_colors: list[str] = Field(default_factory=list, max_length=6)
    visual_direction: str = Field(default="", max_length=600)
    must_include: list[str] = Field(default_factory=list, max_length=8)
    avoid: list[str] = Field(default_factory=list, max_length=8)


class ReferenceImageResponse(BaseModel):
    id: str
    file_url: str
    filename: str
    role: str = "other"
    description: str = ""


class ContextSource(BaseModel):
    kind: Literal["website", "image"]
    ref: str
    ok: bool
    title: str = ""
    detail: str = ""


class ProjectContextResponse(BaseModel):
    project_id: str
    faceless: bool
    brief: str
    sources: list[ContextSource]
    images: list[ReferenceImageResponse]
    reference_urls: list[str]


class WebKnowledgeItem(BaseModel):
    id: str
    kind: str
    title: str
    publisher: str = ""
    published: str = ""
    url: str = ""
    summary: str = ""
    how_to_use: str = ""
    verified: bool = False
    stale: bool = False


class WebKnowledgeResponse(BaseModel):
    project_id: str
    mode: Literal["auto", "always", "off"]
    wanted: bool  # whether autopilot will search the live web for this video
    today: str
    gathered_on: str | None = None
    items: list[WebKnowledgeItem] = Field(default_factory=list)
