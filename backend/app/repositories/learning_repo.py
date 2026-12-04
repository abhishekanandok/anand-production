"""Repository for Studio Memory: lessons the agents learn from every produced video."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.schemas.common import utc_now


def _clean_doc(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    return out


class LearningRepository:
    """Stores durable production lessons in the studio_learnings collection."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._col = db.collection("studio_learnings")

    async def add_learning(
        self,
        *,
        text: str,
        source: str,
        category: str = "general",
        project_id: str | None = None,
        skill_ids: list[str] | None = None,
        score: float | None = None,
    ) -> tuple[dict[str, Any] | None, bool]:
        """Insert a lesson unless an identical one (case-insensitive) exists.

        Returns (document, created).
        """
        cleaned = " ".join(str(text or "").split())[:600]
        if len(cleaned) < 8:
            return None, False
        key = cleaned.lower()
        try:
            existing = await self._col.find_one({"dedupe_key": key})
            if existing is not None:
                return _clean_doc(existing), False
            doc = {
                "id": str(uuid.uuid4()),
                "text": cleaned,
                "dedupe_key": key,
                "source": source,
                "category": category,
                "project_id": project_id,
                "skill_ids": list(skill_ids or []),
                "score": score,
                "pinned": False,
                "created_at": utc_now(),
            }
            await self._col.insert_one(doc)
            return _clean_doc(doc), True
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to store studio learning.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_learnings(self, *, limit: int = 200) -> list[dict[str, Any]]:
        try:
            cursor = self._col.find({}).sort("created_at", DESCENDING)
            items = [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list studio learnings.", details={"reason": type(exc).__name__}
            ) from exc
        # Pinned lessons first, newest first within each group.
        items.sort(key=lambda d: (not d.get("pinned"),))
        return items[: max(1, limit)]

    async def set_pinned(self, learning_id: str, pinned: bool) -> dict[str, Any]:
        res = await self._col.update_one({"id": learning_id}, {"$set": {"pinned": pinned}})
        if res.matched_count == 0:
            raise NotFoundError("StudioLearning", learning_id)
        doc = await self._col.find_one({"id": learning_id})
        return _clean_doc(doc or {})

    async def delete_learning(self, learning_id: str) -> None:
        res = await self._col.delete_one({"id": learning_id})
        if res.deleted_count == 0:
            raise NotFoundError("StudioLearning", learning_id)
