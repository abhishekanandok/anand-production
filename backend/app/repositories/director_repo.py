"""MongoDB repository for AI Director plans and Quality Evaluation reports."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.exceptions import NotFoundError
from app.database import DatabaseBackend
from app.schemas.common import utc_now


class DirectorRepository:
    """Persists director_plans and quality_evaluations collections."""

    def __init__(self, db: DatabaseBackend) -> None:
        self._plans = db.collection("director_plans")
        self._evals = db.collection("quality_evaluations")

    async def create_plan(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            **fields,
            "id": fields.get("id") or str(uuid.uuid4()),
            "created_at": now,
            "updated_at": now,
        }
        await self._plans.insert_one(doc)
        return doc

    async def get_plan(self, plan_id: str) -> dict[str, Any]:
        doc = await self._plans.find_one({"id": plan_id})
        if not doc:
            raise NotFoundError("DirectorPlan", plan_id)
        return doc

    async def get_latest_plan_for_project(self, project_id: str) -> dict[str, Any] | None:
        async for doc in self._plans.find({"project_id": project_id}).sort("created_at", -1):
            return doc
        return None

    async def update_plan(self, plan_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        res = await self._plans.update_one(
            {"id": plan_id}, {"$set": {**updates, "updated_at": utc_now()}}
        )
        if res.matched_count == 0:
            raise NotFoundError("DirectorPlan", plan_id)
        return await self.get_plan(plan_id)

    async def create_evaluation(self, fields: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            **fields,
            "id": fields.get("id") or str(uuid.uuid4()),
            "created_at": now,
        }
        await self._evals.insert_one(doc)
        return doc

    async def get_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        doc = await self._evals.find_one({"id": evaluation_id})
        if not doc:
            raise NotFoundError("QualityEvaluation", evaluation_id)
        return doc

    async def update_evaluation(
        self, evaluation_id: str, updates: dict[str, Any]
    ) -> dict[str, Any]:
        res = await self._evals.update_one({"id": evaluation_id}, {"$set": updates})
        if res.matched_count == 0:
            raise NotFoundError("QualityEvaluation", evaluation_id)
        return await self.get_evaluation(evaluation_id)

    async def list_project_evaluations(self, project_id: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        async for doc in self._evals.find({"project_id": project_id}).sort("created_at", -1):
            items.append(doc)
        return items
