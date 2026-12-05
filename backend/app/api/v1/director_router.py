"""API routes for Autonomous AI Director (Phase 6) and Quality Evaluation (Phase 8)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.core.artifacts import ProjectArtifactStore
from app.providers.executor import ProviderExecutor
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.director_repo import DirectorRepository
from app.repositories.metadata_repo import MetadataRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.autopilot import AutopilotRequest
from app.schemas.director import (
    DirectorPlanApproveRequest,
    DirectorPlanRequest,
    DirectorPlanResponse,
    QualityEvaluateRequest,
    QualityEvaluationResponse,
    RegenerateScenesRequest,
)
from app.services.autopilot_service import AutopilotService
from app.services.director_service import AIDirectorService
from app.services.quality_evaluation_service import QualityEvaluationService

director_router = APIRouter(tags=["director", "quality"])


def get_director_service(request: Request) -> AIDirectorService:
    settings = request.app.state.settings
    db = request.app.state.db
    storage = request.app.state.storage
    registry = request.app.state.provider_registry
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return AIDirectorService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        skill_repo=SkillRepository(db),
        director_repo=DirectorRepository(db),
        executor=executor,
        artifacts=ProjectArtifactStore(storage),
    )


def get_quality_service(request: Request) -> QualityEvaluationService:
    settings = request.app.state.settings
    db = request.app.state.db
    storage = request.app.state.storage
    registry = request.app.state.provider_registry
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return QualityEvaluationService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        sb_repo=StoryboardRepository(db),
        asset_repo=AssetRepository(db),
        render_repo=RenderRepository(db),
        director_repo=DirectorRepository(db),
        skill_repo=SkillRepository(db),
        executor=executor,
        registry=registry,
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
        media_engine=getattr(request.app.state, "reference_media_engine", None),
    )


def get_autopilot_service_dep(request: Request) -> AutopilotService:
    settings = request.app.state.settings
    db = request.app.state.db
    storage = request.app.state.storage
    registry = request.app.state.provider_registry
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return AutopilotService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        rs_repo=ResearchScriptRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        sb_repo=StoryboardRepository(db),
        asset_repo=AssetRepository(db),
        render_repo=RenderRepository(db),
        meta_repo=MetadataRepository(db),
        executor=executor,
        artifacts=ProjectArtifactStore(storage),
        image_adapter_factory=getattr(request.app.state, "image_adapter_factory", None),
        video_adapter_factory=getattr(request.app.state, "video_adapter_factory", None),
        voice_adapter_factory=getattr(request.app.state, "voice_adapter_factory", None),
        transcription_adapter_factory=getattr(
            request.app.state, "transcription_adapter_factory", None
        ),
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
        blender_runner=getattr(request.app.state, "blender_runner", None),
        remotion_runner=getattr(request.app.state, "remotion_runner", None),
        web_fetcher=getattr(request.app.state, "web_fetcher", None),
        director_repo=DirectorRepository(db),
        skill_repo=SkillRepository(db),
        registry=registry,
    )


DirectorServiceDep = Annotated[AIDirectorService, Depends(get_director_service)]
QualityServiceDep = Annotated[QualityEvaluationService, Depends(get_quality_service)]
AutopilotServiceDep = Annotated[AutopilotService, Depends(get_autopilot_service_dep)]


@director_router.post(
    "/director/plan",
    response_model=DirectorPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_director_plan(
    payload: DirectorPlanRequest, service: DirectorServiceDep
) -> DirectorPlanResponse:
    return await service.generate_plan(payload)


@director_router.get("/director/plans/{plan_id}", response_model=DirectorPlanResponse)
async def get_director_plan(plan_id: str, service: DirectorServiceDep) -> DirectorPlanResponse:
    return await service.get_plan(plan_id)


@director_router.get(
    "/projects/{project_id}/director-plan",
    response_model=DirectorPlanResponse | None,
)
async def get_project_director_plan(
    project_id: str, service: DirectorServiceDep
) -> DirectorPlanResponse | None:
    return await service.get_project_plan(project_id)


@director_router.post(
    "/director/plans/{plan_id}/approve",
    response_model=DirectorPlanResponse,
)
async def approve_director_plan(
    plan_id: str,
    payload: DirectorPlanApproveRequest,
    director_service: DirectorServiceDep,
    autopilot_service: AutopilotServiceDep,
) -> DirectorPlanResponse:
    approved = await director_service.approve_plan(plan_id, payload)
    if payload.approve and payload.start_autopilot:
        await autopilot_service.start_autopilot(
            approved.project_id,
            AutopilotRequest(
                youtube_trend_strategy=False,
                preview_only=payload.preview_only,
                override_budget=payload.override_budget,
                director_plan_id=approved.id,
            ),
        )
    return approved


@director_router.post(
    "/projects/{project_id}/quality-evaluate",
    response_model=QualityEvaluationResponse,
)
async def evaluate_project_quality(
    project_id: str,
    service: QualityServiceDep,
    payload: QualityEvaluateRequest | None = None,
) -> QualityEvaluationResponse:
    return await service.evaluate_project(project_id, payload)


@director_router.get(
    "/projects/{project_id}/quality-evaluations",
    response_model=list[QualityEvaluationResponse],
)
async def list_project_quality_evaluations(
    project_id: str, service: QualityServiceDep
) -> list[QualityEvaluationResponse]:
    docs = await service._director_repo.list_project_evaluations(project_id)
    return [QualityEvaluationResponse(**d) for d in docs]


@director_router.post(
    "/quality-evaluations/{evaluation_id}/regenerate-scenes",
    response_model=QualityEvaluationResponse,
)
async def regenerate_flagged_scenes(
    evaluation_id: str,
    payload: RegenerateScenesRequest,
    quality_service: QualityServiceDep,
    autopilot_service: AutopilotServiceDep,
) -> QualityEvaluationResponse:
    return await quality_service.regenerate_flagged_scenes(
        evaluation_id,
        payload,
        regenerate_fn=autopilot_service.regenerate_scenes_and_rerender,
    )


@director_router.post(
    "/quality-evaluations/{evaluation_id}/apply-feedback",
    response_model=QualityEvaluationResponse,
)
async def apply_quality_skill_feedback(
    evaluation_id: str, service: QualityServiceDep
) -> QualityEvaluationResponse:
    return await service.apply_skill_feedback(evaluation_id)
