"""Library routes: video templates, style skills, Studio Memory and creator feedback."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.repositories.learning_repo import LearningRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.learning import (
    CreativeFeedbackRequest,
    CreativeFeedbackResponse,
    StudioLearningCreate,
    StudioLearningPinRequest,
    StudioLearningResponse,
)
from app.schemas.skill import (
    CreativeSkillResponse,
    CreativeSkillVersionResponse,
    SkillApprovalRequest,
    SkillUpdateRequest,
)
from app.schemas.video_template import VideoTemplateResponse
from app.services.learning_service import LearningService
from app.services.skill_service import SkillService
from app.services.video_templates import get_template, list_templates

library_router = APIRouter()


def get_skill_service(request: Request) -> SkillService:
    return SkillService(skill_repo=SkillRepository(request.app.state.db))


def get_learning_service(request: Request) -> LearningService:
    db = request.app.state.db
    return LearningService(
        learning_repo=LearningRepository(db),
        project_repo=ProjectRepository(db),
        skill_repo=SkillRepository(db),
    )


SkillServiceDep = Annotated[SkillService, Depends(get_skill_service)]
LearningServiceDep = Annotated[LearningService, Depends(get_learning_service)]


# --- Video templates ---


@library_router.get(
    "/video-templates", response_model=list[VideoTemplateResponse], tags=["templates"]
)
async def list_video_templates() -> list[VideoTemplateResponse]:
    return list_templates()


@library_router.get(
    "/video-templates/{template_id}", response_model=VideoTemplateResponse, tags=["templates"]
)
async def get_video_template(template_id: str) -> VideoTemplateResponse:
    return get_template(template_id)


# --- Style skills ---


@library_router.get("/skills", response_model=list[CreativeSkillResponse], tags=["skills"])
async def list_creative_skills(
    service: SkillServiceDep,
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[CreativeSkillResponse]:
    return await service.list_skills(status=status, q=q)


@library_router.get("/skills/{skill_id}", response_model=CreativeSkillResponse, tags=["skills"])
async def get_creative_skill(skill_id: str, service: SkillServiceDep) -> CreativeSkillResponse:
    return await service.get_skill(skill_id)


@library_router.get(
    "/skills/{skill_id}/versions",
    response_model=list[CreativeSkillVersionResponse],
    tags=["skills"],
)
async def list_creative_skill_versions(
    skill_id: str, service: SkillServiceDep
) -> list[CreativeSkillVersionResponse]:
    return await service.list_skill_versions(skill_id)


@library_router.post(
    "/skills/{skill_id}/approve", response_model=CreativeSkillResponse, tags=["skills"]
)
async def approve_creative_skill(
    skill_id: str, payload: SkillApprovalRequest, service: SkillServiceDep
) -> CreativeSkillResponse:
    return await service.approve_skill(skill_id, payload)


@library_router.patch("/skills/{skill_id}", response_model=CreativeSkillResponse, tags=["skills"])
async def update_creative_skill(
    skill_id: str, payload: SkillUpdateRequest, service: SkillServiceDep
) -> CreativeSkillResponse:
    return await service.update_skill(skill_id, payload)


# --- Studio Memory: lessons learned across productions ---


@library_router.get("/learnings", response_model=list[StudioLearningResponse], tags=["memory"])
async def list_studio_learnings(service: LearningServiceDep) -> list[StudioLearningResponse]:
    return await service.list_learnings()


@library_router.post(
    "/learnings",
    response_model=StudioLearningResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["memory"],
)
async def add_studio_learning(
    payload: StudioLearningCreate, service: LearningServiceDep
) -> StudioLearningResponse:
    return await service.add_learning(payload)


@library_router.patch(
    "/learnings/{learning_id}", response_model=StudioLearningResponse, tags=["memory"]
)
async def pin_studio_learning(
    learning_id: str, payload: StudioLearningPinRequest, service: LearningServiceDep
) -> StudioLearningResponse:
    return await service.set_pinned(learning_id, payload.pinned)


@library_router.delete(
    "/learnings/{learning_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["memory"]
)
async def delete_studio_learning(learning_id: str, service: LearningServiceDep) -> None:
    await service.delete_learning(learning_id)


@library_router.post(
    "/projects/{project_id}/creative-feedback",
    response_model=CreativeFeedbackResponse,
    tags=["memory"],
)
async def record_creative_feedback(
    project_id: str, payload: CreativeFeedbackRequest, service: LearningServiceDep
) -> CreativeFeedbackResponse:
    return await service.record_creative_feedback(project_id, payload)
