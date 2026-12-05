"""Phase 2 Research and Script Generation services."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore
from app.core.clock import human_date, is_time_sensitive, today
from app.core.exceptions import (
    BudgetExceededError,
    NotFoundError,
    ProviderExecutionError,
    WorkflowPreconditionError,
)
from app.providers.executor import ProviderExecutor
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ProductionStage, ProjectLanguage, TaskType, utc_now
from app.schemas.pipeline import stages_for_mode
from app.schemas.research import (
    AIResearchOutput,
    ResearchDocumentResponse,
    ResearchGenerateRequest,
    ResearchUpdateRequest,
    SourceResponse,
    is_valid_http_url,
)
from app.schemas.script import (
    AIScriptOutput,
    AISectionTransformOutput,
    HinglishScriptStyle,
    ScriptDocumentResponse,
    ScriptGenerateRequest,
    ScriptSection,
    ScriptUpdateRequest,
    ScriptVersionListResponse,
    ScriptVersionResponse,
    SectionTransformAction,
    SectionTransformRequest,
)
from app.services.creator_script import enforce_numbers, extract_creator_script, locked_numbers
from app.services.project_context import context_block
from app.services.project_service import CostService
from app.services.style_context import load_project_style

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]+")
logger = logging.getLogger(__name__)


def compute_script_metrics(
    hook: str, sections: list[ScriptSection], target_duration_seconds: int
) -> tuple[str, int, int, str]:
    """Compute combined narration text, word count, duration estimate, and target fit note."""
    parts = [s.narration_text.strip() for s in sections if s.narration_text.strip()]
    full_text = "\n\n".join(parts)
    words = [w for w in full_text.split() if w]
    word_count = len(words)
    # ~140 words/minute natural documentary narration pace (~2.33 words/sec)
    estimated_seconds = max(1, round(word_count / 2.33))

    ratio = estimated_seconds / max(1, target_duration_seconds)
    if ratio < 0.7:
        fit = f"Shorter than target ({estimated_seconds}s vs {target_duration_seconds}s)"
    elif ratio > 1.3:
        fit = f"Longer than target ({estimated_seconds}s vs {target_duration_seconds}s)"
    else:
        fit = f"On target (~{estimated_seconds}s for {target_duration_seconds}s)"
    return full_text, word_count, estimated_seconds, fit


def validate_script_language(
    language: str, hinglish_style: HinglishScriptStyle, full_text: str
) -> None:
    """Reject blatantly mismatched language scripts (e.g., Devanagari when English requested)."""
    total_chars = max(1, len(full_text.strip()))
    devanagari_chars = len(_DEVANAGARI_RE.findall(full_text))
    latin_words = len(_LATIN_WORD_RE.findall(full_text))

    if language == ProjectLanguage.ENGLISH.value and devanagari_chars / total_chars > 0.2:
        raise ProviderExecutionError(
            "Generated script does not match requested language (English).",
            code="SCRIPT_LANGUAGE_MISMATCH",
            status_code=502,
            retryable=True,
            recovery_hint="Retry script generation to enforce English output.",
        )

    if (
        language in (ProjectLanguage.HINDI.value, ProjectLanguage.BHOJPURI.value)
        and devanagari_chars < 10
        and latin_words > 15
    ):
        raise ProviderExecutionError(
            "Generated Hindi script did not use Hindi Devanagari text.",
            code="SCRIPT_LANGUAGE_MISMATCH",
            status_code=502,
            retryable=True,
            recovery_hint="Retry script generation to enforce Hindi output.",
        )

    if (
        language == ProjectLanguage.HINGLISH.value
        and hinglish_style == HinglishScriptStyle.ROMAN
        and devanagari_chars / total_chars > 0.45
    ):
        raise ProviderExecutionError(
            "Generated Hinglish script used Devanagari instead of Roman script.",
            code="SCRIPT_LANGUAGE_MISMATCH",
            status_code=502,
            retryable=True,
            recovery_hint="Retry script generation or switch Hinglish script style to Devanagari.",
        )


def _merge_and_validate_sources(
    ai_sources: list[dict[str, str]], grounding_urls: list[dict[str, str]]
) -> tuple[list[dict[str, str]], list[str]]:
    valid: list[dict[str, str]] = []
    rejected: list[str] = []
    seen_urls: set[str] = set()

    for item in [*ai_sources, *grounding_urls]:
        url = (item.get("url") or "").strip()
        if not url:
            continue
        if not is_valid_http_url(url):
            if url not in rejected:
                rejected.append(url)
            continue
        if url in seen_urls:
            continue
        seen_urls.add(url)
        valid.append(
            {
                "title": (item.get("title") or url)[:300],
                "url": url[:2000],
                "publisher": (item.get("publisher") or "")[:200],
                "snippet": (item.get("snippet") or "")[:1000],
            }
        )
    return valid, rejected


class ResearchScriptService:
    """Orchestrates Phase 2 grounded research and Hinglish/Hindi/English script editing."""

    def __init__(
        self,
        *,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        cost_service: CostService,
        executor: ProviderExecutor,
        settings: Settings | None = None,
        artifacts: ProjectArtifactStore | None = None,
    ) -> None:
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._cost_service = cost_service
        self._executor = executor
        self._settings = settings
        self._artifacts = artifacts

    def _persist_script_artifacts(
        self, project_id: str, project: dict[str, Any], resp: ScriptDocumentResponse
    ) -> None:
        if self._artifacts is None:
            return
        self._artifacts.write_stage_artifact(
            project_id,
            "plan.json",
            {
                "project_id": project_id,
                "production_mode": project.get("production_mode", "documentary"),
                "target_audience": project.get("target_audience", ""),
                "tone": project.get("tone", ""),
                "visual_style": project.get("visual_style", ""),
                "title": resp.title,
                "video_premise": resp.video_premise,
                "hook": resp.hook,
                "story_outline": resp.story_outline,
                "music_cues": resp.music_cues,
                "sfx_cues": resp.sfx_cues,
                "estimated_duration_seconds": resp.estimated_duration_seconds,
            },
        )
        self._artifacts.write_stage_artifact(
            project_id,
            "script.json",
            resp.model_dump(mode="json"),
        )

    async def _check_budget(self, override_budget: bool) -> None:
        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

    async def generate_research(
        self, project_id: str, payload: ResearchGenerateRequest
    ) -> ResearchDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        await self._check_budget(payload.override_budget)
        logger.info(
            "[Research] Gathering verified facts for project=%s topic='%s'...",
            project_id,
            project["topic"],
        )

        system_prompt = (
            "You are a factual documentary researcher. Collect verified facts, timelines, "
            "key people/organizations, discoveries, evidence, controversies, caveats, and real "
            "source URLs. NEVER invent or fabricate URLs. Clearly classify every claim into "
            "'verified', 'reasonable_interpretation', 'speculation', or 'fictional_storytelling'."
        )
        refs = project.get("reference_urls") or []
        ref_line = f"\nCreator Reference URLs: {', '.join(refs[:5])}" if refs else ""
        extra_proj = (
            f"\nProject Instructions: {project.get('additional_instructions')}"
            if project.get("additional_instructions")
            else ""
        )
        focus = (
            f"\nExtra focus instructions: {payload.focus_instructions}"
            if payload.focus_instructions
            else ""
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Production Mode: {project.get('production_mode', 'documentary')}\n"
            f"Category: {project['category']}\n"
            f"Content Style: {project['content_style']}\n"
            f"Target Audience: {project.get('target_audience', 'General audience')}\n"
            f"Tone: {project.get('tone', 'Engaging & informative')}\n"
            f"Target Language for downstream script: {project['language']}"
            f"{ref_line}{extra_proj}{focus}"
        )
        if is_time_sensitive(
            str(project.get("topic") or ""),
            str(project.get("additional_instructions") or "")[:4000],
        ):
            d = today()
            user_prompt += (
                f"\n\nTIME-SENSITIVE TOPIC: research what is true as of {human_date(d)}. Search "
                "for the newest reports first, give every news fact its publish date, prefer the "
                f"last 7 days, and label anything from before {d.year} as background, never as "
                "current."
            )
        creator_ctx = context_block(project)
        if creator_ctx:
            user_prompt = f"{user_prompt}\n\n{creator_ctx}"

        result = await self._executor.execute_structured(
            task_type=TaskType.RESEARCH,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIResearchOutput,
            enable_search=True,
        )
        data = result.parsed_json or {}
        valid_sources, rejected_urls = _merge_and_validate_sources(
            list(data.get("sources") or []), result.grounding_urls
        )

        # Also sanitize source_urls attached to individual facts
        facts = []
        for fact in data.get("important_facts") or []:
            raw_urls = fact.get("source_urls") or []
            clean_urls = [u for u in raw_urls if is_valid_http_url(u)]
            for u in raw_urls:
                if u and not is_valid_http_url(u) and u not in rejected_urls:
                    rejected_urls.append(u)
            facts.append({**fact, "source_urls": clean_urls})

        doc_fields = {
            "overview": data.get("overview", ""),
            "important_facts": facts,
            "timeline": data.get("timeline") or [],
            "key_people_and_orgs": data.get("key_people_and_orgs") or [],
            "interesting_discoveries": data.get("interesting_discoveries") or [],
            "supporting_evidence": data.get("supporting_evidence") or [],
            "potential_controversies": data.get("potential_controversies") or [],
            "important_caveats": data.get("important_caveats") or [],
            "rejected_source_urls": rejected_urls,
            "status": "draft",
            "approved_at": None,
            "provider": result.provider,
            "model": result.model,
            "fallback_used": result.fallback_used,
            "original_provider": result.original_provider,
            "original_model": result.original_model,
            "original_error": result.original_error,
            "estimated_cost_usd": result.estimated_cost_usd,
        }
        saved_doc, saved_sources = await self._rs_repo.save_research(
            project_id=project_id, doc_fields=doc_fields, sources=valid_sources
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.RESEARCH.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
        )
        resp = ResearchDocumentResponse(
            **saved_doc,
            sources=[SourceResponse(**s) for s in saved_sources],
        )
        if self._artifacts is not None:
            self._artifacts.write_stage_artifact(
                project_id, "research.json", resp.model_dump(mode="json")
            )
            self._artifacts.append_log(
                project_id,
                f"Research generated ({result.provider}/{result.model}, {len(saved_sources)} sources).",
            )
        return resp

    async def get_research(self, project_id: str) -> ResearchDocumentResponse:
        await self._project_repo.get_project(project_id)
        res = await self._rs_repo.get_latest_research(project_id)
        if res is None:
            raise NotFoundError("ResearchDocument", project_id)
        doc, sources = res
        return ResearchDocumentResponse(**doc, sources=[SourceResponse(**s) for s in sources])

    async def update_research(
        self, project_id: str, payload: ResearchUpdateRequest
    ) -> ResearchDocumentResponse:
        await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_research(project_id)
        if current is None:
            raise NotFoundError("ResearchDocument", project_id)
        doc, _ = current

        updates = payload.model_dump(exclude_unset=True, exclude={"sources"}, mode="json")
        sources_payload = (
            [s.model_dump(mode="json") for s in payload.sources]
            if payload.sources is not None
            else None
        )
        updated_doc, updated_sources = await self._rs_repo.update_research(
            research_id=doc["id"],
            project_id=project_id,
            updates=updates,
            replace_sources=sources_payload,
        )
        return ResearchDocumentResponse(
            **updated_doc, sources=[SourceResponse(**s) for s in updated_sources]
        )

    async def approve_research(self, project_id: str) -> ResearchDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_research(project_id)
        if current is None:
            raise WorkflowPreconditionError(
                "No research document exists yet to approve.",
                recovery_hint="Generate research first before approving.",
            )
        doc, _ = current
        updated_doc, updated_sources = await self._rs_repo.update_research(
            research_id=doc["id"],
            project_id=project_id,
            updates={"status": "approved", "approved_at": utc_now()},
        )
        if project.get("current_stage") == ProductionStage.RESEARCH.value:
            await self._rs_repo.update_project_stage(project_id, ProductionStage.SCRIPT.value)
        return ResearchDocumentResponse(
            **updated_doc, sources=[SourceResponse(**s) for s in updated_sources]
        )

    async def generate_script(
        self, project_id: str, payload: ScriptGenerateRequest
    ) -> ScriptDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        research_pair = await self._rs_repo.get_latest_research(project_id)
        mode_has_research = "research" in stages_for_mode(project.get("production_mode"))
        if research_pair is None and not mode_has_research:
            # Modes without a research stage (e.g. motion graphics) write from the brief alone.
            research_pair = ({"overview": "", "important_facts": []}, [])
        if research_pair is None or (
            research_pair[0].get("status", "approved") != "approved"
            and not project.get("autonomous_mode")
        ):
            raise WorkflowPreconditionError(
                "Research must be reviewed and approved before generating a script.",
                code="RESEARCH_NOT_APPROVED",
                recovery_hint="Review and approve the research document first.",
            )
        await self._check_budget(payload.override_budget)
        logger.info(
            "[Script] Writing %s script for project=%s (target=%ss)...",
            project["language"],
            project_id,
            project["target_duration_seconds"],
        )

        research_doc, sources = research_pair
        target_seconds = int(project["target_duration_seconds"])
        # Measured spoken pace incl. pauses between lines (Gemini TTS): ~150 words/min.
        # Aim a little under so the cut lands on the target. (The old floor of 80 words made
        # a 30 s video run 40+ s.)
        wpm = 140 if project["language"] == "English" else 130
        target_words = max(30, round((target_seconds / 60) * wpm))
        style = await load_project_style(self._project_repo._db, project)
        if style.speech_density < 1.0:
            # Action-led formats (slapstick) leave most of the runtime to silent gags.
            target_words = max(12, round(target_words * style.speech_density))

        hinglish_guidance = ""
        if project["language"] == ProjectLanguage.BHOJPURI.value:
            hinglish_guidance = (
                "\nBhojpuri Style: Write in natural spoken Bhojpuri (Bihar / eastern UP) in "
                "Devanagari script, the way people actually talk, not Hindi with a few Bhojpuri "
                "words: use forms like बा / बानी / बाटे, नइखे, रउआ / रउआ के, हमनी, हमार, "
                "आ (and), खातिर, के (of), लीं / दीं (polite imperative), सकेनी. Keep brand names, "
                "place names, phone numbers and English product words exactly as given."
            )
        elif project["language"] == ProjectLanguage.HINGLISH.value:
            script_pref = (
                "Roman script (natural conversational Hindi + English words in Latin alphabet, e.g., 'Imagine karo ek aisi jagah...')"
                if payload.hinglish_script_style == HinglishScriptStyle.ROMAN
                else "Devanagari script for Hindi words blended naturally with English technical terms"
            )
            hinglish_guidance = (
                f"\nHinglish Style: Use natural conversational Indian Hinglish in {script_pref}. "
                "Avoid robotic word-for-word translation or unnatural code-switching."
            )

        system_prompt = (
            "You are an expert YouTube scriptwriter and showrunner tailored for Indian & global audiences. "
            "Adapt narrative structure to the project's Production Mode and Content Style rather than forcing a single template. "
            "Provide a clear video_premise, strong hook, story_outline, section-by-section narration, "
            "and suggested music_cues and sfx_cues."
        )
        facts_summary = "\n".join(
            f"- [{f.get('verification_status', 'verified')}] {f.get('claim', '')}"
            for f in (research_doc.get("important_facts") or [])[:12]
        )
        extra = (
            f"\nExtra instructions: {payload.additional_instructions}"
            if payload.additional_instructions
            else ""
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Title: {project['title']}\n"
            f"Production Mode: {project.get('production_mode', 'documentary')}\n"
            f"Language: {project['language']} ({payload.hinglish_script_style.value} preference)"
            f"{hinglish_guidance}\n"
            f"Style: {project['content_style']}\n"
            f"Target Audience: {project.get('target_audience', 'General audience')}\n"
            f"Tone: {project.get('tone', 'Engaging & informative')}\n"
            f"Visual Style: {project.get('visual_style', '')}\n"
            f"Target Duration: {target_seconds} seconds. HARD LIMIT: about {target_words} spoken "
            f"words in total across all sections (it must fit in {target_seconds}s when read aloud).\n"
            f"Research Overview: {research_doc.get('overview', '')}\n"
            f"Key Facts:\n{facts_summary}\n"
            f"Verified Source Count: {len(sources)}"
            f"{extra}"
        )
        style_brief = style.script_brief()
        if style_brief:
            user_prompt = f"{user_prompt}\n\n{style_brief}"
        creator_ctx = context_block(project)
        if creator_ctx:
            user_prompt = f"{user_prompt}\n\n{creator_ctx}"

        # The creator may have written the script themselves: then it is used word for word.
        creator = project.get("creator_script")
        if creator is None:
            creator = await extract_creator_script(self._executor, project) or {}
            await self._project_repo.set_creator_script(project_id, creator)
            project["creator_script"] = creator
        if creator:
            return await self._save_creator_script(
                project_id, project, research_doc, payload, creator, target_seconds
            )

        result = await self._executor.execute_structured(
            task_type=TaskType.TEXT,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIScriptOutput,
            enable_search=False,
        )
        parsed = result.parsed_json or {}
        locked = locked_numbers(str(project.get("additional_instructions") or ""))
        for sec in parsed.get("sections") or []:
            if isinstance(sec, dict) and sec.get("narration_text"):
                sec["narration_text"] = enforce_numbers(str(sec["narration_text"]), locked)
        sections = [ScriptSection(**s) for s in parsed.get("sections") or []]
        full_text, word_count, est_seconds, fit_note = compute_script_metrics(
            parsed.get("hook", ""), sections, target_seconds
        )
        validate_script_language(project["language"], payload.hinglish_script_style, full_text)

        script_fields: dict[str, Any] = {
            "research_id": research_doc.get("id"),
            "language": project["language"],
            "hinglish_script_style": payload.hinglish_script_style.value,
            "title": parsed.get("title", project["title"]),
            "video_premise": parsed.get("video_premise") or "",
            "hook": parsed.get("hook", ""),
            "story_outline": parsed.get("story_outline") or [],
            "sections": [s.model_dump(mode="json") for s in sections],
            "music_cues": parsed.get("music_cues") or [],
            "sfx_cues": parsed.get("sfx_cues") or [],
            "full_text": full_text,
            "word_count": word_count,
            "estimated_duration_seconds": est_seconds,
            "target_duration_seconds": target_seconds,
            "duration_fit_note": fit_note,
            "status": "draft",
            "approved_at": None,
            "provider": result.provider,
            "model": result.model,
            "fallback_used": result.fallback_used,
            "original_provider": result.original_provider,
            "original_model": result.original_model,
            "original_error": result.original_error,
            "estimated_cost_usd": result.estimated_cost_usd,
        }
        saved = await self._rs_repo.save_script(
            project_id=project_id,
            script_fields=script_fields,
            change_summary=f"Initial AI generation ({result.provider}/{result.model})",
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.TEXT.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
        )
        resp = ScriptDocumentResponse(**saved)
        self._persist_script_artifacts(project_id, project, resp)
        return resp

    async def _save_creator_script(
        self,
        project_id: str,
        project: dict[str, Any],
        research_doc: dict[str, Any],
        payload: Any,
        creator: dict[str, Any],
        target_seconds: int,
    ) -> ScriptDocumentResponse:
        """Script built from the creator's own lines (verified against the brief, unchanged)."""
        sections = [
            ScriptSection(
                section_id=f"creator_{i}",
                title=sc.get("title") or f"Scene {i}",
                purpose=str(sc.get("visual_direction") or "")[:400],
                narration_text=" ".join(sc["voiceover_lines"]),
                estimated_duration_seconds=max(1, min(3600, 3 * len(sc["voiceover_lines"]))),
            )
            for i, sc in enumerate(creator["scenes"], start=1)
            if sc.get("voiceover_lines")
        ]
        hook = creator["scenes"][0]["voiceover_lines"][0] if creator["scenes"] else ""
        full_text, word_count, est_seconds, fit_note = compute_script_metrics(
            hook, sections, target_seconds
        )
        script_fields: dict[str, Any] = {
            "research_id": research_doc.get("id"),
            "language": project["language"],
            "hinglish_script_style": payload.hinglish_script_style.value,
            "title": project["title"],
            "video_premise": "Creator-written script, used word for word.",
            "hook": hook,
            "story_outline": [sc.get("title", "") for sc in creator["scenes"]],
            "sections": [s.model_dump(mode="json") for s in sections],
            "music_cues": [],
            "sfx_cues": [],
            "full_text": full_text,
            "word_count": word_count,
            "estimated_duration_seconds": est_seconds,
            "target_duration_seconds": target_seconds,
            "duration_fit_note": fit_note,
            "status": "draft",
            "approved_at": None,
            "provider": "creator",
            "model": "verbatim",
            "fallback_used": False,
            "original_provider": None,
            "original_model": None,
            "original_error": None,
            "estimated_cost_usd": 0.0,
            "creator_verbatim": True,
        }
        saved = await self._rs_repo.save_script(
            project_id=project_id,
            script_fields=script_fields,
            change_summary="Creator-written script used verbatim",
        )
        resp = ScriptDocumentResponse(**saved)
        self._persist_script_artifacts(project_id, project, resp)
        return resp

    async def get_script(self, project_id: str) -> ScriptDocumentResponse:
        await self._project_repo.get_project(project_id)
        doc = await self._rs_repo.get_latest_script(project_id)
        if doc is None:
            raise NotFoundError("Script", project_id)
        return ScriptDocumentResponse(**doc)

    async def update_script(
        self, project_id: str, payload: ScriptUpdateRequest
    ) -> ScriptDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_script(project_id)
        if current is None:
            raise NotFoundError("Script", project_id)

        full_text, word_count, est_seconds, fit_note = compute_script_metrics(
            payload.hook, payload.sections, int(project["target_duration_seconds"])
        )
        new_version = int(current.get("current_version") or 1) + 1
        updated = await self._rs_repo.update_script_with_version(
            script_id=current["id"],
            project_id=project_id,
            updates={
                "title": payload.title.strip(),
                "hook": payload.hook.strip(),
                "sections": [s.model_dump(mode="json") for s in payload.sections],
                "full_text": full_text,
                "word_count": word_count,
                "estimated_duration_seconds": est_seconds,
                "duration_fit_note": fit_note,
            },
            new_version_number=new_version,
            change_summary=payload.change_summary,
        )
        resp = ScriptDocumentResponse(**updated)
        self._persist_script_artifacts(project_id, project, resp)
        return resp

    async def transform_section(
        self,
        project_id: str,
        section_id: str,
        payload: SectionTransformRequest,
    ) -> ScriptDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_script(project_id)
        if current is None:
            raise NotFoundError("Script", project_id)

        sections = [ScriptSection(**s) for s in current["sections"]]
        target_idx = next(
            (i for i, sec in enumerate(sections) if sec.section_id == section_id),
            None,
        )
        if target_idx is None:
            raise NotFoundError("ScriptSection", section_id)

        await self._check_budget(payload.override_budget)
        target_section = sections[target_idx]
        logger.info(
            "[Script] Transforming section '%s' (%s) for project=%s...",
            target_section.title,
            payload.action.value,
            project_id,
        )

        action_instructions = {
            SectionTransformAction.REGENERATE: "Rewrite this section freshly while keeping continuity.",
            SectionTransformAction.EXPAND: "Expand this section with deeper storytelling, examples, and pacing.",
            SectionTransformAction.SHORTEN: "Make this section tighter and punchier without losing meaning.",
            SectionTransformAction.IMPROVE_HOOK: "Make the opening hook and curiosity pull dramatically stronger.",
            SectionTransformAction.IMPROVE_STORYTELLING: "Enhance emotional pacing, transitions, and narrative flow.",
            SectionTransformAction.CHANGE_TONE: f"Rewrite this section in tone: {payload.tone or 'cinematic and engaging'}.",
        }[payload.action]

        system_prompt = (
            "You are revising ONLY ONE section of an existing video script. "
            f"Keep language strictly '{current['language']}' ({current['hinglish_script_style']} script)."
        )
        user_prompt = (
            f"Project Topic: {project['topic']}\n"
            f"Action: {action_instructions}\n"
            f"Additional notes: {payload.instructions or 'None'}\n"
            f"Current Section Title: {target_section.title}\n"
            f"Current Section Purpose: {target_section.purpose}\n"
            f"Current Narration Text:\n{target_section.narration_text}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AISectionTransformOutput,
            enable_search=False,
        )
        parsed = result.parsed_json or {}

        # Replace ONLY target_idx; unrelated sections remain byte-for-byte untouched
        sections[target_idx] = ScriptSection(
            section_id=target_section.section_id,
            title=parsed.get("title", target_section.title),
            purpose=target_section.purpose,
            narration_text=parsed.get("narration_text", target_section.narration_text),
            curiosity_moment=parsed.get("curiosity_moment", target_section.curiosity_moment),
            estimated_duration_seconds=int(
                parsed.get("estimated_duration_seconds", target_section.estimated_duration_seconds)
            ),
        )

        full_text, word_count, est_seconds, fit_note = compute_script_metrics(
            current["hook"], sections, int(project["target_duration_seconds"])
        )
        new_version = int(current.get("current_version") or 1) + 1
        updated = await self._rs_repo.update_script_with_version(
            script_id=current["id"],
            project_id=project_id,
            updates={
                "sections": [s.model_dump(mode="json") for s in sections],
                "full_text": full_text,
                "word_count": word_count,
                "estimated_duration_seconds": est_seconds,
                "duration_fit_note": fit_note,
                "provider": result.provider,
                "model": result.model,
                "fallback_used": result.fallback_used,
                "original_provider": result.original_provider,
                "original_model": result.original_model,
                "original_error": result.original_error,
            },
            new_version_number=new_version,
            change_summary=f"Section '{section_id}': {payload.action.value}",
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
        )
        resp = ScriptDocumentResponse(**updated)
        self._persist_script_artifacts(project_id, project, resp)
        return resp

    async def list_versions(self, project_id: str) -> ScriptVersionListResponse:
        await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_script(project_id)
        if current is None:
            return ScriptVersionListResponse(items=[], total=0)
        versions = await self._rs_repo.list_script_versions(project_id, current["id"])
        items = [ScriptVersionResponse(**v) for v in versions]
        return ScriptVersionListResponse(items=items, total=len(items))

    async def restore_version(self, project_id: str, version_number: int) -> ScriptDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_script(project_id)
        if current is None:
            raise NotFoundError("Script", project_id)
        target_ver = await self._rs_repo.get_script_version(
            project_id, current["id"], version_number
        )
        sections = [ScriptSection(**s) for s in target_ver["sections"]]
        full_text, word_count, est_seconds, fit_note = compute_script_metrics(
            target_ver["hook"], sections, int(project["target_duration_seconds"])
        )
        new_version = int(current.get("current_version") or 1) + 1
        updated = await self._rs_repo.update_script_with_version(
            script_id=current["id"],
            project_id=project_id,
            updates={
                "title": target_ver["title"],
                "hook": target_ver["hook"],
                "sections": target_ver["sections"],
                "full_text": full_text,
                "word_count": word_count,
                "estimated_duration_seconds": est_seconds,
                "duration_fit_note": fit_note,
            },
            new_version_number=new_version,
            change_summary=f"Restored from version v{version_number}",
        )
        resp = ScriptDocumentResponse(**updated)
        self._persist_script_artifacts(project_id, project, resp)
        return resp

    async def approve_script(self, project_id: str) -> ScriptDocumentResponse:
        project = await self._project_repo.get_project(project_id)
        current = await self._rs_repo.get_latest_script(project_id)
        if current is None:
            raise WorkflowPreconditionError(
                "No script exists yet to approve.",
                recovery_hint="Generate a script first before approving.",
            )
        new_version = int(current.get("current_version") or 1)
        updated = await self._rs_repo.update_script_with_version(
            script_id=current["id"],
            project_id=project_id,
            updates={"status": "approved", "approved_at": utc_now()},
            new_version_number=new_version + 1,
            change_summary="Approved script for character & storyboard production",
        )
        await self._rs_repo.update_project_stage(project_id, ProductionStage.CHARACTERS.value)
        resp = ScriptDocumentResponse(**updated)
        self._persist_script_artifacts(project_id, project, resp)
        return resp
