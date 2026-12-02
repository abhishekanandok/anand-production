"""MongoDB repository for repurposed vertical short clips."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class ShortsRepository:
    """Data access for shorts collection."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def save_shorts(
        self, project_id: str, entries: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        now = utc_now()
        docs = [
            {
                "id": str(uuid.uuid4()),
                "project_id": project_id,
                **entry,
                "created_at": now,
                "updated_at": now,
            }
            for entry in entries
        ]
        try:
            for d in docs:
                await self._db.collection("shorts").insert_one(d)
            return [_clean_doc(d) for d in docs]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save shorts.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_project_shorts(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("shorts")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list shorts.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_short(self, short_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("shorts").find_one({"id": short_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load short.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("ShortClip", short_id)
        return _clean_doc(doc)

    async def update_short(self, short_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("shorts").update_one(
                {"id": short_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("ShortClip", short_id)
            return await self.get_short(short_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update short.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_short(self, short_id: str) -> None:
        try:
            res = await self._db.collection("shorts").delete_one({"id": short_id})
            if res.deleted_count == 0:
                raise NotFoundError("ShortClip", short_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete short.", details={"reason": type(exc).__name__}
            ) from exc
