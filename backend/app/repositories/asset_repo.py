"""MongoDB repository for centralized assets and content-hash caching."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class AssetRepository:
    """Data access for assets collection."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def create_asset(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db.collection("assets").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save asset.", details={"reason": type(exc).__name__}
            ) from exc

    async def find_cached_asset(self, *, project_id: str, cache_key: str) -> dict[str, Any] | None:
        try:
            doc = await self._db.collection("assets").find_one(
                {
                    "project_id": project_id,
                    "cache_key": cache_key,
                    "status": "completed",
                }
            )
            return _clean_doc(doc) if doc else None
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to query asset cache.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_asset(self, asset_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("assets").find_one({"id": asset_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch asset.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("Asset", asset_id)
        return _clean_doc(doc)

    async def list_project_assets(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("assets")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list project assets.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_reusable_assets(self) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("assets")
                .find({"is_reusable": True, "status": "completed"})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list reusable assets.", details={"reason": type(exc).__name__}
            ) from exc

    async def update_asset(self, asset_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("assets").update_one(
                {"id": asset_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("Asset", asset_id)
            return await self.get_asset(asset_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update asset.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_asset(self, asset_id: str) -> None:
        try:
            res = await self._db.collection("assets").delete_one({"id": asset_id})
            if res.deleted_count == 0:
                raise NotFoundError("Asset", asset_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete asset.", details={"reason": type(exc).__name__}
            ) from exc
