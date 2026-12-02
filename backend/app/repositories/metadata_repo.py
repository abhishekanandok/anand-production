"""MongoDB repository for publishing_metadata and audit_logs."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class MetadataRepository:
    """Data access for publishing_metadata and audit_logs collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def upsert_metadata(self, project_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        try:
            existing = await self._db.collection("publishing_metadata").find_one(
                {"project_id": project_id}
            )
            if existing:
                updates = {**fields, "updated_at": now}
                await self._db.collection("publishing_metadata").update_one(
                    {"project_id": project_id}, {"$set": updates}
                )
                return await self.get_metadata(project_id)

            doc = {
                "id": str(uuid.uuid4()),
                "project_id": project_id,
                **fields,
                "created_at": now,
                "updated_at": now,
            }
            await self._db.collection("publishing_metadata").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to persist publishing metadata.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def get_metadata(self, project_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("publishing_metadata").find_one(
                {"project_id": project_id}
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load publishing metadata.",
                details={"reason": type(exc).__name__},
            ) from exc
        if doc is None:
            raise NotFoundError("PublishingMetadata", project_id)
        return _clean_doc(doc)

    async def update_metadata(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("publishing_metadata").update_one(
                {"project_id": project_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("PublishingMetadata", project_id)
            return await self.get_metadata(project_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update publishing metadata.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def record_audit(
        self,
        *,
        project_id: str,
        action: str,
        actor: str = "creator",
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        doc = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "action": action,
            "actor": actor,
            "details": details or {},
            "created_at": utc_now(),
        }
        try:
            await self._db.collection("audit_logs").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to record audit log.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_audit_logs(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("audit_logs")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load audit logs.",
                details={"reason": type(exc).__name__},
            ) from exc
