"""MongoDB repository for meme assets and project meme placements."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class MemeRepository:
    """Data access for meme_assets and meme_placements collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def create_meme_asset(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db.collection("meme_assets").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save meme asset.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_meme_assets(self, category: str | None = None) -> list[dict[str, Any]]:
        flt: dict[str, Any] = {}
        if category:
            flt["category"] = category
        try:
            cursor = self._db.collection("meme_assets").find(flt).sort("created_at", DESCENDING)
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list meme assets.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_meme_asset(self, meme_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("meme_assets").find_one({"id": meme_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load meme asset.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("MemeAsset", meme_id)
        return _clean_doc(doc)

    async def delete_meme_asset(self, meme_id: str) -> None:
        try:
            res = await self._db.collection("meme_assets").delete_one({"id": meme_id})
            if res.deleted_count == 0:
                raise NotFoundError("MemeAsset", meme_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete meme asset.", details={"reason": type(exc).__name__}
            ) from exc

    async def save_placements(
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
            await self._db.collection("meme_placements").delete_many(
                {"project_id": project_id, "approval_status": "pending"}
            )
            for doc in docs:
                await self._db.collection("meme_placements").insert_one(doc)
            return await self.list_placements(project_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save meme placements.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_placements(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("meme_placements")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list meme placements.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_placement(self, placement_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("meme_placements").find_one({"id": placement_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch meme placement.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("MemePlacement", placement_id)
        return _clean_doc(doc)

    async def update_placement(self, placement_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("meme_placements").update_one(
                {"id": placement_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("MemePlacement", placement_id)
            return await self.get_placement(placement_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update meme placement.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_placement(self, placement_id: str) -> None:
        try:
            res = await self._db.collection("meme_placements").delete_one({"id": placement_id})
            if res.deleted_count == 0:
                raise NotFoundError("MemePlacement", placement_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete meme placement.", details={"reason": type(exc).__name__}
            ) from exc
