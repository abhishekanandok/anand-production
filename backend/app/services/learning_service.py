"""Studio Memory: the durable lessons that make every next video better than the last."""

from __future__ import annotations

import re

from app.repositories.learning_repo import LearningRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.learning import (
    CreativeFeedbackRequest,
    CreativeFeedbackResponse,
    StudioLearningCreate,
    StudioLearningResponse,
)
from app.services.style_context import load_project_style


def _split_points(text: str) -> list[str]:
    """Split free-form feedback into separate lessons (lines, bullets or sentences)."""
    chunks = re.split(r"[\n;]+|(?<=[.!?])\s+", text or "")
    out: list[str] = []
    for c in chunks:
        cleaned = c.strip(" -*•\t")
        if len(cleaned) >= 8:
            out.append(cleaned)
    return out[:8]


class LearningService:
    def __init__(
        self,
        *,
        learning_repo: LearningRepository,
        project_repo: ProjectRepository,
        skill_repo: SkillRepository,
    ) -> None:
        self._repo = learning_repo
        self._project_repo = project_repo
        self._skill_repo = skill_repo

    async def list_learnings(self) -> list[StudioLearningResponse]:
        return [StudioLearningResponse(**d) for d in await self._repo.list_learnings()]

    async def add_learning(self, payload: StudioLearningCreate) -> StudioLearningResponse:
        doc, _created = await self._repo.add_learning(
            text=payload.text, source="creator", category=payload.category
        )
        assert doc is not None  # schema guarantees min length
        return StudioLearningResponse(**doc)

    async def set_pinned(self, learning_id: str, pinned: bool) -> StudioLearningResponse:
        return StudioLearningResponse(**(await self._repo.set_pinned(learning_id, pinned)))

    async def delete_learning(self, learning_id: str) -> None:
        await self._repo.delete_learning(learning_id)

    async def record_creative_feedback(
        self, project_id: str, payload: CreativeFeedbackRequest
    ) -> CreativeFeedbackResponse:
        project = await self._project_repo.get_project(project_id)
        style = await load_project_style(self._project_repo._db, project)

        lessons: list[tuple[str, str]] = []
        for point in _split_points(payload.what_to_improve):
            lessons.append((f"Creator asked: {point}", "creator_improve"))
        for point in _split_points(payload.what_worked):
            # Only strong ratings turn "what worked" into a rule to repeat.
            if payload.rating >= 4:
                lessons.append((f"Keep doing: {point}", "creator_keep"))

        stored: list[StudioLearningResponse] = []
        for text, category in lessons:
            doc, _created = await self._repo.add_learning(
                text=text,
                source="creator_feedback",
                category=category,
                project_id=project_id,
                skill_ids=style.skill_ids,
                score=payload.rating / 5.0,
            )
            if doc is not None:
                stored.append(StudioLearningResponse(**doc))

        updated: list[str] = []
        new_texts = [s.text for s in stored]
        for sk in style.skills:
            existing = list(sk.get("learned_lessons") or [])
            merged = [*existing, *[t for t in new_texts if t not in existing]][-20:]
            if merged != existing:
                await self._skill_repo.update_skill(
                    sk["id"],
                    {"learned_lessons": merged},
                    bump_version=True,
                    change_note=f"Creator feedback ({payload.rating}/5) on project {project_id[:8]}",
                )
                updated.append(sk["id"])
        return CreativeFeedbackResponse(
            project_id=project_id, stored_lessons=stored, updated_skill_ids=updated
        )
