"""MongoDB repositories for Phase 2 research, sources, scripts, and versions."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class ResearchScriptRepository:
    """Data access for research_documents, sources, scripts, script_versions, and cost updates."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def save_research(
        self,
        *,
        project_id: str,
        doc_fields: dict[str, Any],
        sources: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        now = utc_now()
        research_id = str(uuid.uuid4())
        doc = {
            "id": research_id,
            "project_id": project_id,
            **doc_fields,
            "created_at": now,
            "updated_at": now,
        }
        source_docs = [
            {
                "id": str(uuid.uuid4()),
                "project_id": project_id,
                "research_id": research_id,
                **src,
                "is_verified": True,
                "created_at": now,
            }
            for src in sources
        ]
        try:
            await self._db.collection("research_documents").insert_one(doc)
            for sdoc in source_docs:
                await self._db.collection("sources").insert_one(sdoc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save research document.",
                details={"reason": type(exc).__name__},
            ) from exc
        return _clean_doc(doc), [_clean_doc(s) for s in source_docs]

    async def get_latest_research(
        self, project_id: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        try:
            cursor = (
                self._db.collection("research_documents")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            docs = [_clean_doc(d) async for d in cursor]
            if not docs:
                return None
            latest = docs[0]
            src_cursor = self._db.collection("sources").find(
                {"project_id": project_id, "research_id": latest["id"]}
            )
            sources = [_clean_doc(s) async for s in src_cursor]
            return latest, sources
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load research document.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def update_research(
        self,
        *,
        research_id: str,
        project_id: str,
        updates: dict[str, Any],
        replace_sources: list[dict[str, Any]] | None = None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        now = utc_now()
        updates["updated_at"] = now
        try:
            res = await self._db.collection("research_documents").update_one(
                {"id": research_id, "project_id": project_id},
                {"$set": updates},
            )
            if res.matched_count == 0:
                raise NotFoundError("ResearchDocument", research_id)
            if replace_sources is not None:
                await self._db.collection("sources").delete_many(
                    {"project_id": project_id, "research_id": research_id}
                )
                for src in replace_sources:
                    await self._db.collection("sources").insert_one(
                        {
                            "id": str(uuid.uuid4()),
                            "project_id": project_id,
                            "research_id": research_id,
                            **src,
                            "is_verified": True,
                            "created_at": now,
                        }
                    )
            result = await self.get_latest_research(project_id)
            assert result is not None
            return result
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update research document.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def save_script(
        self,
        *,
        project_id: str,
        script_fields: dict[str, Any],
        change_summary: str,
    ) -> dict[str, Any]:
        now = utc_now()
        script_id = str(uuid.uuid4())
        doc = {
            "id": script_id,
            "project_id": project_id,
            "current_version": 1,
            **script_fields,
            "created_at": now,
            "updated_at": now,
        }
        version_doc = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "script_id": script_id,
            "version_number": 1,
            "change_summary": change_summary,
            "title": doc["title"],
            "hook": doc["hook"],
            "sections": doc["sections"],
            "word_count": doc["word_count"],
            "estimated_duration_seconds": doc["estimated_duration_seconds"],
            "created_at": now,
        }
        try:
            await self._db.collection("scripts").insert_one(doc)
            await self._db.collection("script_versions").insert_one(version_doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save script.",
                details={"reason": type(exc).__name__},
            ) from exc
        return _clean_doc(doc)

    async def delete_project_research_and_scripts(self, project_id: str) -> None:
        """Drop research, sources and scripts so they are rewritten (review feedback on facts)."""
        try:
            for name in ("sources", "research_documents", "scripts"):
                await self._db.collection(name).delete_many({"project_id": project_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to clear research and script.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_latest_script(self, project_id: str) -> dict[str, Any] | None:
        try:
            cursor = (
                self._db.collection("scripts")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            docs = [_clean_doc(d) async for d in cursor]
            return docs[0] if docs else None
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to fetch script.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def update_script_with_version(
        self,
        *,
        script_id: str,
        project_id: str,
        updates: dict[str, Any],
        new_version_number: int,
        change_summary: str,
    ) -> dict[str, Any]:
        now = utc_now()
        updates["updated_at"] = now
        updates["current_version"] = new_version_number
        try:
            res = await self._db.collection("scripts").update_one(
                {"id": script_id, "project_id": project_id},
                {"$set": updates},
            )
            if res.matched_count == 0:
                raise NotFoundError("Script", script_id)
            updated = await self._db.collection("scripts").find_one({"id": script_id})
            assert updated is not None
            version_doc = {
                "id": str(uuid.uuid4()),
                "project_id": project_id,
                "script_id": script_id,
                "version_number": new_version_number,
                "change_summary": change_summary,
                "title": updated["title"],
                "hook": updated["hook"],
                "sections": updated["sections"],
                "word_count": updated["word_count"],
                "estimated_duration_seconds": updated["estimated_duration_seconds"],
                "created_at": now,
            }
            await self._db.collection("script_versions").insert_one(version_doc)
            return _clean_doc(updated)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update script.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def list_script_versions(self, project_id: str, script_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("script_versions")
                .find({"project_id": project_id, "script_id": script_id})
                .sort("version_number", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load script versions.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def get_script_version(
        self, project_id: str, script_id: str, version_number: int
    ) -> dict[str, Any]:
        try:
            doc = await self._db.collection("script_versions").find_one(
                {
                    "project_id": project_id,
                    "script_id": script_id,
                    "version_number": version_number,
                }
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load script version.",
                details={"reason": type(exc).__name__},
            ) from exc
        if doc is None:
            raise NotFoundError("ScriptVersion", f"v{version_number}")
        return _clean_doc(doc)

    async def record_cost_and_stage(
        self,
        *,
        project_id: str,
        provider: str,
        model: str,
        task_type: str,
        input_units: int,
        output_units: int,
        estimated_cost_usd: float,
        new_stage: str | None = None,
    ) -> None:
        now = utc_now()
        cost_doc = {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "job_id": None,
            "provider": provider,
            "model": model,
            "task_type": task_type,
            "input_units": input_units,
            "output_units": output_units,
            "estimated_cost_usd": estimated_cost_usd,
            "actual_cost_usd": estimated_cost_usd,
            "created_at": now,
        }
        try:
            await self._db.collection("cost_records").insert_one(cost_doc)
            project = await self._db.collection("projects").find_one({"id": project_id})
            if project is not None:
                new_est = round(
                    float(project.get("estimated_cost_usd") or 0.0) + estimated_cost_usd, 6
                )
                new_act = round(
                    float(project.get("actual_cost_usd") or 0.0) + estimated_cost_usd, 6
                )
                patch: dict[str, Any] = {
                    "estimated_cost_usd": new_est,
                    "actual_cost_usd": new_act,
                    "updated_at": now,
                }
                if new_stage:
                    patch["current_stage"] = new_stage
                await self._db.collection("projects").update_one(
                    {"id": project_id}, {"$set": patch}
                )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to record AI cost.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def update_project_stage(self, project_id: str, stage: str) -> None:
        try:
            await self._db.collection("projects").update_one(
                {"id": project_id},
                {"$set": {"current_stage": stage, "updated_at": utc_now()}},
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update project stage.",
                details={"reason": type(exc).__name__},
            ) from exc
