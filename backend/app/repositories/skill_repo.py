"""Repository for Creative Skills and immutable skill version history."""

from __future__ import annotations

import copy
import uuid
from typing import Any

from app.core.exceptions import NotFoundError
from app.database import DatabaseBackend
from app.schemas.common import utc_now


def _clean_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Drop Mongo's ObjectId `_id` (not JSON-serializable); documents are keyed by `id`."""
    out = dict(doc)
    out.pop("_id", None)
    return out


class SkillRepository:
    """Manages creative_skills and immutable creative_skill_versions collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._skills = db.collection("creative_skills")
        self._versions = db.collection("creative_skill_versions")

    async def create_skill(
        self, fields: dict[str, Any], *, change_note: str = "Initial extracted draft"
    ) -> dict[str, Any]:
        now = utc_now()
        sid = fields.get("id") or str(uuid.uuid4())
        doc = {
            **fields,
            "id": sid,
            "skill_id": fields.get("skill_id") or sid,
            "version": int(fields.get("version") or 1),
            "created_at": now,
            "updated_at": now,
        }
        await self._skills.insert_one(dict(doc))
        await self._versions.insert_one(
            {
                "id": str(uuid.uuid4()),
                "skill_id": sid,
                "version_number": doc["version"],
                "snapshot": copy.deepcopy(_clean_doc(doc)),
                "change_note": change_note,
                "created_at": now,
            }
        )
        return doc

    async def get_skill(self, skill_id: str) -> dict[str, Any]:
        doc = await self._skills.find_one({"id": skill_id})
        if not doc:
            raise NotFoundError("CreativeSkill", skill_id)
        return _clean_doc(doc)

    async def list_skills(
        self,
        *,
        status: str | None = None,
        query: str | None = None,
        reference_id: str | None = None,
    ) -> list[dict[str, Any]]:
        flt: dict[str, Any] = {}
        if status:
            flt["validation_status"] = status
        q = (query or "").strip().lower()
        items: list[dict[str, Any]] = []
        async for doc in self._skills.find(flt).sort("updated_at", -1):
            if reference_id:
                refs = doc.get("source_references") or []
                if not any(r.get("reference_id") == reference_id for r in refs):
                    continue
            if q:
                hay = " ".join(
                    [
                        str(doc.get("name", "")),
                        str(doc.get("description", "")),
                        str(doc.get("visual_style", "")),
                        str(doc.get("camera_language", "")),
                    ]
                ).lower()
                if q not in hay:
                    continue
            items.append(_clean_doc(doc))
        return items

    async def list_versions(self, skill_id: str) -> list[dict[str, Any]]:
        await self.get_skill(skill_id)
        versions: list[dict[str, Any]] = []
        async for doc in self._versions.find({"skill_id": skill_id}).sort("version_number", -1):
            clean = _clean_doc(doc)
            clean["snapshot"] = _clean_doc(clean.get("snapshot") or {})
            versions.append(clean)
        return versions

    async def update_skill(
        self,
        skill_id: str,
        updates: dict[str, Any],
        *,
        bump_version: bool,
        change_note: str = "Updated skill",
    ) -> dict[str, Any]:
        cur = await self.get_skill(skill_id)
        now = utc_now()
        new_version = int(cur.get("version") or 1) + (1 if bump_version else 0)
        merged_updates = {
            **updates,
            "version": new_version,
            "updated_at": now,
        }
        await self._skills.update_one({"id": skill_id}, {"$set": merged_updates})
        updated = await self.get_skill(skill_id)
        if bump_version:
            await self._versions.insert_one(
                {
                    "id": str(uuid.uuid4()),
                    "skill_id": skill_id,
                    "version_number": new_version,
                    "snapshot": copy.deepcopy(updated),
                    "change_note": change_note,
                    "created_at": now,
                }
            )
        return updated
