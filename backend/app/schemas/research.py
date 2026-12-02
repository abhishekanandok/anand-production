"""Research and source validation schemas."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    REASONABLE_INTERPRETATION = "reasonable_interpretation"
    SPECULATION = "speculation"
    FICTIONAL_STORYTELLING = "fictional_storytelling"


def is_valid_http_url(url: str) -> bool:
    """Return True if url is a syntactically valid http(s) URL with a real host."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    if not parsed.netloc or "." not in parsed.netloc:
        return False
    host = parsed.hostname or ""
    if host in {"example.com", "www.example.com", "localhost"}:
        return False
    return True


class SourcePayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    url: str = Field(..., min_length=8, max_length=2000)
    publisher: str = Field(default="", max_length=200)
    snippet: str = Field(default="", max_length=1000)

    @field_validator("url", mode="before")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        if not isinstance(value, str) or not is_valid_http_url(value):
            raise ValueError(f"Invalid or placeholder source URL: {value!r}")
        return value.strip()


class SourceResponse(SourcePayload):
    id: str
    project_id: str
    research_id: str
    is_verified: bool = True
    created_at: datetime


class ResearchFact(BaseModel):
    claim: str = Field(..., min_length=2, max_length=1000)
    verification_status: VerificationStatus = VerificationStatus.VERIFIED
    source_urls: list[str] = Field(default_factory=list)


class ResearchTimelineItem(BaseModel):
    date_or_period: str = Field(..., min_length=1, max_length=120)
    event: str = Field(..., min_length=2, max_length=600)


class ResearchEntity(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    role: str = Field(default="", max_length=200)
    significance: str = Field(default="", max_length=500)


class AIResearchOutput(BaseModel):
    """Structured schema expected from AI research providers."""

    overview: str = Field(..., min_length=10, max_length=5000)
    important_facts: list[ResearchFact] = Field(default_factory=list)
    timeline: list[ResearchTimelineItem] = Field(default_factory=list)
    key_people_and_orgs: list[ResearchEntity] = Field(default_factory=list)
    interesting_discoveries: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    potential_controversies: list[str] = Field(default_factory=list)
    important_caveats: list[str] = Field(default_factory=list)
    sources: list[dict[str, str]] = Field(default_factory=list)


class ResearchGenerateRequest(BaseModel):
    focus_instructions: str | None = Field(default=None, max_length=1000)
    override_budget: bool = False


class ResearchUpdateRequest(BaseModel):
    overview: str | None = Field(default=None, min_length=10, max_length=5000)
    important_facts: list[ResearchFact] | None = None
    timeline: list[ResearchTimelineItem] | None = None
    key_people_and_orgs: list[ResearchEntity] | None = None
    interesting_discoveries: list[str] | None = None
    supporting_evidence: list[str] | None = None
    potential_controversies: list[str] | None = None
    important_caveats: list[str] | None = None
    sources: list[SourcePayload] | None = None


class ResearchDocumentResponse(BaseModel):
    id: str
    project_id: str
    overview: str
    important_facts: list[ResearchFact]
    timeline: list[ResearchTimelineItem]
    key_people_and_orgs: list[ResearchEntity]
    interesting_discoveries: list[str]
    supporting_evidence: list[str]
    potential_controversies: list[str]
    important_caveats: list[str]
    sources: list[SourceResponse] = Field(default_factory=list)
    rejected_source_urls: list[str] = Field(default_factory=list)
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
