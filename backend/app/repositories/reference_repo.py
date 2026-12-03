"""MongoDB repositories for Reference Video Learning Studio collections, videos, and scenes."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.exceptions import NotFoundError
from app.database import DatabaseBackend
from app.schemas.common import utc_now


class ReferenceRepository:
    """Persists reference collections, ingested reference videos, and extracted scenes."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._collections = db.collection("reference_collections")
        self._videos = db.collection("reference_videos")
        self._scenes = db.collection("reference_scenes")

    # --- Collections ---

    async def create_collection(self, *, name: str, description: str = "") -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            "name": name.strip(),
            "description": description.strip(),
            "created_at": now,
            "updated_at": now,
        }
        await self._collections.insert_one(doc)
        return doc

    async def list_collections(self) -> list[dict[str, Any]]:
        docs: list[dict[str, Any]] = []
        async for doc in self._collections.find({}).sort("created_at", -1):
            cnt = await self._videos.count_documents({"collection_id": doc["id"]})
            doc["reference_count"] = cnt
            docs.append(doc)
        return docs

    async def get_collection(self, collection_id: str) -> dict[str, Any]:
        doc = await self._collections.find_one({"id": collection_id})
        if not doc:
            raise NotFoundError("ReferenceCollection", collection_id)
        doc["reference_count"] = await self._videos.count_documents({"collection_id": collection_id})
        return doc

    # --- Reference Videos ---

    async def create_video(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            **fields,
            "created_at": fields.get("created_at") or now,
            "updated_at": now,
        }
        await self._videos.insert_one(doc)
        return doc

    async def get_video(self, reference_id: str) -> dict[str, Any]:
        doc = await self._videos.find_one({"id": reference_id})
        if not doc:
            raise NotFoundError("ReferenceVideo", reference_id)
        return doc

    async def list_videos(
        self, *, collection_id: str | None = None, query: str | None = None
    ) -> list[dict[str, Any]]:
        flt: dict[str, Any] = {}
        if collection_id:
            flt["collection_id"] = collection_id
        items: list[dict[str, Any]] = []
        q = (query or "").strip().lower()
        async for doc in self._videos.find(flt).sort("created_at", -1):
            if q:
                hay = f"{doc.get('name', '')} {doc.get('description', '')} {doc.get('source_filename', '')}".lower()
                if q not in hay:
                    continue
            items.append(doc)
        return items

    async def update_video(self, reference_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates_with_ts = {**updates, "updated_at": utc_now()}
        res = await self._videos.update_one({"id": reference_id}, {"$set": updates_with_ts})
        if res.matched_count == 0:
            raise NotFoundError("ReferenceVideo", reference_id)
        return await self.get_video(reference_id)

    async def delete_video(self, reference_id: str) -> None:
        res = await self._videos.delete_one({"id": reference_id})
        if res.deleted_count == 0:
            raise NotFoundError("ReferenceVideo", reference_id)
        await self._scenes.delete_many({"reference_id": reference_id})

    # --- Scenes ---

    async def replace_scenes(
        self, reference_id: str, scene_docs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        await self._scenes.delete_many({"reference_id": reference_id})
        saved: list[dict[str, Any]] = []
        for s in scene_docs:
            doc = {**s, "id": s.get("id") or str(uuid.uuid4()), "reference_id": reference_id}
            await self._scenes.insert_one(doc)
            saved.append(doc)
        return saved

    async def list_scenes(self, reference_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        async for doc in self._scenes.find({"reference_id": reference_id}).sort("scene_index", 1):
            items.append(doc)
        return items

    async def update_scene(self, scene_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        res = await self._scenes.update_one({"id": scene_id}, {"$set": updates})
        if res.matched_count == 0:
            raise NotFoundError("ReferenceScene", scene_id)
        doc = await self._scenes.find_one({"id": scene_id})
        assert doc is not None
        return doc
