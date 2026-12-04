"""API routes for Reference Video Learning Studio ingestion, metadata, and scene sampling."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse

from app.core.exceptions import NotFoundError, StudioError
from app.core.storage import sanitize_filename
from app.providers.executor import ProviderExecutor
from app.repositories.learning_repo import LearningRepository
from app.repositories.reference_repo import ReferenceRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.learning import (
    CreativeFeedbackRequest,
    CreativeFeedbackResponse,
    StudioLearningCreate,
    StudioLearningPinRequest,
    StudioLearningResponse,
)
from app.schemas.reference import (
    ReferenceCollectionCreate,
    ReferenceCollectionResponse,
    ReferenceMetadataUpdateRequest,
    ReferenceProcessRequest,
    ReferenceSceneListResponse,
    ReferenceVideoListResponse,
    ReferenceVideoResponse,
)
from app.schemas.skill import (
    CreativeSkillResponse,
    CreativeSkillVersionResponse,
    ReferenceAnalysisArtifact,
    ReferenceAnalyzeRequest,
    SkillApprovalRequest,
    SkillCompareRequest,
    SkillComparisonResponse,
    SkillExtractRequest,
    SkillUpdateRequest,
)
from app.services.learning_service import LearningService
from app.services.reference_service import ReferenceService
from app.services.skill_service import SkillService

reference_router = APIRouter(tags=["references"])


def get_reference_service(request: Request) -> ReferenceService:
    return ReferenceService(
        settings=request.app.state.settings,
        storage=request.app.state.storage,
        repo=ReferenceRepository(request.app.state.db),
        media_engine=getattr(request.app.state, "reference_media_engine", None),
        transcription_adapter_factory=getattr(
            request.app.state, "transcription_adapter_factory", None
        ),
    )


def get_skill_service(request: Request) -> SkillService:
    settings = request.app.state.settings
    registry = request.app.state.provider_registry
    executor = getattr(request.app.state, "provider_executor", None) or ProviderExecutor(
        settings, registry
    )
    return SkillService(
        settings=settings,
        storage=request.app.state.storage,
        ref_repo=ReferenceRepository(request.app.state.db),
        skill_repo=SkillRepository(request.app.state.db),
        project_repo=ProjectRepository(request.app.state.db),
        executor=executor,
        registry=registry,
    )


ReferenceServiceDep = Annotated[ReferenceService, Depends(get_reference_service)]
SkillServiceDep = Annotated[SkillService, Depends(get_skill_service)]


@reference_router.post(
    "/references/collections",
    response_model=ReferenceCollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reference_collection(
    payload: ReferenceCollectionCreate, service: ReferenceServiceDep
) -> ReferenceCollectionResponse:
    return await service.create_collection(payload)


@reference_router.get(
    "/references/collections",
    response_model=list[ReferenceCollectionResponse],
)
async def list_reference_collections(
    service: ReferenceServiceDep,
) -> list[ReferenceCollectionResponse]:
    return await service.list_collections()


@reference_router.post(
    "/references/upload",
    response_model=ReferenceVideoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_reference_video(
    service: ReferenceServiceDep,
    file: Annotated[UploadFile, File(...)],
    name: Annotated[str, Form(...)],
    description: Annotated[str, Form()] = "",
    collection_id: Annotated[str | None, Form()] = None,
    auto_process: Annotated[bool, Form()] = True,
    run_synchronously: Annotated[bool, Form()] = False,
) -> ReferenceVideoResponse:
    raw = await file.read()
    return await service.ingest_upload(
        filename=file.filename or "reference.mp4",
        file_bytes=raw,
        name=name,
        description=description,
        collection_id=collection_id or None,
        auto_process=auto_process,
        run_synchronously=run_synchronously,
    )


@reference_router.get("/references", response_model=ReferenceVideoListResponse)
async def list_reference_videos(
    service: ReferenceServiceDep,
    collection_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> ReferenceVideoListResponse:
    return await service.list_references(collection_id=collection_id, query=q)


@reference_router.get("/references/{reference_id}", response_model=ReferenceVideoResponse)
async def get_reference_video(
    reference_id: str, service: ReferenceServiceDep
) -> ReferenceVideoResponse:
    return await service.get_reference(reference_id)


@reference_router.patch("/references/{reference_id}", response_model=ReferenceVideoResponse)
async def update_reference_video(
    reference_id: str,
    payload: ReferenceMetadataUpdateRequest,
    service: ReferenceServiceDep,
) -> ReferenceVideoResponse:
    return await service.update_reference(reference_id, payload)


@reference_router.delete("/references/{reference_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_reference_video(reference_id: str, service: ReferenceServiceDep) -> None:
    await service.delete_reference(reference_id)


@reference_router.post("/references/{reference_id}/process", response_model=ReferenceVideoResponse)
async def process_reference_video(
    reference_id: str,
    service: ReferenceServiceDep,
    payload: ReferenceProcessRequest | None = None,
) -> ReferenceVideoResponse:
    return await service.start_processing(reference_id, payload)


@reference_router.get("/references/{reference_id}/stream")
async def stream_reference_progress(
    reference_id: str, request: Request, service: ReferenceServiceDep
) -> StreamingResponse:
    async def _stream():
        initial = await service.get_reference(reference_id)
        yield f"data: {json.dumps(initial.model_dump(mode='json'))}\n\n"
        if initial.status in {"ingested", "analyzed", "failed"}:
            return
        async with service.subscribe_updates(reference_id) as queue:
            while not await request.is_disconnected():
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(item.model_dump(mode='json'))}\n\n"
                if item.status in {"ingested", "analyzed", "failed"}:
                    return

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@reference_router.get("/references/{reference_id}/scenes", response_model=ReferenceSceneListResponse)
async def list_reference_scenes(
    reference_id: str, service: ReferenceServiceDep
) -> ReferenceSceneListResponse:
    return await service.list_scenes(reference_id)


@reference_router.get("/references/{reference_id}/files/{kind}/{filename}")
async def serve_reference_media_file(
    reference_id: str, kind: str, filename: str, request: Request
) -> FileResponse:
    if kind not in {"source", "audio", "frames", "clips"}:
        raise StudioError("Invalid reference media kind.", code="INVALID_MEDIA_KIND", status_code=422)
    storage = request.app.state.storage
    target = storage.resolve_within_root(
        "references", sanitize_filename(reference_id), kind, sanitize_filename(filename)
    )
    if not target.exists():
        raise NotFoundError("ReferenceMediaFile", filename)
    return FileResponse(path=target)


# --- Phase 3 & 4: AI Multimodal Scene Analysis & Reusable Skill Library ---


@reference_router.post(
    "/references/{reference_id}/analyze",
    response_model=ReferenceAnalysisArtifact,
)
async def analyze_reference_video(
    reference_id: str,
    service: SkillServiceDep,
    payload: ReferenceAnalyzeRequest | None = None,
) -> ReferenceAnalysisArtifact:
    return await service.analyze_reference(reference_id, payload)


@reference_router.post(
    "/references/{reference_id}/analyze/start",
    response_model=ReferenceVideoResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_reference_analysis(
    reference_id: str,
    service: SkillServiceDep,
    payload: ReferenceAnalyzeRequest | None = None,
) -> ReferenceVideoResponse:
    """Start analysis in the background; follow progress on /references/{id}/stream."""
    return await service.start_analysis(reference_id, payload)


@reference_router.get("/references/{reference_id}/analysis")
async def get_reference_analysis_artifact(
    reference_id: str, service: SkillServiceDep
) -> dict:
    return await service.get_reference_analysis(reference_id)


@reference_router.post(
    "/references/{reference_id}/extract-skills",
    response_model=list[CreativeSkillResponse],
)
async def extract_skills_from_reference(
    reference_id: str,
    service: SkillServiceDep,
    payload: SkillExtractRequest | None = None,
) -> list[CreativeSkillResponse]:
    return await service.extract_skills(reference_id, payload)


@reference_router.get("/skills", response_model=list[CreativeSkillResponse], tags=["skills"])
async def list_creative_skills(
    service: SkillServiceDep,
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    reference_id: str | None = Query(default=None),
) -> list[CreativeSkillResponse]:
    return await service.list_skills(status=status, q=q, reference_id=reference_id)


@reference_router.get(
    "/skills/{skill_id}", response_model=CreativeSkillResponse, tags=["skills"]
)
async def get_creative_skill(
    skill_id: str, service: SkillServiceDep
) -> CreativeSkillResponse:
    return await service.get_skill(skill_id)


@reference_router.get(
    "/skills/{skill_id}/versions",
    response_model=list[CreativeSkillVersionResponse],
    tags=["skills"],
)
async def list_creative_skill_versions(
    skill_id: str, service: SkillServiceDep
) -> list[CreativeSkillVersionResponse]:
    return await service.list_skill_versions(skill_id)


@reference_router.post(
    "/skills/{skill_id}/approve",
    response_model=CreativeSkillResponse,
    tags=["skills"],
)
async def approve_creative_skill(
    skill_id: str, payload: SkillApprovalRequest, service: SkillServiceDep
) -> CreativeSkillResponse:
    return await service.approve_skill(skill_id, payload)


@reference_router.patch(
    "/skills/{skill_id}",
    response_model=CreativeSkillResponse,
    tags=["skills"],
)
async def update_creative_skill(
    skill_id: str, payload: SkillUpdateRequest, service: SkillServiceDep
) -> CreativeSkillResponse:
    return await service.update_skill(skill_id, payload)


@reference_router.post(
    "/skills/compare",
    response_model=SkillComparisonResponse,
    tags=["skills"],
)
async def compare_creative_skills(
    payload: SkillCompareRequest, service: SkillServiceDep
) -> SkillComparisonResponse:
    return await service.compare_skills(payload.skill_ids)


# --- Studio Memory: lessons learned across productions ---


def get_learning_service(request: Request) -> LearningService:
    db = request.app.state.db
    return LearningService(
        learning_repo=LearningRepository(db),
        project_repo=ProjectRepository(db),
        skill_repo=SkillRepository(db),
    )


LearningServiceDep = Annotated[LearningService, Depends(get_learning_service)]


@reference_router.get("/learnings", response_model=list[StudioLearningResponse], tags=["memory"])
async def list_studio_learnings(service: LearningServiceDep) -> list[StudioLearningResponse]:
    return await service.list_learnings()


@reference_router.post(
    "/learnings",
    response_model=StudioLearningResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["memory"],
)
async def add_studio_learning(
    payload: StudioLearningCreate, service: LearningServiceDep
) -> StudioLearningResponse:
    return await service.add_learning(payload)


@reference_router.patch(
    "/learnings/{learning_id}", response_model=StudioLearningResponse, tags=["memory"]
)
async def pin_studio_learning(
    learning_id: str, payload: StudioLearningPinRequest, service: LearningServiceDep
) -> StudioLearningResponse:
    return await service.set_pinned(learning_id, payload.pinned)


@reference_router.delete(
    "/learnings/{learning_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["memory"]
)
async def delete_studio_learning(learning_id: str, service: LearningServiceDep) -> None:
    await service.delete_learning(learning_id)


@reference_router.post(
    "/projects/{project_id}/creative-feedback",
    response_model=CreativeFeedbackResponse,
    tags=["memory"],
)
async def record_creative_feedback(
    project_id: str, payload: CreativeFeedbackRequest, service: LearningServiceDep
) -> CreativeFeedbackResponse:
    return await service.record_creative_feedback(project_id, payload)
