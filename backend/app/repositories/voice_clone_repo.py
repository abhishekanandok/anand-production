"""Cloned voices (Chirp 3 Instant Custom Voice keys). The key never leaves the server."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.schemas.common import utc_now


def _clean(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    return out


class VoiceCloneRepository:
    def __init__(self, db: DatabaseBackend) -> None:
        self._col = db.collection("voice_clones")

    async def create(self, fields: dict[str, Any]) -> dict[str, Any]:
        doc = {"id": str(uuid.uuid4()), **fields, "created_at": utc_now()}
        try:
            await self._col.insert_one(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save the cloned voice.", details={"reason": type(exc).__name__}
            ) from exc
        return _clean(doc)

    async def list(self) -> list[dict[str, Any]]:
        try:
            return [_clean(d) async for d in self._col.find({}).sort("created_at", DESCENDING)]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list cloned voices.", details={"reason": type(exc).__name__}
            ) from exc

    async def get(self, clone_id: str) -> dict[str, Any]:
        try:
            doc = await self._col.find_one({"id": clone_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load the cloned voice.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("VoiceClone", clone_id)
        return _clean(doc)

    async def delete(self, clone_id: str) -> None:
        await self.get(clone_id)
        try:
            await self._col.delete_one({"id": clone_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete the cloned voice.", details={"reason": type(exc).__name__}
            ) from exc
