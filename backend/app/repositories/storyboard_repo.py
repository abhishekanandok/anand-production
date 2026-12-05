"""MongoDB repository for storyboards and ordered scenes."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class StoryboardRepository:
    """Data access for storyboards and scenes collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def save_storyboard_and_scenes(
        self,
        *,
        project_id: str,
        storyboard_fields: dict[str, Any],
        scenes_payload: list[dict[str, Any]],
        preserve_locked: bool,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        now = utc_now()
        sb_id = str(uuid.uuid4())

        try:
            locked_scenes: list[dict[str, Any]] = []
            if preserve_locked:
                cursor = (
                    self._db.collection("scenes")
                    .find({"project_id": project_id, "is_locked": True})
                    .sort("order_index", ASCENDING)
                )
                locked_scenes = [_clean_doc(d) async for d in cursor]
                await self._db.collection("scenes").delete_many(
                    {"project_id": project_id, "is_locked": False}
                )
            else:
                await self._db.collection("scenes").delete_many({"project_id": project_id})

            # Combine locked scenes (preserving their order_index) and newly generated scenes
            final_scenes: list[dict[str, Any]] = []
            for idx, l_scene in enumerate(locked_scenes):
                await self._db.collection("scenes").update_one(
                    {"id": l_scene["id"]},
                    {
                        "$set": {
                            "storyboard_id": sb_id,
                            "order_index": idx,
                            "updated_at": now,
                        }
                    },
                )
                l_scene["storyboard_id"] = sb_id
                l_scene["order_index"] = idx
                final_scenes.append(l_scene)

            offset = len(final_scenes)
            for idx, entry in enumerate(scenes_payload):
                scene_doc = {
                    "id": str(uuid.uuid4()),
                    "project_id": project_id,
                    "storyboard_id": sb_id,
                    "order_index": offset + idx,
                    "is_locked": False,
                    **entry,
                    "created_at": now,
                    "updated_at": now,
                }
                await self._db.collection("scenes").insert_one(scene_doc)
                final_scenes.append(_clean_doc(scene_doc))

            total_dur = sum(int(s.get("duration_seconds") or 0) for s in final_scenes)
            sb_doc = {
                "id": sb_id,
                "project_id": project_id,
                "total_duration_seconds": total_dur,
                **storyboard_fields,
                "created_at": now,
                "updated_at": now,
            }
            await self._db.collection("storyboards").insert_one(sb_doc)
            return _clean_doc(sb_doc), final_scenes
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to persist storyboard.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_latest_storyboard(
        self, project_id: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        try:
            cursor = (
                self._db.collection("storyboards")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            docs = [_clean_doc(d) async for d in cursor]
            if not docs:
                return None
            sb = docs[0]
            sc_cursor = (
                self._db.collection("scenes")
                .find({"project_id": project_id})
                .sort("order_index", ASCENDING)
            )
            scenes = [_clean_doc(s) async for s in sc_cursor]
            return sb, scenes
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load storyboard.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_project_storyboards(self, project_id: str) -> None:
        """Drop every storyboard and scene of a project (re-planning after review feedback)."""
        try:
            await self._db.collection("scenes").delete_many({"project_id": project_id})
            await self._db.collection("storyboards").delete_many({"project_id": project_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to clear storyboard.", details={"reason": type(exc).__name__}
            ) from exc

    async def update_storyboard(
        self, storyboard_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("storyboards").update_one(
                {"id": storyboard_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("Storyboard", storyboard_id)
            doc = await self._db.collection("storyboards").find_one({"id": storyboard_id})
            assert doc is not None
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update storyboard.", details={"reason": type(exc).__name__}
            ) from exc

    async def create_scene(
        self, *, project_id: str, storyboard_id: str, fields: dict[str, Any]
    ) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "storyboard_id": storyboard_id,
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db.collection("scenes").insert_one(doc)
            await self._recompute_storyboard_duration(project_id, storyboard_id)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to create scene.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_scene(self, scene_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("scenes").find_one({"id": scene_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch scene.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("Scene", scene_id)
        return _clean_doc(doc)

    async def list_scenes(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("scenes")
                .find({"project_id": project_id})
                .sort("order_index", ASCENDING)
            )
            return [_clean_doc(s) async for s in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list scenes.", details={"reason": type(exc).__name__}
            ) from exc

    async def update_scene(self, scene_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("scenes").update_one(
                {"id": scene_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("Scene", scene_id)
            updated = await self.get_scene(scene_id)
            await self._recompute_storyboard_duration(
                updated["project_id"], updated["storyboard_id"]
            )
            return updated
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update scene.", details={"reason": type(exc).__name__}
            ) from exc

    async def delete_scene(self, scene_id: str) -> None:
        scene = await self.get_scene(scene_id)
        try:
            await self._db.collection("scenes").delete_one({"id": scene_id})
            await self._recompute_storyboard_duration(scene["project_id"], scene["storyboard_id"])
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to delete scene.", details={"reason": type(exc).__name__}
            ) from exc

    async def _recompute_storyboard_duration(self, project_id: str, storyboard_id: str) -> None:
        scenes = await self.list_scenes(project_id)
        total = sum(int(s.get("duration_seconds") or 0) for s in scenes)
        await self._db.collection("storyboards").update_one(
            {"id": storyboard_id},
            {"$set": {"total_duration_seconds": total, "updated_at": utc_now()}},
        )
