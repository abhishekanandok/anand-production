"""Domain services for project management and cost reporting."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore
from app.core.exceptions import NotFoundError, StudioError
from app.core.storage import StorageService
from app.repositories.skill_repo import SkillRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import GenerationStatus, ProductionMode
from app.schemas.cost import GlobalCostSummary, ProjectCostSummary
from app.schemas.pipeline import stages_for_mode
from app.schemas.project import (
    AssetResponse,
    CostRecordResponse,
    GenerationJobResponse,
    ProjectCreate,
    ProjectDetail,
    ProjectListResponse,
    ProjectSummary,
    ProjectUpdate,
)
from app.services.video_templates import find_template


def _aggregate_task_counts(jobs: list[dict]) -> tuple[int, int]:
    completed = sum(1 for j in jobs if j.get("status") == GenerationStatus.COMPLETED.value)
    pending = sum(
        1
        for j in jobs
        if j.get("status")
        in {
            GenerationStatus.PENDING.value,
            GenerationStatus.RUNNING.value,
            GenerationStatus.WAITING_FOR_APPROVAL.value,
        }
    )
    return completed, pending


class ProjectService:
    """Orchestrates project lifecycle across MongoDB and local storage."""

    def __init__(
        self,
        repo: ProjectRepository,
        storage: StorageService,
        artifacts: ProjectArtifactStore | None = None,
    ) -> None:
        self._repo = repo
        self._storage = storage
        self._artifacts = artifacts or ProjectArtifactStore(storage)

    async def create_project(
        self, payload: ProjectCreate, header_idempotency_key: str | None = None
    ) -> tuple[ProjectDetail, bool]:
        idempotency_key = (header_idempotency_key or payload.idempotency_key or "").strip() or None
        payload = self._apply_template(payload)
        await self._validate_style_skills(payload.style_skill_ids)
        self._storage.ensure_base_dirs()

        # Pre-allocate storage path relative to STORAGE_ROOT after project ID is created
        doc, created = await self._repo.create_project(
            payload, storage_dir="pending", idempotency_key=idempotency_key
        )
        project_dir = self._storage.ensure_project_dir(doc["id"])
        rel_dir = str(project_dir.relative_to(self._storage.root.parent))
        if doc.get("storage_dir") != rel_dir:
            doc["storage_dir"] = rel_dir

        if created:
            stages = stages_for_mode(doc.get("production_mode"))
            self._artifacts.init_project_artifacts(project_doc=doc, stages_order=stages)

        return (
            ProjectDetail(
                **{**doc, "completed_tasks": 0, "pending_tasks": 0},
                jobs=[],
                assets=[],
                cost_records=[],
            ),
            created,
        )

    async def list_projects(self) -> ProjectListResponse:
        docs = await self._repo.list_projects()
        items: list[ProjectSummary] = []
        for doc in docs:
            jobs = await self._repo.list_project_jobs(doc["id"])
            completed, pending = _aggregate_task_counts(jobs)
            items.append(
                ProjectSummary(
                    **doc,
                    completed_tasks=completed,
                    pending_tasks=pending,
                )
            )
        return ProjectListResponse(items=items, total=len(items))

    async def get_project(self, project_id: str) -> ProjectDetail:
        doc = await self._repo.get_project(project_id)
        jobs = await self._repo.list_project_jobs(project_id)
        assets = await self._repo.list_project_assets(project_id)
        costs = await self._repo.list_project_costs(project_id)
        completed, pending = _aggregate_task_counts(jobs)
        project_dir = self._storage.ensure_project_dir(project_id)
        doc["storage_dir"] = str(project_dir.relative_to(self._storage.root.parent))

        return ProjectDetail(
            **doc,
            completed_tasks=completed,
            pending_tasks=pending,
            jobs=[GenerationJobResponse(**j) for j in jobs],
            assets=[AssetResponse(**a) for a in assets],
            cost_records=[CostRecordResponse(**c) for c in costs],
        )

    @staticmethod
    def _apply_template(payload: ProjectCreate) -> ProjectCreate:
        """A template brings its own style unless the creator picked styles explicitly."""
        if not payload.template_id:
            return payload
        tpl = find_template(payload.template_id)
        if tpl is None:
            raise NotFoundError("VideoTemplate", payload.template_id)
        updates: dict[str, Any] = {}
        if not payload.style_skill_ids and tpl.style_skill_id:
            updates["style_skill_ids"] = [tpl.style_skill_id]
        if tpl.engine == "motion_graphics":
            updates["production_mode"] = ProductionMode.MOTION_GRAPHICS
        return payload.model_copy(update=updates) if updates else payload

    async def _validate_style_skills(self, skill_ids: list[str] | None) -> None:
        """Every chosen style skill must exist and must not be rejected."""
        if not skill_ids:
            return
        skill_repo = SkillRepository(self._repo._db)
        for sid in skill_ids:
            sk = await skill_repo.get_skill(sid)
            if sk.get("validation_status") == "rejected":
                raise StudioError(
                    f"Style skill '{sk.get('name', sid)}' was rejected and cannot be applied.",
                    code="SKILL_REJECTED",
                    status_code=422,
                    recovery_hint="Approve the skill in Style Studio or choose another one.",
                )

    async def update_project(self, project_id: str, payload: ProjectUpdate) -> ProjectDetail:
        if payload.template_id and find_template(payload.template_id) is None:
            raise NotFoundError("VideoTemplate", payload.template_id)
        await self._validate_style_skills(payload.style_skill_ids)
        await self._repo.update_project(project_id, payload)
        return await self.get_project(project_id)

    async def delete_project(self, project_id: str) -> None:
        await self._repo.delete_project(project_id)
        self._storage.delete_project_dir(project_id)


def _aggregate_costs(
    records: list[dict],
) -> tuple[float, float, dict[str, float], dict[str, float]]:
    estimated = 0.0
    actual = 0.0
    by_provider: dict[str, float] = defaultdict(float)
    by_model: dict[str, float] = defaultdict(float)

    for rec in records:
        est = float(rec.get("estimated_cost_usd") or 0.0)
        raw_actual = rec.get("actual_cost_usd")
        act = float(raw_actual if raw_actual is not None else est)
        estimated += est
        actual += act
        by_provider[rec["provider"]] += act
        by_model[rec["model"]] += act

    return (
        round(estimated, 6),
        round(actual, 6),
        {k: round(v, 6) for k, v in by_provider.items()},
        {k: round(v, 6) for k, v in by_model.items()},
    )


class CostService:
    """Aggregates estimated and actual AI generation costs against monthly budget."""

    def __init__(self, repo: ProjectRepository, settings: Settings) -> None:
        self._repo = repo
        self._settings = settings

    async def get_project_costs(self, project_id: str) -> ProjectCostSummary:
        await self._repo.get_project(project_id)
        records = await self._repo.list_project_costs(project_id)
        estimated, actual, by_provider, by_model = _aggregate_costs(records)

        return ProjectCostSummary(
            project_id=project_id,
            estimated_total_usd=estimated,
            actual_total_usd=actual,
            by_provider=by_provider,
            by_model=by_model,
            records=[CostRecordResponse(**r) for r in records],
        )

    async def get_global_summary(self) -> GlobalCostSummary:
        now = datetime.now(UTC)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        records = await self._repo.list_costs_since(month_start)
        est_total, act_total, by_provider, by_model = _aggregate_costs(records)

        budget = float(self._settings.monthly_budget_usd)
        remaining = max(0.0, budget - act_total)
        return GlobalCostSummary(
            cost_tracking_enabled=self._settings.enable_cost_tracking,
            monthly_budget_usd=round(budget, 2),
            current_month_estimated_usd=est_total,
            current_month_actual_usd=act_total,
            remaining_budget_usd=round(remaining, 6),
            budget_exceeded=act_total >= budget if budget > 0 else False,
            require_approval_before_expensive_generation=(
                self._settings.require_approval_before_expensive_generation
            ),
            by_provider=by_provider,
            by_model=by_model,
        )
