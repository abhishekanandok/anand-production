"""MongoDB repository helpers for Phase 1 collections."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.exceptions import (
    DatabaseUnavailableError,
    DuplicateRequestError,
    NotFoundError,
)
from app.database import DatabaseBackend
from app.schemas.common import GenerationStatus, ProductionStage, utc_now
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.schemas.provider import TaskProviderStatus


def _clean_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Strip internal MongoDB _id field before returning documents to services."""
    cleaned = dict(doc)
    cleaned.pop("_id", None)
    return cleaned


def compute_payload_hash(payload: ProjectCreate) -> str:
    """Stable hash of project creation payload for idempotency conflict detection."""
    data = payload.model_dump(exclude={"idempotency_key"}, mode="json")
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class ProjectRepository:
    """Data access for projects and related Phase 1 collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def create_project(
        self, payload: ProjectCreate, storage_dir: str, idempotency_key: str | None
    ) -> tuple[dict[str, Any], bool]:
        """Insert a project or return an existing one if idempotency_key matches.

        Returns (document, created_new).
        """
        projects = self._db.collection("projects")
        payload_hash = compute_payload_hash(payload)

        try:
            if idempotency_key:
                existing = await projects.find_one({"idempotency_key": idempotency_key})
                if existing is not None:
                    if existing.get("payload_hash") != payload_hash:
                        raise DuplicateRequestError(
                            "Idempotency-Key was already used with a different project payload."
                        )
                    return _clean_doc(existing), False

            now = utc_now()
            project_id = str(uuid.uuid4())
            title = payload.title or payload.topic[:80]
            doc: dict[str, Any] = {
                "id": project_id,
                "title": title,
                "topic": payload.topic,
                "production_mode": payload.production_mode.value,
                "category": payload.category.value,
                "language": payload.language.value,
                "target_duration_seconds": payload.target_duration_seconds,
                "content_style": payload.content_style.value,
                "visual_style": payload.visual_style,
                "narration_preference": payload.narration_preference.value,
                "output_format": payload.output_format.value,
                "humor_level": payload.humor_level,
                "meme_usage_enabled": payload.meme_usage_enabled,
                "autonomous_mode": payload.autonomous_mode,
                "target_audience": payload.target_audience,
                "tone": payload.tone,
                "reference_urls": list(payload.reference_urls),
                "faceless": payload.faceless,
                "voice_clone_id": payload.voice_clone_id,
                "review_storyboard": payload.review_storyboard,
                "live_web": payload.live_web,
                "additional_instructions": payload.additional_instructions,
                "style_skill_ids": list(payload.style_skill_ids),
                "template_id": payload.template_id,
                "max_budget_usd": payload.max_budget_usd,
                "current_stage": ProductionStage.RESEARCH.value,
                "status": GenerationStatus.DRAFT.value,
                "estimated_cost_usd": 0.0,
                "actual_cost_usd": 0.0,
                "storage_dir": storage_dir,
                "payload_hash": payload_hash,
                "created_at": now,
                "updated_at": now,
            }
            if idempotency_key:
                doc["idempotency_key"] = idempotency_key

            await projects.insert_one(doc)
            return _clean_doc(doc), True
        except DuplicateKeyError as exc:
            if idempotency_key:
                existing = await projects.find_one({"idempotency_key": idempotency_key})
                if existing is not None:
                    if existing.get("payload_hash") != payload_hash:
                        raise DuplicateRequestError(
                            "Idempotency-Key was already used with a different project payload."
                        ) from exc
                    return _clean_doc(existing), False
            raise DuplicateRequestError("Duplicate project creation detected.") from exc
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to persist project to Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_projects(self) -> list[dict[str, Any]]:
        try:
            cursor = self._db.collection("projects").find({}).sort("created_at", DESCENDING)
            return [_clean_doc(doc) async for doc in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list projects from Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def get_project(self, project_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("projects").find_one({"id": project_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch project from Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc
        if doc is None:
            raise NotFoundError("Project", project_id)
        return _clean_doc(doc)

    async def update_project(self, project_id: str, payload: ProjectUpdate) -> dict[str, Any]:
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if not updates:
            return await self.get_project(project_id)
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("projects").update_one(
                {"id": project_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("Project", project_id)
            return await self.get_project(project_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update project in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def set_context(
        self, project_id: str, brief: str, sources: list[dict[str, Any]]
    ) -> None:
        """Store the creator-context brief distilled from reference images and websites."""
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id},
                {"$set": {"context_brief": brief, "context_sources": sources, "updated_at": utc_now()}},
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to store project context in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def set_web_knowledge(
        self, project_id: str, items: list[dict[str, Any]], gathered_on: str | None
    ) -> None:
        """Store the dated live-web findings (news, papers, stats, meme formats)."""
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id},
                {
                    "$set": {
                        "web_knowledge": items,
                        "web_knowledge_date": gathered_on,
                        "updated_at": utc_now(),
                    }
                },
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to store web knowledge in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def set_creator_script(self, project_id: str, data: dict[str, Any]) -> None:
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id}, {"$set": {"creator_script": data, "updated_at": utc_now()}}
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to store the creator script in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def set_review_notes(self, project_id: str, notes: list[str]) -> None:
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id}, {"$set": {"review_notes": notes, "updated_at": utc_now()}}
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to store review feedback in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def set_cover_url(self, project_id: str, url: str | None) -> None:
        """Set the project's poster image (thumbnail or first keyframe)."""
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id}, {"$set": {"cover_url": url, "updated_at": utc_now()}}
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update project cover in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def update_stage_status(
        self, project_id: str, *, current_stage: str, status: str
    ) -> None:
        """Keep top-level project stage and status aligned with pipeline transitions."""
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id},
                {
                    "$set": {
                        "current_stage": current_stage,
                        "status": status,
                        "updated_at": utc_now(),
                    }
                },
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to sync project stage in Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def delete_project(self, project_id: str) -> None:
        try:
            res = await self._db.collection("projects").delete_one({"id": project_id})
            if res.deleted_count == 0:
                raise NotFoundError("Project", project_id)
            await self._db.collection("generation_jobs").delete_many({"project_id": project_id})
            await self._db.collection("assets").delete_many({"project_id": project_id})
            await self._db.collection("cost_records").delete_many({"project_id": project_id})
            await self._db.collection("research_documents").delete_many({"project_id": project_id})
            await self._db.collection("sources").delete_many({"project_id": project_id})
            await self._db.collection("scripts").delete_many({"project_id": project_id})
            await self._db.collection("script_versions").delete_many({"project_id": project_id})
            await self._db.collection("characters").delete_many({"project_id": project_id})
            await self._db.collection("dialogues").delete_many({"project_id": project_id})
            await self._db.collection("storyboards").delete_many({"project_id": project_id})
            await self._db.collection("scenes").delete_many({"project_id": project_id})
            await self._db.collection("meme_placements").delete_many({"project_id": project_id})
            await self._db.collection("render_jobs").delete_many({"project_id": project_id})
            await self._db.collection("exports").delete_many({"project_id": project_id})
            await self._db.collection("shorts").delete_many({"project_id": project_id})
            await self._db.collection("publishing_metadata").delete_many({"project_id": project_id})
            await self._db.collection("audit_logs").delete_many({"project_id": project_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete project from Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_project_jobs(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("generation_jobs")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(doc) async for doc in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch generation jobs.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_project_assets(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("assets")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(doc) async for doc in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch project assets.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_project_costs(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("cost_records")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(doc) async for doc in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch cost records.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_costs_since(self, since: datetime) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("cost_records")
                .find({"created_at": {"$gte": since}})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(doc) async for doc in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to aggregate cost records.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def sync_provider_configurations(self, statuses: list[TaskProviderStatus]) -> None:
        """Persist non-secret provider/model configuration snapshot to MongoDB."""
        col = self._db.collection("provider_configurations")
        now = utc_now()
        try:
            for item in statuses:
                await col.update_one(
                    {"task_type": item.task_type},
                    {
                        "$set": {
                            "task_type": item.task_type,
                            "provider": item.provider,
                            "model": item.model,
                            "fallback_provider": item.fallback_provider,
                            "fallback_model": item.fallback_model,
                            "api_key_configured": item.api_key_configured,
                            "is_valid": item.is_valid,
                            "status": item.status,
                            "updated_at": now,
                        },
                        "$setOnInsert": {"id": str(uuid.uuid4())},
                    },
                    upsert=True,
                )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to sync provider configurations.",
                details={"reason": type(exc).__name__},
            ) from exc
