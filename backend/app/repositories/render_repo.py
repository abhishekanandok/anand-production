"""MongoDB repository for persistent render_jobs and exports."""

from __future__ import annotations

import uuid
from typing import Any

from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.database import DatabaseBackend
from app.repositories.studio_repo import _clean_doc
from app.schemas.common import utc_now


class RenderRepository:
    """Data access for render_jobs and exports collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._db = db

    async def create_render_job(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            **fields,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db.collection("render_jobs").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to create render job.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_render_job(self, job_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("render_jobs").find_one({"id": job_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load render job.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("RenderJob", job_id)
        return _clean_doc(doc)

    async def list_project_render_jobs(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("render_jobs")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list render jobs.", details={"reason": type(exc).__name__}
            ) from exc

    async def has_active_job(self, project_id: str) -> bool:
        jobs = await self.list_project_render_jobs(project_id)
        return any(j.get("status") in {"pending", "running"} for j in jobs)

    async def update_render_job(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        updates["updated_at"] = utc_now()
        try:
            res = await self._db.collection("render_jobs").update_one(
                {"id": job_id}, {"$set": updates}
            )
            if res.matched_count == 0:
                raise NotFoundError("RenderJob", job_id)
            return await self.get_render_job(job_id)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to update render job.", details={"reason": type(exc).__name__}
            ) from exc

    async def append_job_log(
        self, job_id: str, message: str, *, progress: int | None = None, stage: str | None = None
    ) -> None:
        job = await self.get_render_job(job_id)
        logs = list(job.get("logs") or [])
        logs.append(message)
        patch: dict[str, Any] = {"logs": logs}
        if progress is not None:
            patch["progress"] = progress
        if stage is not None:
            patch["current_stage"] = stage
        await self.update_render_job(job_id, patch)

    async def recover_interrupted_jobs(self) -> int:
        """Mark stale running/pending jobs from a prior process restart as failed-resumable."""
        recovered = 0
        try:
            for status_val in ("running", "pending"):
                cursor = self._db.collection("render_jobs").find({"status": status_val})
                docs = [_clean_doc(d) async for d in cursor]
                for doc in docs:
                    logs = list(doc.get("logs") or [])
                    logs.append("Interrupted by backend restart.")
                    await self.update_render_job(
                        doc["id"],
                        {
                            "status": "failed",
                            "error_message": (
                                "Render interrupted by application restart. "
                                "Use Resume to continue from saved scene renders."
                            ),
                            "logs": logs,
                        },
                    )
                    recovered += 1
        except PyMongoError:
            return recovered
        return recovered

    async def create_export(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "id": str(uuid.uuid4()),
            **fields,
            "created_at": now,
        }
        try:
            await self._db.collection("exports").insert_one(doc)
            return _clean_doc(doc)
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to save export record.", details={"reason": type(exc).__name__}
            ) from exc

    async def get_export(self, export_id: str) -> dict[str, Any]:
        try:
            doc = await self._db.collection("exports").find_one({"id": export_id})
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to load export.", details={"reason": type(exc).__name__}
            ) from exc
        if doc is None:
            raise NotFoundError("Export", export_id)
        return _clean_doc(doc)

    async def list_project_exports(self, project_id: str) -> list[dict[str, Any]]:
        try:
            cursor = (
                self._db.collection("exports")
                .find({"project_id": project_id})
                .sort("created_at", DESCENDING)
            )
            return [_clean_doc(d) async for d in cursor]
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to list exports.", details={"reason": type(exc).__name__}
            ) from exc
