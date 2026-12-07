"""Versioned API v1 routes for Phase 1 foundation."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, StreamingResponse

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore
from app.core.exceptions import DatabaseUnavailableError, NotFoundError
from app.core.storage import StorageService, sanitize_filename
from app.database import DatabaseBackend
from app.providers.executor import ProviderExecutor
from app.providers.registry import ProviderRegistry
from app.providers.resilience import QUOTA, seconds_until_quota_reset, unique_chain
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.meme_repo import MemeRepository
from app.repositories.metadata_repo import MetadataRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.shorts_repo import ShortsRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.repositories.voice_clone_repo import VoiceCloneRepository
from app.schemas.asset import (
    AnimateImageRequest,
    AssetApprovalRequest,
    AssetDetailResponse,
    AssetListResponse,
    GenerateVideoRequest,
    GenerateVisualRequest,
    LipSyncRequest,
)
from app.schemas.autopilot import AutopilotRequest, AutopilotStatusResponse, StoryboardReviewRequest
from app.schemas.blender_3d import (
    CharacterReferenceRequest,
    Render3DSceneRequest,
    TemplateCatalogResponse,
)
from app.schemas.character_dialogue import (
    BatchAudioGenerationResponse,
    CharacterCreate,
    CharacterListResponse,
    CharacterResponse,
    CharacterUpdate,
    DialogueCreate,
    DialogueListResponse,
    DialogueReorderRequest,
    DialogueResponse,
    DialoguesFromScriptRequest,
    DialogueUpdate,
    VoiceAlignRequest,
    VoiceListResponse,
    VoiceManifestResponse,
    VoicePreviewRequest,
    VoicePreviewResponse,
)
from app.schemas.cost import GlobalCostSummary, ProjectCostSummary
from app.schemas.meme import (
    CreateOriginalMemeRequest,
    MemeAssetListResponse,
    MemeAssetResponse,
    MemeCategory,
    MemeLicenseType,
    MemePlacementApprovalRequest,
    MemePlacementListResponse,
    MemePlacementResponse,
    MemeSuggestRequest,
)
from app.schemas.metadata import (
    AuditLogListResponse,
    MetadataGenerateRequest,
    MetadataUpdateRequest,
    PublishingMetadataResponse,
    ThumbnailGenerateRequest,
)
from app.schemas.pipeline import (
    ArtifactContentResponse,
    ArtifactListResponse,
    FeedbackCreateRequest,
    PipelineResumeRequest,
    PipelineStageTransitionRequest,
    PipelineStatusResponse,
)
from app.schemas.project import (
    ProjectCreate,
    ProjectDetail,
    ProjectListResponse,
    ProjectUpdate,
)
from app.schemas.project_context import (
    ProjectContextResponse,
    ReferenceImageResponse,
    WebKnowledgeResponse,
)
from app.schemas.provider import (
    ProvidersCapabilitiesResponse,
    ProvidersStatusResponse,
)
from app.schemas.remotion import RemotionRenderRequest, RemotionRenderResponse
from app.schemas.render import (
    ProjectRendersResponse,
    RenderJobResponse,
    RenderRequest,
)
from app.schemas.research import (
    ResearchDocumentResponse,
    ResearchGenerateRequest,
    ResearchUpdateRequest,
)
from app.schemas.script import (
    ScriptDocumentResponse,
    ScriptGenerateRequest,
    ScriptUpdateRequest,
    ScriptVersionListResponse,
    SectionTransformRequest,
)
from app.schemas.shorts import (
    ShortClipListResponse,
    ShortClipResponse,
    ShortsGenerateRequest,
    ShortUpdateRequest,
)
from app.schemas.storyboard import (
    SceneApprovalRequest,
    SceneCreateRequest,
    SceneLockRequest,
    SceneRegenerateRequest,
    SceneReorderRequest,
    SceneResponse,
    SceneUpdateRequest,
    StoryboardGenerateRequest,
    StoryboardResponse,
)
from app.schemas.voice_clone import VoiceClonePreviewRequest
from app.services.asset_service import AssetService
from app.services.autopilot_service import AutopilotService
from app.services.blender_3d_service import Blender3DService
from app.services.character_dialogue_service import CharacterDialogueService
from app.services.meme_service import MemeService
from app.services.metadata_service import MetadataService
from app.services.pipeline_service import PipelineService
from app.services.post_production import PostProductionService
from app.services.project_context import MAX_IMAGE_BYTES, ProjectContextService
from app.services.project_service import CostService, ProjectService
from app.services.remotion_service import RemotionService
from app.services.render_service import RenderService
from app.services.research_script_service import ResearchScriptService
from app.services.shorts_service import ShortsService
from app.services.storyboard_service import StoryboardService
from app.services.voice_clone_service import VoiceCloneService
from app.services.web_knowledge import WebKnowledgeService

router = APIRouter(prefix="/api/v1")


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_db_dep(request: Request) -> DatabaseBackend:
    return request.app.state.db


def get_storage_dep(request: Request) -> StorageService:
    return request.app.state.storage


def get_registry_dep(request: Request) -> ProviderRegistry:
    return request.app.state.provider_registry


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
DbDep = Annotated[DatabaseBackend, Depends(get_db_dep)]
StorageDep = Annotated[StorageService, Depends(get_storage_dep)]
RegistryDep = Annotated[ProviderRegistry, Depends(get_registry_dep)]


def get_project_service(db: DbDep, storage: StorageDep) -> ProjectService:
    return ProjectService(ProjectRepository(db), storage)


def get_cost_service(db: DbDep, settings: SettingsDep) -> CostService:
    return CostService(ProjectRepository(db), settings)


def get_research_script_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> ResearchScriptService:
    project_repo = ProjectRepository(db)
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return ResearchScriptService(
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        cost_service=CostService(project_repo, settings),
        executor=executor,
        settings=settings,
        artifacts=ProjectArtifactStore(storage),
    )


def get_character_dialogue_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> CharacterDialogueService:
    project_repo = ProjectRepository(db)
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    voice_factory = getattr(request.app.state, "voice_adapter_factory", None)
    return CharacterDialogueService(
        settings=settings,
        storage=storage,
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        cost_service=CostService(project_repo, settings),
        executor=executor,
        voice_adapter_factory=voice_factory,
        artifacts=ProjectArtifactStore(storage),
        transcription_adapter_factory=getattr(
            request.app.state, "transcription_adapter_factory", None
        ),
        voice_clone_client=getattr(request.app.state, "voice_clone_client", None),
    )


def get_storyboard_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> StoryboardService:
    project_repo = ProjectRepository(db)
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return StoryboardService(
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        sb_repo=StoryboardRepository(db),
        cost_service=CostService(project_repo, settings),
        executor=executor,
        artifacts=ProjectArtifactStore(storage),
    )


def get_asset_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> AssetService:
    project_repo = ProjectRepository(db)
    return AssetService(
        settings=settings,
        storage=storage,
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        asset_repo=AssetRepository(db),
        cost_service=CostService(project_repo, settings),
        image_adapter_factory=getattr(request.app.state, "image_adapter_factory", None),
        video_adapter_factory=getattr(request.app.state, "video_adapter_factory", None),
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
        cd_repo=CharacterDialogueRepository(db),
        lipsync_adapter_factory=getattr(request.app.state, "lipsync_adapter_factory", None),
    )


def get_blender_3d_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> Blender3DService:
    return Blender3DService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        asset_repo=AssetRepository(db),
        blender_runner=getattr(request.app.state, "blender_runner", None),
        image_adapter_factory=getattr(request.app.state, "image_adapter_factory", None),
        artifacts=ProjectArtifactStore(storage),
    )


def get_remotion_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> RemotionService:
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return RemotionService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        asset_repo=AssetRepository(db),
        executor=executor,
        artifacts=ProjectArtifactStore(storage),
        remotion_runner=getattr(request.app.state, "remotion_runner", None),
    )


def get_meme_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> MemeService:
    project_repo = ProjectRepository(db)
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return MemeService(
        settings=settings,
        storage=storage,
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        meme_repo=MemeRepository(db),
        cost_service=CostService(project_repo, settings),
        executor=executor,
    )


def get_render_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> RenderService:
    return RenderService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        asset_repo=AssetRepository(db),
        render_repo=RenderRepository(db),
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
    )


def get_shorts_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> ShortsService:
    project_repo = ProjectRepository(db)
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return ShortsService(
        settings=settings,
        storage=storage,
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        sb_repo=StoryboardRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        asset_repo=AssetRepository(db),
        render_repo=RenderRepository(db),
        shorts_repo=ShortsRepository(db),
        cost_service=CostService(project_repo, settings),
        executor=executor,
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
    )


def get_metadata_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> MetadataService:
    project_repo = ProjectRepository(db)
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return MetadataService(
        settings=settings,
        storage=storage,
        project_repo=project_repo,
        rs_repo=ResearchScriptRepository(db),
        asset_repo=AssetRepository(db),
        meta_repo=MetadataRepository(db),
        cost_service=CostService(project_repo, settings),
        executor=executor,
        image_adapter_factory=getattr(request.app.state, "image_adapter_factory", None),
    )


def get_pipeline_service(db: DbDep, storage: StorageDep) -> PipelineService:
    return PipelineService(
        project_repo=ProjectRepository(db),
        rs_repo=ResearchScriptRepository(db),
        artifacts=ProjectArtifactStore(storage),
    )


def get_autopilot_service(
    request: Request,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    registry: RegistryDep,
) -> AutopilotService:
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
        music_adapter_factory=getattr(request.app.state, "music_adapter_factory", None),
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
        blender_runner=getattr(request.app.state, "blender_runner", None),
        remotion_runner=getattr(request.app.state, "remotion_runner", None),
        web_fetcher=getattr(request.app.state, "web_fetcher", None),
    )


ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]
CostServiceDep = Annotated[CostService, Depends(get_cost_service)]
PipelineServiceDep = Annotated[PipelineService, Depends(get_pipeline_service)]
AutopilotServiceDep = Annotated[AutopilotService, Depends(get_autopilot_service)]
ResearchScriptServiceDep = Annotated[ResearchScriptService, Depends(get_research_script_service)]
CharacterDialogueServiceDep = Annotated[
    CharacterDialogueService, Depends(get_character_dialogue_service)
]
StoryboardServiceDep = Annotated[StoryboardService, Depends(get_storyboard_service)]
AssetServiceDep = Annotated[AssetService, Depends(get_asset_service)]
Blender3DServiceDep = Annotated[Blender3DService, Depends(get_blender_3d_service)]
RemotionServiceDep = Annotated[RemotionService, Depends(get_remotion_service)]
MemeServiceDep = Annotated[MemeService, Depends(get_meme_service)]
RenderServiceDep = Annotated[RenderService, Depends(get_render_service)]
ShortsServiceDep = Annotated[ShortsService, Depends(get_shorts_service)]
MetadataServiceDep = Annotated[MetadataService, Depends(get_metadata_service)]


@router.get("/health", tags=["system"])
async def health_check(settings: SettingsDep, db: DbDep) -> dict:
    db_ok = await db.ping()
    if not db_ok:
        raise DatabaseUnavailableError(
            "Cloud MongoDB is unreachable.",
            recovery_hint="Check MONGODB_URI in .env and verify Atlas network connectivity.",
        )
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "environment": settings.app_env,
        "database": {"type": "mongodb", "connected": True, "db_name": settings.mongodb_db_name},
    }


@router.post("/projects", response_model=ProjectDetail, tags=["projects"])
async def create_project(
    payload: ProjectCreate,
    response: Response,
    service: ProjectServiceDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ProjectDetail:
    project, created = await service.create_project(payload, idempotency_key)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return project


@router.get("/projects", response_model=ProjectListResponse, tags=["projects"])
async def list_projects(service: ProjectServiceDep) -> ProjectListResponse:
    return await service.list_projects()


@router.get("/projects/{project_id}", response_model=ProjectDetail, tags=["projects"])
async def get_project(project_id: str, service: ProjectServiceDep) -> ProjectDetail:
    return await service.get_project(project_id)


@router.put("/projects/{project_id}", response_model=ProjectDetail, tags=["projects"])
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    service: ProjectServiceDep,
) -> ProjectDetail:
    return await service.update_project(project_id, payload)


@router.delete(
    "/projects/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["projects"],
)
async def delete_project(project_id: str, service: ProjectServiceDep) -> Response:
    await service.delete_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/providers/status", response_model=ProvidersStatusResponse, tags=["providers"])
async def get_providers_status(
    settings: SettingsDep,
    registry: RegistryDep,
) -> ProvidersStatusResponse:
    return ProvidersStatusResponse(
        default_provider=settings.default_ai_provider,
        tasks=registry.get_all_task_statuses(),
        system_tools=registry.check_system_tools(),
    )


@router.get("/providers/model-chains", tags=["providers"])
async def get_model_chains(settings: SettingsDep) -> dict:
    """Each task's Gemini model chain with live quota state: limits, today's count in this
    server, and which models are skipped (out of daily quota) and for how long."""
    chains = {
        "text": unique_chain(settings.text_model, settings.text_fallback_models),
        "research": unique_chain(settings.research_model, settings.text_fallback_models),
        "voice": unique_chain(settings.voice_model, settings.voice_fallback_models),
        "image": unique_chain(settings.image_model, settings.image_fallback_models),
        "video": unique_chain(settings.video_model, settings.video_fallback_models),
        "music": unique_chain(settings.music_model, settings.music_fallback_models),
        "transcription": unique_chain(
            settings.transcription_model, settings.transcription_fallback_models
        ),
    }
    return {
        "quota_resets_in_seconds": round(seconds_until_quota_reset()),
        "chains": {task: QUOTA.snapshot(models) for task, models in chains.items()},
    }


@router.get(
    "/providers/capabilities",
    response_model=ProvidersCapabilitiesResponse,
    tags=["providers"],
)
async def get_providers_capabilities(
    registry: RegistryDep,
) -> ProvidersCapabilitiesResponse:
    return ProvidersCapabilitiesResponse(providers=registry.list_capabilities())


@router.get("/costs/summary", response_model=GlobalCostSummary, tags=["costs"])
async def get_global_costs(service: CostServiceDep) -> GlobalCostSummary:
    return await service.get_global_summary()


@router.get(
    "/projects/{project_id}/costs",
    response_model=ProjectCostSummary,
    tags=["costs"],
)
async def get_project_costs(project_id: str, service: CostServiceDep) -> ProjectCostSummary:
    return await service.get_project_costs(project_id)


# --- Autonomous YouTube-Trending Autopilot ---


@router.post(
    "/projects/{project_id}/autopilot",
    response_model=AutopilotStatusResponse,
    tags=["pipeline", "autopilot"],
)
async def start_project_autopilot(
    project_id: str,
    service: AutopilotServiceDep,
    payload: AutopilotRequest | None = None,
) -> AutopilotStatusResponse:
    return await service.start_autopilot(project_id, payload or AutopilotRequest())


@router.post(
    "/projects/{project_id}/autopilot/stop",
    response_model=AutopilotStatusResponse,
    tags=["pipeline", "autopilot"],
)
async def stop_project_autopilot(
    project_id: str, service: AutopilotServiceDep
) -> AutopilotStatusResponse:
    """Stop production now; finished work is kept and Resume continues from the same step."""
    return await service.stop_autopilot(project_id)


@router.post(
    "/projects/{project_id}/storyboard/review",
    response_model=AutopilotStatusResponse,
    tags=["pipeline", "autopilot"],
)
async def review_project_storyboard(
    project_id: str,
    payload: StoryboardReviewRequest,
    service: AutopilotServiceDep,
) -> AutopilotStatusResponse:
    """Approve the shot plan autopilot paused at, or send feedback to revise it."""
    return await service.review_storyboard(project_id, payload)


@router.get(
    "/projects/{project_id}/autopilot",
    response_model=AutopilotStatusResponse,
    tags=["pipeline", "autopilot"],
)
async def get_project_autopilot_status(
    project_id: str,
    service: AutopilotServiceDep,
) -> AutopilotStatusResponse:
    return service.get_status(project_id)


@router.get(
    "/projects/{project_id}/autopilot/stream",
    tags=["pipeline", "autopilot"],
)
async def stream_project_autopilot_status(
    project_id: str,
    request: Request,
    service: AutopilotServiceDep,
) -> StreamingResponse:
    async def _event_stream():
        initial = service.get_status(project_id)
        yield f"data: {json.dumps(initial.model_dump(mode='json'))}\n\n"
        if initial.status in {"idle", "completed", "failed"}:
            return
        async with service.subscribe_updates(project_id) as queue:
            while not await request.is_disconnected():
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(item.model_dump(mode='json'))}\n\n"
                if item.status in {"completed", "failed"}:
                    return

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/autopilot/active",
    response_model=list[AutopilotStatusResponse],
    tags=["pipeline", "autopilot"],
)
async def list_active_autopilot_jobs(
    service: AutopilotServiceDep,
) -> list[AutopilotStatusResponse]:
    return service.list_active_statuses()


@router.get(
    "/autopilot/stream",
    tags=["pipeline", "autopilot"],
)
async def stream_all_autopilot_updates(
    request: Request,
    service: AutopilotServiceDep,
) -> StreamingResponse:
    async def _event_stream():
        initial = [s.model_dump(mode="json") for s in service.list_active_statuses()]
        yield f"event: snapshot\ndata: {json.dumps(initial)}\n\n"
        async with service.subscribe_updates(None) as queue:
            while not await request.is_disconnected():
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"event: update\ndata: {json.dumps(item.model_dump(mode='json'))}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- Phase 2: Research & Script Generation ---


@router.post(
    "/projects/{project_id}/research",
    response_model=ResearchDocumentResponse,
    tags=["research"],
)
async def generate_research(
    project_id: str,
    service: ResearchScriptServiceDep,
    payload: ResearchGenerateRequest | None = None,
) -> ResearchDocumentResponse:
    return await service.generate_research(project_id, payload or ResearchGenerateRequest())


@router.get(
    "/projects/{project_id}/research",
    response_model=ResearchDocumentResponse,
    tags=["research"],
)
async def get_research(
    project_id: str, service: ResearchScriptServiceDep
) -> ResearchDocumentResponse:
    return await service.get_research(project_id)


@router.put(
    "/projects/{project_id}/research",
    response_model=ResearchDocumentResponse,
    tags=["research"],
)
async def update_research(
    project_id: str,
    payload: ResearchUpdateRequest,
    service: ResearchScriptServiceDep,
) -> ResearchDocumentResponse:
    return await service.update_research(project_id, payload)


@router.post(
    "/projects/{project_id}/research/approve",
    response_model=ResearchDocumentResponse,
    tags=["research"],
)
async def approve_research(
    project_id: str, service: ResearchScriptServiceDep
) -> ResearchDocumentResponse:
    return await service.approve_research(project_id)


@router.post(
    "/projects/{project_id}/script",
    response_model=ScriptDocumentResponse,
    tags=["scripts"],
)
async def generate_script(
    project_id: str,
    service: ResearchScriptServiceDep,
    payload: ScriptGenerateRequest | None = None,
) -> ScriptDocumentResponse:
    return await service.generate_script(project_id, payload or ScriptGenerateRequest())


@router.get(
    "/projects/{project_id}/script",
    response_model=ScriptDocumentResponse,
    tags=["scripts"],
)
async def get_script(project_id: str, service: ResearchScriptServiceDep) -> ScriptDocumentResponse:
    return await service.get_script(project_id)


@router.put(
    "/projects/{project_id}/script",
    response_model=ScriptDocumentResponse,
    tags=["scripts"],
)
async def update_script(
    project_id: str,
    payload: ScriptUpdateRequest,
    service: ResearchScriptServiceDep,
) -> ScriptDocumentResponse:
    return await service.update_script(project_id, payload)


@router.post(
    "/projects/{project_id}/script/sections/{section_id}/transform",
    response_model=ScriptDocumentResponse,
    tags=["scripts"],
)
async def transform_script_section(
    project_id: str,
    section_id: str,
    payload: SectionTransformRequest,
    service: ResearchScriptServiceDep,
) -> ScriptDocumentResponse:
    return await service.transform_section(project_id, section_id, payload)


@router.get(
    "/projects/{project_id}/script/versions",
    response_model=ScriptVersionListResponse,
    tags=["scripts"],
)
async def list_script_versions(
    project_id: str, service: ResearchScriptServiceDep
) -> ScriptVersionListResponse:
    return await service.list_versions(project_id)


@router.post(
    "/projects/{project_id}/script/versions/{version_number}/restore",
    response_model=ScriptDocumentResponse,
    tags=["scripts"],
)
async def restore_script_version(
    project_id: str,
    version_number: int,
    service: ResearchScriptServiceDep,
) -> ScriptDocumentResponse:
    return await service.restore_version(project_id, version_number)


@router.post(
    "/projects/{project_id}/script/approve",
    response_model=ScriptDocumentResponse,
    tags=["scripts"],
)
async def approve_script(
    project_id: str, service: ResearchScriptServiceDep
) -> ScriptDocumentResponse:
    return await service.approve_script(project_id)


# --- Phase 3: Characters, Voices & Multi-Speaker Dialogues ---


@router.post(
    "/projects/{project_id}/characters",
    response_model=CharacterResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["characters"],
)
async def create_project_character(
    project_id: str,
    payload: CharacterCreate,
    service: CharacterDialogueServiceDep,
) -> CharacterResponse:
    return await service.create_project_character(project_id, payload)


@router.get(
    "/projects/{project_id}/characters",
    response_model=CharacterListResponse,
    tags=["characters"],
)
async def list_project_characters(
    project_id: str, service: CharacterDialogueServiceDep
) -> CharacterListResponse:
    return await service.list_project_characters(project_id)


@router.get(
    "/characters",
    response_model=CharacterListResponse,
    tags=["characters"],
)
async def list_reusable_characters(
    service: CharacterDialogueServiceDep,
) -> CharacterListResponse:
    return await service.list_reusable_characters()


@router.post(
    "/characters",
    response_model=CharacterResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["characters"],
)
async def create_reusable_character(
    payload: CharacterCreate,
    service: CharacterDialogueServiceDep,
) -> CharacterResponse:
    return await service.create_reusable_character(payload)


@router.post(
    "/projects/{project_id}/characters/import/{character_id}",
    response_model=CharacterResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["characters"],
)
async def import_character_to_project(
    project_id: str,
    character_id: str,
    service: CharacterDialogueServiceDep,
) -> CharacterResponse:
    return await service.import_character_to_project(project_id, character_id)


@router.put(
    "/characters/{character_id}",
    response_model=CharacterResponse,
    tags=["characters"],
)
async def update_character(
    character_id: str,
    payload: CharacterUpdate,
    service: CharacterDialogueServiceDep,
) -> CharacterResponse:
    return await service.update_character(character_id, payload)


@router.delete(
    "/characters/{character_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["characters"],
)
async def delete_character(character_id: str, service: CharacterDialogueServiceDep) -> Response:
    await service.delete_character(character_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/voices", response_model=VoiceListResponse, tags=["voices"])
async def list_voices(
    service: CharacterDialogueServiceDep,
    provider: str | None = Query(default=None),
    language: str | None = Query(default=None),
) -> VoiceListResponse:
    return await service.list_voices(provider=provider, language=language)


@router.post("/voices/preview", response_model=VoicePreviewResponse, tags=["voices"])
async def preview_voice(
    payload: VoicePreviewRequest,
    service: CharacterDialogueServiceDep,
) -> VoicePreviewResponse:
    return await service.preview_voice(payload)


@router.post(
    "/projects/{project_id}/dialogues/from-script",
    response_model=DialogueListResponse,
    tags=["dialogues"],
)
async def convert_script_to_dialogues(
    project_id: str,
    service: CharacterDialogueServiceDep,
    payload: DialoguesFromScriptRequest | None = None,
) -> DialogueListResponse:
    return await service.convert_script_to_dialogues(
        project_id, payload or DialoguesFromScriptRequest()
    )


@router.get(
    "/projects/{project_id}/dialogues",
    response_model=DialogueListResponse,
    tags=["dialogues"],
)
async def list_dialogues(
    project_id: str, service: CharacterDialogueServiceDep
) -> DialogueListResponse:
    return await service.list_dialogues(project_id)


@router.post(
    "/projects/{project_id}/dialogues",
    response_model=DialogueResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["dialogues"],
)
async def create_dialogue(
    project_id: str,
    payload: DialogueCreate,
    service: CharacterDialogueServiceDep,
) -> DialogueResponse:
    return await service.create_dialogue(project_id, payload)


@router.put(
    "/projects/{project_id}/dialogues/reorder",
    response_model=DialogueListResponse,
    tags=["dialogues"],
)
async def reorder_dialogues(
    project_id: str,
    payload: DialogueReorderRequest,
    service: CharacterDialogueServiceDep,
) -> DialogueListResponse:
    return await service.reorder_dialogues(project_id, payload)


@router.put(
    "/dialogues/{dialogue_id}",
    response_model=DialogueResponse,
    tags=["dialogues"],
)
async def update_dialogue(
    dialogue_id: str,
    payload: DialogueUpdate,
    service: CharacterDialogueServiceDep,
) -> DialogueResponse:
    return await service.update_dialogue(dialogue_id, payload)


@router.delete(
    "/dialogues/{dialogue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["dialogues"],
)
async def delete_dialogue(dialogue_id: str, service: CharacterDialogueServiceDep) -> Response:
    await service.delete_dialogue(dialogue_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/dialogues/{dialogue_id}/generate-audio",
    response_model=DialogueResponse,
    tags=["voices"],
)
async def generate_dialogue_audio(
    dialogue_id: str, service: CharacterDialogueServiceDep
) -> DialogueResponse:
    return await service.generate_dialogue_audio(dialogue_id)


@router.post(
    "/projects/{project_id}/dialogues/generate-audio",
    response_model=BatchAudioGenerationResponse,
    tags=["voices"],
)
async def generate_all_dialogue_audio(
    project_id: str,
    service: CharacterDialogueServiceDep,
    only_pending: bool = Query(default=True),
) -> BatchAudioGenerationResponse:
    return await service.generate_all_project_audio(project_id, only_pending=only_pending)


@router.get(
    "/projects/{project_id}/voice/manifest",
    response_model=VoiceManifestResponse,
    tags=["voices"],
)
async def get_project_voice_manifest(
    project_id: str, service: CharacterDialogueServiceDep
) -> VoiceManifestResponse:
    return await service.get_voice_manifest(project_id)


@router.post(
    "/projects/{project_id}/voice/align",
    response_model=VoiceManifestResponse,
    tags=["voices"],
)
async def align_project_audio_words(
    project_id: str,
    service: CharacterDialogueServiceDep,
    payload: VoiceAlignRequest | None = None,
) -> VoiceManifestResponse:
    return await service.align_project_audio(project_id, payload or VoiceAlignRequest())


@router.post(
    "/projects/{project_id}/voice/upload-audio",
    response_model=VoiceManifestResponse,
    tags=["voices"],
)
async def upload_audio_to_video_track(
    project_id: str,
    service: CharacterDialogueServiceDep,
    file: Annotated[UploadFile, File(...)],
    speaker_name: Annotated[str, Form()] = "Narrator",
) -> VoiceManifestResponse:
    content = await file.read()
    return await service.upload_audio_for_project(
        project_id=project_id,
        filename=file.filename or "audio.mp3",
        file_bytes=content,
        speaker_name=speaker_name,
    )


@router.get("/audio/files/{project_id}/{filename}", tags=["voices"])
async def serve_audio_file(
    project_id: str,
    filename: str,
    storage: StorageDep,
) -> FileResponse:
    safe_pid = sanitize_filename(project_id)
    safe_file = sanitize_filename(filename)
    path = storage.resolve_within_root("projects", safe_pid, "audio", safe_file)
    if not path.exists() or not path.is_file():
        raise NotFoundError("AudioFile", filename)
    media_type = "audio/wav" if safe_file.endswith(".wav") else "audio/mpeg"
    return FileResponse(path, media_type=media_type, filename=safe_file)


# --- Phase 4: Storyboard & Scene Planning ---


@router.post(
    "/projects/{project_id}/storyboard",
    response_model=StoryboardResponse,
    tags=["storyboard"],
)
async def generate_storyboard(
    project_id: str,
    service: StoryboardServiceDep,
    payload: StoryboardGenerateRequest | None = None,
) -> StoryboardResponse:
    return await service.generate_storyboard(project_id, payload or StoryboardGenerateRequest())


@router.get(
    "/projects/{project_id}/storyboard",
    response_model=StoryboardResponse,
    tags=["storyboard"],
)
async def get_storyboard(project_id: str, service: StoryboardServiceDep) -> StoryboardResponse:
    return await service.get_storyboard(project_id)


@router.post(
    "/projects/{project_id}/storyboard/approve",
    response_model=StoryboardResponse,
    tags=["storyboard"],
)
async def approve_storyboard(project_id: str, service: StoryboardServiceDep) -> StoryboardResponse:
    return await service.approve_storyboard(project_id)


@router.post(
    "/projects/{project_id}/storyboard/approve-all",
    response_model=StoryboardResponse,
    tags=["storyboard"],
)
async def approve_all_storyboard_scenes(
    project_id: str, service: StoryboardServiceDep
) -> StoryboardResponse:
    return await service.approve_all_scenes(project_id)


@router.put("/scenes/{scene_id}/approve", response_model=SceneResponse, tags=["storyboard"])
async def approve_single_scene(
    scene_id: str,
    payload: SceneApprovalRequest,
    service: StoryboardServiceDep,
) -> SceneResponse:
    return await service.approve_scene(scene_id, payload)


@router.post(
    "/projects/{project_id}/scenes",
    response_model=SceneResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["storyboard"],
)
async def create_scene(
    project_id: str,
    payload: SceneCreateRequest,
    service: StoryboardServiceDep,
) -> SceneResponse:
    return await service.add_scene(project_id, payload)


@router.put(
    "/projects/{project_id}/scenes/reorder",
    response_model=StoryboardResponse,
    tags=["storyboard"],
)
async def reorder_scenes(
    project_id: str,
    payload: SceneReorderRequest,
    service: StoryboardServiceDep,
) -> StoryboardResponse:
    return await service.reorder_scenes(project_id, payload)


@router.put("/scenes/{scene_id}", response_model=SceneResponse, tags=["storyboard"])
async def update_scene(
    scene_id: str,
    payload: SceneUpdateRequest,
    service: StoryboardServiceDep,
) -> SceneResponse:
    return await service.update_scene(scene_id, payload)


@router.put("/scenes/{scene_id}/lock", response_model=SceneResponse, tags=["storyboard"])
async def set_scene_lock(
    scene_id: str,
    payload: SceneLockRequest,
    service: StoryboardServiceDep,
) -> SceneResponse:
    return await service.set_scene_lock(scene_id, payload)


@router.post(
    "/scenes/{scene_id}/regenerate",
    response_model=SceneResponse,
    tags=["storyboard"],
)
async def regenerate_scene(
    scene_id: str,
    service: StoryboardServiceDep,
    payload: SceneRegenerateRequest | None = None,
) -> SceneResponse:
    return await service.regenerate_scene(scene_id, payload or SceneRegenerateRequest())


@router.delete(
    "/scenes/{scene_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["storyboard"],
)
async def delete_scene(scene_id: str, service: StoryboardServiceDep) -> Response:
    await service.delete_scene(scene_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Phase 5: Visual Asset Generation & Asset Library ---


@router.post(
    "/scenes/{scene_id}/generate-visual",
    response_model=AssetDetailResponse,
    tags=["assets"],
)
async def generate_scene_visual(
    scene_id: str,
    service: AssetServiceDep,
    payload: GenerateVisualRequest | None = None,
) -> AssetDetailResponse:
    return await service.generate_scene_visual(scene_id, payload or GenerateVisualRequest())


@router.post(
    "/scenes/{scene_id}/generate-video",
    response_model=AssetDetailResponse,
    tags=["assets"],
)
async def generate_scene_video(
    scene_id: str,
    service: AssetServiceDep,
    payload: GenerateVideoRequest | None = None,
) -> AssetDetailResponse:
    return await service.generate_scene_video(scene_id, payload or GenerateVideoRequest())


@router.post(
    "/scenes/{scene_id}/animate-image",
    response_model=AssetDetailResponse,
    tags=["assets"],
)
async def animate_scene_image(
    scene_id: str,
    service: AssetServiceDep,
    payload: AnimateImageRequest | None = None,
) -> AssetDetailResponse:
    return await service.animate_scene_image(scene_id, payload or AnimateImageRequest())


@router.post(
    "/scenes/{scene_id}/lip-sync",
    response_model=AssetDetailResponse,
    tags=["assets", "characters"],
)
async def generate_scene_lip_sync(
    scene_id: str,
    service: AssetServiceDep,
    payload: LipSyncRequest | None = None,
) -> AssetDetailResponse:
    return await service.generate_lip_sync(scene_id, payload or LipSyncRequest())


@router.post(
    "/scenes/{scene_id}/generate-remotion",
    response_model=RemotionRenderResponse,
    tags=["assets", "remotion"],
)
async def generate_scene_remotion(
    scene_id: str,
    service: RemotionServiceDep,
    payload: RemotionRenderRequest | None = None,
) -> RemotionRenderResponse:
    return await service.generate_scene_remotion(scene_id, payload or RemotionRenderRequest())


@router.get(
    "/projects/{project_id}/assets",
    response_model=AssetListResponse,
    tags=["assets"],
)
async def list_project_assets(project_id: str, service: AssetServiceDep) -> AssetListResponse:
    return await service.list_project_assets(project_id)


@router.get("/assets", response_model=AssetListResponse, tags=["assets"])
async def list_reusable_assets(service: AssetServiceDep) -> AssetListResponse:
    return await service.list_reusable_assets()


@router.post(
    "/projects/{project_id}/assets/upload",
    response_model=AssetDetailResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["assets"],
)
async def upload_project_asset(
    project_id: str,
    service: AssetServiceDep,
    file: Annotated[UploadFile, File(...)],
    scene_id: Annotated[str | None, Form()] = None,
    asset_type: Annotated[str | None, Form()] = None,
    is_reusable: Annotated[bool, Form()] = True,
) -> AssetDetailResponse:
    content = await file.read()
    return await service.upload_project_asset(
        project_id=project_id,
        filename=file.filename or "upload.png",
        content=content,
        scene_id=scene_id,
        asset_type_override=asset_type,
        is_reusable=is_reusable,
    )


@router.post(
    "/assets/{asset_id}/replace",
    response_model=AssetDetailResponse,
    tags=["assets"],
)
async def replace_asset_file(
    asset_id: str,
    service: AssetServiceDep,
    file: Annotated[UploadFile, File(...)],
) -> AssetDetailResponse:
    content = await file.read()
    return await service.replace_asset_file(
        asset_id=asset_id,
        filename=file.filename or "upload.png",
        content=content,
    )


@router.put(
    "/assets/{asset_id}/approve",
    response_model=AssetDetailResponse,
    tags=["assets"],
)
async def approve_asset(
    asset_id: str,
    payload: AssetApprovalRequest,
    service: AssetServiceDep,
) -> AssetDetailResponse:
    return await service.set_asset_approval(asset_id, payload)


@router.post(
    "/projects/{project_id}/assets/import/{asset_id}",
    response_model=AssetDetailResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["assets"],
)
async def import_asset_to_project(
    project_id: str,
    asset_id: str,
    service: AssetServiceDep,
    scene_id: str | None = Query(default=None),
) -> AssetDetailResponse:
    return await service.import_asset_to_project(project_id, asset_id, scene_id)


@router.delete(
    "/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["assets"],
)
async def delete_asset(asset_id: str, service: AssetServiceDep) -> Response:
    await service.delete_asset(asset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/assets/files/{project_id}/{filename}", tags=["assets"])
async def serve_asset_file(
    project_id: str,
    filename: str,
    storage: StorageDep,
) -> FileResponse:
    safe_pid = sanitize_filename(project_id)
    safe_file = sanitize_filename(filename)
    path = storage.resolve_within_root("projects", safe_pid, "assets", safe_file)
    if not path.exists() or not path.is_file():
        raise NotFoundError("AssetFile", filename)
    return FileResponse(path)


@router.get("/assets/{asset_id}/download", tags=["assets"])
async def download_asset(asset_id: str, service: AssetServiceDep) -> FileResponse:
    path, media_type, filename = await service.get_asset_file_info(asset_id)
    return FileResponse(path, media_type=media_type, filename=filename)


# --- Phase 6: 3D Animation & Character References ---


@router.get("/templates", response_model=TemplateCatalogResponse, tags=["3d"])
async def list_3d_templates(service: Blender3DServiceDep) -> TemplateCatalogResponse:
    return service.list_templates()


@router.post(
    "/scenes/{scene_id}/generate-3d",
    response_model=AssetDetailResponse,
    tags=["3d"],
)
async def generate_scene_3d(
    scene_id: str,
    service: Blender3DServiceDep,
    payload: Render3DSceneRequest | None = None,
) -> AssetDetailResponse:
    return await service.render_scene_3d(scene_id, payload or Render3DSceneRequest())


@router.post(
    "/characters/{character_id}/generate-reference",
    response_model=AssetDetailResponse,
    tags=["3d", "characters"],
)
async def generate_character_reference(
    character_id: str,
    service: Blender3DServiceDep,
    payload: CharacterReferenceRequest | None = None,
) -> AssetDetailResponse:
    return await service.generate_character_reference(
        character_id, payload or CharacterReferenceRequest()
    )


@router.post(
    "/characters/{character_id}/upload-3d-model",
    response_model=CharacterResponse,
    tags=["3d", "characters"],
)
async def upload_character_3d_model(
    character_id: str,
    service: Blender3DServiceDep,
    file: Annotated[UploadFile, File(...)],
) -> CharacterResponse:
    content = await file.read()
    return await service.attach_character_3d_model(
        character_id=character_id,
        filename=file.filename or "character.glb",
        content=content,
    )


# --- Phase 7: Meme & Reaction Engine ---


@router.get("/memes", response_model=MemeAssetListResponse, tags=["memes"])
async def list_memes(
    service: MemeServiceDep,
    category: str | None = Query(default=None),
    tag: str | None = Query(default=None),
) -> MemeAssetListResponse:
    return await service.list_meme_assets(category=category, tag=tag)


@router.post(
    "/memes/original",
    response_model=MemeAssetResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["memes"],
)
async def create_original_meme(
    payload: CreateOriginalMemeRequest,
    service: MemeServiceDep,
) -> MemeAssetResponse:
    return await service.create_original_reaction(payload)


@router.post(
    "/memes/upload",
    response_model=MemeAssetResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["memes"],
)
async def upload_meme_asset(
    service: MemeServiceDep,
    file: Annotated[UploadFile, File(...)],
    name: Annotated[str, Form(...)],
    category: Annotated[MemeCategory, Form()] = MemeCategory.REACTION,
    duration_seconds: Annotated[float, Form()] = 2.5,
    aspect_ratio: Annotated[str, Form()] = "16:9",
    tags: Annotated[str, Form()] = "",
    has_audio: Annotated[bool, Form()] = False,
    license_type: Annotated[MemeLicenseType, Form()] = MemeLicenseType.USER_OWNED,
    source_info: Annotated[str, Form()] = "",
    usage_restrictions: Annotated[str, Form()] = "",
) -> MemeAssetResponse:
    content = await file.read()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    return await service.upload_meme_asset(
        name=name,
        category=category,
        duration_seconds=duration_seconds,
        aspect_ratio=aspect_ratio,
        tags=tag_list,
        has_audio=has_audio,
        license_type=license_type,
        source_info=source_info,
        usage_restrictions=usage_restrictions,
        filename=file.filename or "meme.png",
        content=content,
    )


@router.delete(
    "/memes/{meme_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["memes"],
)
async def delete_meme_asset(meme_id: str, service: MemeServiceDep) -> Response:
    await service.delete_meme_asset(meme_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/memes/files/{filename}", tags=["memes"])
async def serve_meme_file(filename: str, storage: StorageDep) -> FileResponse:
    safe_name = sanitize_filename(filename)
    path = storage.resolve_within_root("memes", safe_name)
    if not path.exists() or not path.is_file():
        raise NotFoundError("MemeFile", filename)
    return FileResponse(path)


@router.post(
    "/projects/{project_id}/memes/suggest",
    response_model=MemePlacementListResponse,
    tags=["memes"],
)
async def suggest_project_memes(
    project_id: str,
    service: MemeServiceDep,
    payload: MemeSuggestRequest | None = None,
) -> MemePlacementListResponse:
    return await service.suggest_memes_for_project(project_id, payload or MemeSuggestRequest())


@router.get(
    "/projects/{project_id}/memes",
    response_model=MemePlacementListResponse,
    tags=["memes"],
)
async def list_project_memes(project_id: str, service: MemeServiceDep) -> MemePlacementListResponse:
    return await service.list_project_placements(project_id)


@router.put(
    "/meme-placements/{placement_id}/approve",
    response_model=MemePlacementResponse,
    tags=["memes"],
)
async def approve_meme_placement(
    placement_id: str,
    payload: MemePlacementApprovalRequest,
    service: MemeServiceDep,
) -> MemePlacementResponse:
    return await service.approve_placement(placement_id, payload)


@router.delete(
    "/meme-placements/{placement_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["memes"],
)
async def delete_meme_placement(placement_id: str, service: MemeServiceDep) -> Response:
    await service.delete_placement(placement_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Phase 8: FFmpeg Video Rendering, Subtitles & QA ---


@router.post(
    "/projects/{project_id}/render",
    response_model=RenderJobResponse,
    tags=["rendering"],
)
async def start_project_render(
    project_id: str,
    service: RenderServiceDep,
    payload: RenderRequest | None = None,
) -> RenderJobResponse:
    return await service.start_render(project_id, payload or RenderRequest())


@router.get(
    "/projects/{project_id}/renders",
    response_model=ProjectRendersResponse,
    tags=["rendering"],
)
async def list_project_renders(
    project_id: str, service: RenderServiceDep
) -> ProjectRendersResponse:
    return await service.list_project_renders(project_id)


@router.get("/jobs/{job_id}", response_model=RenderJobResponse, tags=["rendering"])
async def get_render_job(job_id: str, service: RenderServiceDep) -> RenderJobResponse:
    return await service.get_job(job_id)


@router.post("/jobs/{job_id}/cancel", response_model=RenderJobResponse, tags=["rendering"])
async def cancel_render_job(job_id: str, service: RenderServiceDep) -> RenderJobResponse:
    return await service.cancel_job(job_id)


@router.post("/jobs/{job_id}/resume", response_model=RenderJobResponse, tags=["rendering"])
async def resume_render_job(
    job_id: str,
    service: RenderServiceDep,
    run_synchronously: bool = Query(default=False),
) -> RenderJobResponse:
    return await service.resume_job(job_id, run_synchronously=run_synchronously)


@router.get("/exports/{export_id}/download", tags=["rendering"])
async def download_export(
    export_id: str,
    service: RenderServiceDep,
    kind: str = Query(default="video", pattern="^(video|srt|ass)$"),
) -> FileResponse:
    path, media_type, filename = await service.get_export_file(export_id, kind)
    return FileResponse(path, media_type=media_type, filename=filename)


# --- Phase 9: Shorts & Social Media Repurposing ---


@router.post(
    "/projects/{project_id}/shorts",
    response_model=ShortClipListResponse,
    tags=["shorts"],
)
async def extract_project_shorts(
    project_id: str,
    service: ShortsServiceDep,
    payload: ShortsGenerateRequest | None = None,
) -> ShortClipListResponse:
    return await service.extract_shorts(project_id, payload or ShortsGenerateRequest())


@router.get(
    "/projects/{project_id}/shorts",
    response_model=ShortClipListResponse,
    tags=["shorts"],
)
async def list_project_shorts(project_id: str, service: ShortsServiceDep) -> ShortClipListResponse:
    return await service.list_project_shorts(project_id)


@router.put("/shorts/{short_id}", response_model=ShortClipResponse, tags=["shorts"])
async def update_short(
    short_id: str,
    payload: ShortUpdateRequest,
    service: ShortsServiceDep,
) -> ShortClipResponse:
    return await service.update_short(short_id, payload)


@router.post("/shorts/{short_id}/render", response_model=ShortClipResponse, tags=["shorts"])
async def render_short(short_id: str, service: ShortsServiceDep) -> ShortClipResponse:
    return await service.render_short(short_id)


@router.delete(
    "/shorts/{short_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["shorts"],
)
async def delete_short(short_id: str, service: ShortsServiceDep) -> Response:
    await service.delete_short(short_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Phase 10: Thumbnails, Metadata & Audit Logs ---


@router.post(
    "/projects/{project_id}/metadata",
    response_model=PublishingMetadataResponse,
    tags=["metadata"],
)
async def generate_project_metadata(
    project_id: str,
    service: MetadataServiceDep,
    payload: MetadataGenerateRequest | None = None,
) -> PublishingMetadataResponse:
    return await service.generate_metadata(project_id, payload or MetadataGenerateRequest())


@router.get(
    "/projects/{project_id}/metadata",
    response_model=PublishingMetadataResponse,
    tags=["metadata"],
)
async def get_project_metadata(
    project_id: str, service: MetadataServiceDep
) -> PublishingMetadataResponse:
    return await service.get_metadata(project_id)


@router.put(
    "/projects/{project_id}/metadata",
    response_model=PublishingMetadataResponse,
    tags=["metadata"],
)
async def update_project_metadata(
    project_id: str,
    payload: MetadataUpdateRequest,
    service: MetadataServiceDep,
) -> PublishingMetadataResponse:
    return await service.update_metadata(project_id, payload)


@router.post(
    "/projects/{project_id}/metadata/thumbnail",
    response_model=PublishingMetadataResponse,
    tags=["metadata"],
)
async def generate_project_thumbnail(
    project_id: str,
    service: MetadataServiceDep,
    payload: ThumbnailGenerateRequest | None = None,
) -> PublishingMetadataResponse:
    return await service.generate_thumbnail(project_id, payload or ThumbnailGenerateRequest())


def get_post_production_service(
    request: Request, db: DbDep, settings: SettingsDep, storage: StorageDep
) -> PostProductionService:
    return PostProductionService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        cd_repo=CharacterDialogueRepository(db),
        sb_repo=StoryboardRepository(db),
        ffmpeg_engine=getattr(request.app.state, "ffmpeg_engine", None),
    )


PostProductionDep = Annotated[PostProductionService, Depends(get_post_production_service)]


@router.get("/projects/{project_id}/captions", tags=["post-production"])
async def get_project_captions(
    project_id: str,
    service: PostProductionDep,
    max_words: int = Query(default=3, ge=1, le=8),
) -> dict:
    """Word-timed caption chunks (from our voice alignment) as burned into the render."""
    return await service.captions(project_id, max_words=max_words)


@router.get("/projects/{project_id}/sound-effects", tags=["post-production"])
async def get_project_sound_effects(project_id: str, service: PostProductionDep) -> dict:
    """The planned SFX cues the render mixes in, plus the sound library."""
    return await service.sound_effects(project_id)


@router.get("/sound-effects/{name}", tags=["post-production"])
async def get_sound_effect_file(name: str, service: PostProductionDep) -> FileResponse:
    path = await service.sound_file(name)
    return FileResponse(path, media_type="audio/wav")


def get_project_context_service(
    request: Request, db: DbDep, settings: SettingsDep, storage: StorageDep, registry: RegistryDep
) -> ProjectContextService:
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return ProjectContextService(
        settings=settings,
        storage=storage,
        project_repo=ProjectRepository(db),
        asset_repo=AssetRepository(db),
        executor=executor,
        web_fetcher=getattr(request.app.state, "web_fetcher", None),
    )


ProjectContextDep = Annotated[ProjectContextService, Depends(get_project_context_service)]


@router.post(
    "/projects/{project_id}/reference-images",
    response_model=ReferenceImageResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["context"],
)
async def upload_reference_image(
    project_id: str,
    service: ProjectContextDep,
    file: Annotated[UploadFile, File(...)],
) -> ReferenceImageResponse:
    """Attach a creator reference image (PNG/JPEG/WEBP, <= 12 MB, up to 6 per video)."""
    content = await file.read(MAX_IMAGE_BYTES + 1)
    return await service.add_reference_image(project_id, file.filename or "image", content)


@router.delete(
    "/projects/{project_id}/reference-images/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["context"],
)
async def delete_reference_image(
    project_id: str, asset_id: str, service: ProjectContextDep
) -> None:
    await service.remove_reference_image(project_id, asset_id)


@router.get(
    "/projects/{project_id}/context", response_model=ProjectContextResponse, tags=["context"]
)
async def get_project_context(project_id: str, service: ProjectContextDep) -> ProjectContextResponse:
    return await service.get_context(project_id)


@router.post(
    "/projects/{project_id}/context", response_model=ProjectContextResponse, tags=["context"]
)
async def build_project_context(
    project_id: str, service: ProjectContextDep, force: bool = Query(default=True)
) -> ProjectContextResponse:
    """Read the reference images and websites and (re)build the creator-context brief."""
    return await service.build_context(project_id, force=force)


def get_web_knowledge_service(
    request: Request, db: DbDep, settings: SettingsDep, registry: RegistryDep
) -> WebKnowledgeService:
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return WebKnowledgeService(project_repo=ProjectRepository(db), executor=executor)


WebKnowledgeDep = Annotated[WebKnowledgeService, Depends(get_web_knowledge_service)]


@router.get(
    "/projects/{project_id}/web-knowledge", response_model=WebKnowledgeResponse, tags=["context"]
)
async def get_web_knowledge(project_id: str, service: WebKnowledgeDep) -> WebKnowledgeResponse:
    """Dated news, papers, stats and meme formats found on the live web for this video."""
    return await service.get(project_id)


@router.post(
    "/projects/{project_id}/web-knowledge", response_model=WebKnowledgeResponse, tags=["context"]
)
async def refresh_web_knowledge(
    project_id: str, service: WebKnowledgeDep
) -> WebKnowledgeResponse:
    """Search the live web again now (Google Search grounding), as of today's date."""
    await service.gather(project_id)
    return await service.get(project_id)


def get_voice_clone_service(
    request: Request, db: DbDep, settings: SettingsDep, storage: StorageDep
) -> VoiceCloneService:
    return VoiceCloneService(
        settings=settings,
        storage=storage,
        repo=VoiceCloneRepository(db),
        client=getattr(request.app.state, "voice_clone_client", None),
    )


VoiceCloneDep = Annotated[VoiceCloneService, Depends(get_voice_clone_service)]


@router.get("/voice-clones", tags=["voices"])
async def list_voice_clones(service: VoiceCloneDep) -> dict:
    """Cloned voices (keys are never returned) plus whether cloning is configured."""
    return {**service.status(), "voices": await service.list()}


@router.post("/voice-clones", status_code=status.HTTP_201_CREATED, tags=["voices"])
async def create_voice_clone(
    service: VoiceCloneDep,
    name: Annotated[str, Form()],
    language_code: Annotated[str, Form()],
    owner_confirmed: Annotated[bool, Form()],
    reference: Annotated[UploadFile, File(...)],
    consent: Annotated[UploadFile, File(...)],
) -> dict:
    """Clone a voice from a <=10 s sample and the owner's recorded consent statement."""
    return await service.create(
        name=name,
        language_code=language_code,
        reference=await reference.read(15 * 1024 * 1024 + 1),
        consent=await consent.read(15 * 1024 * 1024 + 1),
        owner_confirmed=owner_confirmed,
    )


@router.delete(
    "/voice-clones/{clone_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["voices"]
)
async def delete_voice_clone(clone_id: str, service: VoiceCloneDep) -> None:
    await service.delete(clone_id)


@router.post("/voice-clones/{clone_id}/preview", tags=["voices"])
async def preview_voice_clone(
    clone_id: str, payload: VoiceClonePreviewRequest, service: VoiceCloneDep
) -> dict:
    return await service.preview(clone_id, payload.text)


@router.get(
    "/projects/{project_id}/audit-logs",
    response_model=AuditLogListResponse,
    tags=["audit"],
)
async def list_project_audit_logs(
    project_id: str, service: MetadataServiceDep
) -> AuditLogListResponse:
    return await service.list_audit_logs(project_id)


# --- Phase 1 Pipeline State, Resumability & Artifacts ---


@router.get(
    "/projects/{project_id}/pipeline",
    response_model=PipelineStatusResponse,
    tags=["pipeline"],
)
async def get_project_pipeline(
    project_id: str, service: PipelineServiceDep
) -> PipelineStatusResponse:
    return await service.get_pipeline_status(project_id)


@router.post(
    "/projects/{project_id}/pipeline/transition",
    response_model=PipelineStatusResponse,
    tags=["pipeline"],
)
async def transition_project_pipeline_stage(
    project_id: str,
    payload: PipelineStageTransitionRequest,
    service: PipelineServiceDep,
) -> PipelineStatusResponse:
    return await service.transition_stage(project_id, payload)


@router.post(
    "/projects/{project_id}/pipeline/resume",
    response_model=PipelineStatusResponse,
    tags=["pipeline"],
)
async def resume_project_pipeline(
    project_id: str,
    service: PipelineServiceDep,
    payload: PipelineResumeRequest | None = None,
) -> PipelineStatusResponse:
    return await service.resume_pipeline(project_id, payload or PipelineResumeRequest())


@router.get(
    "/projects/{project_id}/artifacts",
    response_model=ArtifactListResponse,
    tags=["pipeline"],
)
async def list_project_artifacts(
    project_id: str, service: PipelineServiceDep
) -> ArtifactListResponse:
    return await service.list_artifacts(project_id)


@router.get(
    "/projects/{project_id}/artifacts/{artifact_name:path}",
    response_model=ArtifactContentResponse,
    tags=["pipeline"],
)
async def get_project_artifact_content(
    project_id: str, artifact_name: str, service: PipelineServiceDep
) -> ArtifactContentResponse:
    return await service.get_artifact(project_id, artifact_name)


@router.post(
    "/projects/{project_id}/feedback",
    tags=["pipeline"],
)
async def record_project_feedback(
    project_id: str,
    payload: FeedbackCreateRequest,
    service: PipelineServiceDep,
) -> dict:
    return await service.add_feedback(project_id, payload)


from app.api.v1.director_router import director_router  # noqa: E402
from app.api.v1.library_router import library_router  # noqa: E402

router.include_router(library_router)
router.include_router(director_router)
