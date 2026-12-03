"""Phase 1 Pipeline state machine, artifact management, and stage resumability."""

from __future__ import annotations

import logging
from typing import Any

from app.core.artifacts import ProjectArtifactStore
from app.core.exceptions import BudgetExceededError, StudioError
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import GenerationStatus, ProductionMode, ProductionStage, utc_now
from app.schemas.pipeline import (
    ArtifactContentResponse,
    ArtifactInfoResponse,
    ArtifactListResponse,
    FeedbackCreateRequest,
    PipelineResumeRequest,
    PipelineStageTransitionRequest,
    PipelineStatusResponse,
    StageExecutionRecord,
    stages_for_mode,
)
from app.services.project_service import _aggregate_costs

logger = logging.getLogger(__name__)


_PIPELINE_TO_PROJECT_STAGE: dict[str, str] = {
    "research": ProductionStage.RESEARCH.value,
    "script": ProductionStage.SCRIPT.value,
    "characters": ProductionStage.CHARACTERS.value,
    "voice": ProductionStage.AUDIO.value,
    "alignment": ProductionStage.AUDIO.value,
    "audio_upload": ProductionStage.AUDIO.value,
    "storyboard": ProductionStage.STORYBOARD.value,
    "approval": ProductionStage.STORYBOARD.value,
    "visuals": ProductionStage.ASSETS.value,
    "remotion_codegen": ProductionStage.ASSETS.value,
    "composition": ProductionStage.RENDER.value,
    "render": ProductionStage.RENDER.value,
    "export": ProductionStage.COMPLETED.value,
}


def _map_project_stage_and_status(
    *, current_stage: str, overall_status: str
) -> tuple[str, str]:
    if overall_status == "completed":
        return ProductionStage.COMPLETED.value, GenerationStatus.COMPLETED.value
    proj_stage = _PIPELINE_TO_PROJECT_STAGE.get(current_stage, ProductionStage.RESEARCH.value)
    if current_stage == "export" and overall_status != "completed":
        proj_stage = ProductionStage.RENDER.value
    if overall_status == "failed":
        proj_status = GenerationStatus.FAILED.value
    elif overall_status == "cancelled":
        proj_status = GenerationStatus.CANCELLED.value
    elif overall_status == current_stage and overall_status not in {"draft"}:
        proj_status = GenerationStatus.RUNNING.value
    else:
        proj_status = GenerationStatus.DRAFT.value
    return proj_stage, proj_status


class PipelineService:
    """Manages stage-based pipeline state, logs, resume from failure, and artifacts."""

    def __init__(
        self,
        *,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        artifacts: ProjectArtifactStore,
    ) -> None:
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._artifacts = artifacts

    def _ensure_status_doc(self, project: dict[str, Any]) -> dict[str, Any]:
        pid = project["id"]
        order = stages_for_mode(project.get("production_mode"))
        status_doc = self._artifacts.load_status(pid)
        if status_doc is None:
            status_doc = self._artifacts.init_project_artifacts(
                project_doc=project,
                stages_order=order,
            )
        return status_doc

    async def _build_response(
        self, project: dict[str, Any], status_doc: dict[str, Any]
    ) -> PipelineStatusResponse:
        pid = project["id"]
        order = stages_for_mode(project.get("production_mode"))
        costs = await self._project_repo.list_project_costs(pid)
        est, act, by_prov, by_mod = _aggregate_costs(costs)
        self._artifacts.sync_cost(
            project_id=pid,
            max_budget_usd=project.get("max_budget_usd"),
            estimated_total_usd=est,
            actual_total_usd=act,
            by_provider=by_prov,
            by_model=by_mod,
            records=costs,
        )

        raw_stages = status_doc.get("stages") or {}
        stage_records = {
            st: StageExecutionRecord(
                **{"stage": st, "status": "pending", **(raw_stages.get(st) or {})}
            )
            for st in order
        }
        artifacts = [ArtifactInfoResponse(**item) for item in self._artifacts.list_artifacts(pid)]
        failed_stage = status_doc.get("failed_stage")
        overall = status_doc.get("overall_status", "draft")
        can_resume = bool(
            failed_stage
            or overall in {"failed", "cancelled"}
            or status_doc.get("last_completed_stage") is not None
        )
        return PipelineStatusResponse(
            project_id=pid,
            production_mode=project.get("production_mode", ProductionMode.DOCUMENTARY.value),
            overall_status=overall,
            current_stage=status_doc.get("current_stage", order[0]),
            last_completed_stage=status_doc.get("last_completed_stage"),
            failed_stage=failed_stage,
            retry_count=int(status_doc.get("retry_count") or 0),
            can_resume=can_resume and overall != "completed",
            stages_order=list(order),
            stages=stage_records,
            artifacts=artifacts,
            max_budget_usd=project.get("max_budget_usd"),
            spent_usd=act,
            updated_at=status_doc.get("updated_at"),
        )

    async def get_pipeline_status(self, project_id: str) -> PipelineStatusResponse:
        project = await self._project_repo.get_project(project_id)
        status_doc = self._ensure_status_doc(project)
        return await self._build_response(project, status_doc)

    async def transition_stage(
        self, project_id: str, payload: PipelineStageTransitionRequest
    ) -> PipelineStatusResponse:
        project = await self._project_repo.get_project(project_id)
        order = stages_for_mode(project.get("production_mode"))
        if payload.stage not in order:
            raise StudioError(
                f"Stage '{payload.stage}' is not valid for mode '{project.get('production_mode', 'documentary')}'.",
                code="INVALID_PIPELINE_STAGE",
                status_code=422,
                recovery_hint=f"Valid stages: {', '.join(order)}",
            )

        status_doc = self._ensure_status_doc(project)
        stages = status_doc.setdefault("stages", {})
        rec = dict(
            stages.get(payload.stage)
            or {"stage": payload.stage, "status": "pending", "retry_count": 0}
        )
        now_iso = utc_now().isoformat()

        if payload.status == "running":
            if rec.get("status") == "failed":
                rec["retry_count"] = int(rec.get("retry_count") or 0) + 1
                status_doc["retry_count"] = int(status_doc.get("retry_count") or 0) + 1
            rec["started_at"] = rec.get("started_at") or now_iso
            rec["error_message"] = None
            status_doc["overall_status"] = payload.stage
            status_doc["current_stage"] = payload.stage
            status_doc["failed_stage"] = None
        elif payload.status == "completed":
            rec["started_at"] = rec.get("started_at") or now_iso
            rec["completed_at"] = now_iso
            rec["error_message"] = None
            if payload.artifact_name:
                rec["artifact_path"] = payload.artifact_name
            status_doc["last_completed_stage"] = payload.stage
            status_doc["failed_stage"] = None
            idx = order.index(payload.stage)
            if idx + 1 < len(order):
                status_doc["current_stage"] = order[idx + 1]
                status_doc["overall_status"] = "draft"
            else:
                status_doc["current_stage"] = payload.stage
                status_doc["overall_status"] = "completed"
        elif payload.status == "failed":
            rec["started_at"] = rec.get("started_at") or now_iso
            rec["error_message"] = payload.error_message or "Stage failed."
            status_doc["overall_status"] = "failed"
            status_doc["current_stage"] = payload.stage
            status_doc["failed_stage"] = payload.stage
        elif payload.status == "cancelled":
            rec["error_message"] = payload.error_message or "Cancelled by user."
            status_doc["overall_status"] = "cancelled"
        else:
            rec["status"] = "pending"

        rec["status"] = payload.status
        stages[payload.stage] = rec
        status_doc["updated_at"] = now_iso
        self._artifacts.save_status(project_id, status_doc)
        proj_stage, proj_status = _map_project_stage_and_status(
            current_stage=status_doc.get("current_stage", order[0]),
            overall_status=status_doc.get("overall_status", "draft"),
        )
        await self._project_repo.update_stage_status(
            project_id, current_stage=proj_stage, status=proj_status
        )
        self._artifacts.append_log(
            project_id,
            f"Stage '{payload.stage}' -> {payload.status}"
            + (f" ({payload.error_message})" if payload.error_message else ""),
        )
        logger.info("[Pipeline][%s] %s -> %s", project_id[:8], payload.stage, payload.status)
        return await self._build_response(project, status_doc)

    async def resume_pipeline(
        self, project_id: str, payload: PipelineResumeRequest
    ) -> PipelineStatusResponse:
        project = await self._project_repo.get_project(project_id)
        order = stages_for_mode(project.get("production_mode"))
        status_doc = self._ensure_status_doc(project)
        stages = status_doc.get("stages") or {}

        target = payload.from_stage or status_doc.get("failed_stage")
        if not target:
            last_done = status_doc.get("last_completed_stage")
            if last_done and last_done in order:
                idx = order.index(last_done)
                target = order[min(idx + 1, len(order) - 1)]
            else:
                target = status_doc.get("current_stage") or order[0]

        if target not in order:
            raise StudioError(
                f"Cannot resume unknown stage '{target}'.",
                code="INVALID_PIPELINE_STAGE",
                status_code=422,
            )

        rec = dict(stages.get(target) or {"stage": target, "status": "pending", "retry_count": 0})
        if payload.reset_retry_counter:
            rec["retry_count"] = 0
        else:
            rec["retry_count"] = int(rec.get("retry_count") or 0) + 1
            status_doc["retry_count"] = int(status_doc.get("retry_count") or 0) + 1

        rec["status"] = "pending"
        rec["error_message"] = None
        stages[target] = rec
        status_doc["stages"] = stages
        status_doc["current_stage"] = target
        status_doc["failed_stage"] = None
        status_doc["overall_status"] = "draft"
        status_doc["updated_at"] = utc_now().isoformat()
        self._artifacts.save_status(project_id, status_doc)
        proj_stage, proj_status = _map_project_stage_and_status(
            current_stage=target,
            overall_status="draft",
        )
        await self._project_repo.update_stage_status(
            project_id, current_stage=proj_stage, status=proj_status
        )
        self._artifacts.append_log(
            project_id,
            f"Resumed pipeline at stage '{target}' (completed upstream stages preserved).",
        )
        logger.info("[Pipeline][%s] Resuming at stage '%s'", project_id[:8], target)
        return await self._build_response(project, status_doc)

    async def check_project_budget(self, project_id: str, override_budget: bool = False) -> None:
        if override_budget:
            return
        project = await self._project_repo.get_project(project_id)
        limit = project.get("max_budget_usd")
        if limit is None or float(limit) <= 0:
            return
        costs = await self._project_repo.list_project_costs(project_id)
        _, actual, _, _ = _aggregate_costs(costs)
        if actual >= float(limit):
            raise BudgetExceededError(actual, float(limit))

    async def list_artifacts(self, project_id: str) -> ArtifactListResponse:
        await self._project_repo.get_project(project_id)
        items = [
            ArtifactInfoResponse(**item) for item in self._artifacts.list_artifacts(project_id)
        ]
        return ArtifactListResponse(project_id=project_id, items=items, total=len(items))

    async def get_artifact(self, project_id: str, artifact_name: str) -> ArtifactContentResponse:
        await self._project_repo.get_project(project_id)
        content, ctype = self._artifacts.read_artifact_text(project_id, artifact_name)
        return ArtifactContentResponse(
            project_id=project_id,
            name=artifact_name,
            content_type=ctype,
            content=content,
        )

    async def add_feedback(self, project_id: str, payload: FeedbackCreateRequest) -> dict[str, Any]:
        await self._project_repo.get_project(project_id)
        return self._artifacts.record_feedback(project_id, payload.model_dump(mode="json"))
