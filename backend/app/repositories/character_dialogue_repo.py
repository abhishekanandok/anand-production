"""MongoDB repository for characters and structured multi-speaker dialogues."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import ASCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class CharacterDialogueRepository:
    """Data access for characters and dialogues collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def create_character(
        self, *, project_id: str | None, fields: dict[str, Any]
    ) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db.collection("characters").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save character.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_project_characters(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("characters")
                .find({"project_id": project_id})
                .sort("created_at", ASCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list characters.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_reusable_characters(self) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("characters")
                .find({"is_reusable": True})
                .sort("created_at", ASCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list reusable characters.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def get_character(self, character_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("characters").find_one({"id": character_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load character.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("Character", character_id)
        return _clean_doc(doc)

    async def update_character(self, character_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("characters").update_one(
                {"id": character_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("Character", character_id)
            return await self.get_character(character_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update character.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_character(self, character_id: str) -> None:
        try:
            res = await self._db.collection("characters").delete_one({"id": character_id})
            if res.deleted_count == 0:
                raise NotFoundError("Character", character_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete character.", details={"reason": type(exc).__name__}
            ) from exc

    async def replace_project_dialogues(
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
            await self._db.collection("dialogues").delete_many({"project_id": project_id})
            for d in docs:
                await self._db.collection("dialogues").insert_one(d)
            return [_clean_doc(d) for d in docs]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save dialogues.", details={"reason": type(exc).__name__}
            ) from exc

    async def create_dialogue(self, *, project_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db.collection("dialogues").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to create dialogue.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_project_dialogues(self, project_id: str) -> None:
        """Drop every dialogue line of a project (they are re-cut from a rewritten script)."""
        try:
            await self._db.collection("dialogues").delete_many({"project_id": project_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to clear dialogues.", details={"reason": type(exc).__name__}
            ) from exc

    async def list_dialogues(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("dialogues")
                .find({"project_id": project_id})
                .sort("order_index", ASCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list dialogues.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_dialogue(self, dialogue_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("dialogues").find_one({"id": dialogue_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load dialogue.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("Dialogue", dialogue_id)
        return _clean_doc(doc)

    async def update_dialogue(self, dialogue_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("dialogues").update_one(
                {"id": dialogue_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("Dialogue", dialogue_id)
            return await self.get_dialogue(dialogue_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update dialogue.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_dialogue(self, dialogue_id: str) -> None:
        try:
            res = await self._db.collection("dialogues").delete_one({"id": dialogue_id})
            if res.deleted_count == 0:
                raise NotFoundError("Dialogue", dialogue_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete dialogue.", details={"reason": type(exc).__name__}
            ) from exc
