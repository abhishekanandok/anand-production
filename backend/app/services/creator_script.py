"""Creator-written scripts and locked facts.

When a creator's brief already contains the video's script (scenes, voice-over lines, on-screen
text), the studio must use it word for word: an AI rewrite drifts (wrong language, invented
claims, a changed phone number or place name). This module:

* asks Gemini to pull the scenes, voice-over lines and on-screen text out of the brief, then
  VERIFIES every extracted string against the brief and keeps the brief's own characters (never
  the model's), dropping anything the creator did not write;
* extracts locked facts (phone numbers) and repairs any digits that drift in generated text.
"""

from __future__ import annotations

import difflib
import logging
import re
import unicodedata
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import TaskType

logger = logging.getLogger(__name__)

_PHONE_RE = re.compile(r"(?<![\d])(?:\+?\d[\d\s\-–]{5,18}\d)(?![\d])")
_QUOTE_CHARS = "\"'“”‘’«»„"
_MIN_BRIEF_CHARS = 200


# ------------------------------------------------------------------ locked numbers


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def locked_numbers(text: str) -> list[str]:
    """Phone-like digit sequences (7-13 digits) the creator wrote; they must never change."""
    found: list[str] = []
    for m in _PHONE_RE.finditer(text or ""):
        d = _digits(m.group(0))
        if 7 <= len(d) <= 13 and d not in found:
            found.append(d)
    return found


def enforce_numbers(text: str, locked: list[str]) -> str:
    """Replace phone-like numbers that are not locked: with the locked one when there is
    exactly one (the usual 'call now' case), otherwise remove them."""
    if not text or not locked:
        return text

    def _fix(m: re.Match[str]) -> str:
        raw = m.group(0)
        d = _digits(raw)
        if not 7 <= len(d) <= 13 or d in locked:
            return raw
        if len(locked) == 1:
            logger.info("[Facts] replaced drifted number %s with %s", d, locked[0])
            return locked[0]
        return ""

    return _PHONE_RE.sub(_fix, text)


# ------------------------------------------------------------------ extraction


class AICreatorScene(BaseModel):
    title: str = Field(default="", max_length=200)
    visual_direction: str = Field(default="", max_length=2000)
    voiceover_lines: list[str] = Field(default_factory=list)
    on_screen_text: list[str] = Field(default_factory=list)


class AICreatorScript(BaseModel):
    has_script: bool = False
    voice_direction: str = Field(default="", max_length=600)
    scenes: list[AICreatorScene] = Field(default_factory=list)
    final_screen_text: list[str] = Field(default_factory=list)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = s.replace("–", "-").replace("—", "-")
    for q in _QUOTE_CHARS:
        s = s.replace(q, "")
    return " ".join(s.split()).strip()


def _brief_segments(brief: str) -> list[str]:
    """Candidate exact strings in the brief: quoted runs, lines and bullet items."""
    segs: list[str] = []
    for m in re.finditer(r"[\"“](.+?)[\"”]", brief, flags=re.S):
        segs.append(m.group(1).strip())
    for line in brief.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if line:
            segs.append(line)
            # "LABEL: value" lines: the value alone is a candidate too
            if ":" in line:
                segs.append(line.split(":", 1)[1].strip())
    return [s for s in segs if s]


def verify_against_brief(candidate: str, brief: str, segments: list[str]) -> str | None:
    """The brief's own text for this candidate, or None if the creator never wrote it."""
    cand = _norm(candidate)
    if len(cand) < 2:
        return None
    brief_n = _norm(brief)
    if cand in brief_n:
        # Use the creator's characters (quotes stripped) rather than the model's copy.
        for seg in segments:
            if _norm(seg) == cand:
                return seg.strip(_QUOTE_CHARS + " ")
        return cand
    best, score = None, 0.0
    for seg in segments:
        r = difflib.SequenceMatcher(None, cand, _norm(seg)).ratio()
        if r > score:
            best, score = seg, r
    if best is not None and score >= 0.9:
        return best.strip(_QUOTE_CHARS + " ")
    return None


async def extract_creator_script(executor: Any, project: dict[str, Any]) -> dict[str, Any] | None:
    """Scenes + exact lines when the brief is itself a script; None otherwise."""
    brief = str(project.get("additional_instructions") or "")
    if len(brief) < _MIN_BRIEF_CHARS:
        return None
    result = await executor.execute_structured(
        task_type=TaskType.STRUCTURE,
        system_prompt=(
            "A creator wrote a brief for a video. Decide whether it already contains the "
            "video's own SCRIPT: explicit voice-over / dialogue lines to be spoken. If it does, "
            "extract it in order: each scene's title, its visual direction, its voice-over "
            "lines and its on-screen text, plus any final screen / end card text. COPY EVERY "
            "VOICE-OVER LINE AND ON-SCREEN TEXT EXACTLY, character for character, in the "
            "original script and language (Devanagari stays Devanagari), with the same "
            "numbers, names and punctuation. Never translate, correct, shorten, merge or add "
            "lines. Put a call to action that is spoken as a voice-over line. Leave "
            "voice_direction as the creator's own audio/voice instructions. If the brief only "
            "describes a topic (no spoken lines), return has_script=false and no scenes."
        ),
        user_prompt=f"BRIEF:\n{brief[:12000]}",
        response_schema=AICreatorScript,
    )
    data = result.parsed_json or {}
    if not data.get("has_script"):
        return None

    segments = _brief_segments(brief)
    scenes: list[dict[str, Any]] = []
    dropped = 0
    for raw in data.get("scenes") or []:
        lines = []
        for line in raw.get("voiceover_lines") or []:
            exact = verify_against_brief(str(line), brief, segments)
            if exact:
                lines.append(exact)
            else:
                dropped += 1
        texts = []
        for item in raw.get("on_screen_text") or []:
            exact = verify_against_brief(str(item), brief, segments)
            if exact:
                texts.append(exact)
        if lines or texts:
            scenes.append(
                {
                    "title": str(raw.get("title") or f"Scene {len(scenes) + 1}")[:200],
                    "visual_direction": str(raw.get("visual_direction") or "")[:2000],
                    "voiceover_lines": lines,
                    "on_screen_text": texts,
                }
            )
    final_text = [
        t
        for t in (
            verify_against_brief(str(x), brief, segments)
            for x in data.get("final_screen_text") or []
        )
        if t
    ]
    if not any(s["voiceover_lines"] for s in scenes):
        return None
    if dropped:
        logger.info("[CreatorScript] dropped %d line(s) not found in the brief", dropped)
    return {
        "scenes": scenes,
        "final_screen_text": final_text,
        "voice_direction": str(data.get("voice_direction") or "")[:600],
        "locked_numbers": locked_numbers(brief),
    }


def creator_scene_block(creator: dict[str, Any] | None) -> str:
    """Storyboard instructions for a creator-written script."""
    if not creator:
        return ""
    parts = [
        "CREATOR'S OWN SCENE PLAN (follow it in this order; it is the brief, not a suggestion). "
        "Copy on_screen_text EXACTLY from the lists below (never invent other slogans, claims, "
        "numbers or brand names) and never ask the image/video model to draw text:"
    ]
    for i, s in enumerate(creator.get("scenes") or [], start=1):
        ost = " | ".join(s.get("on_screen_text") or []) or "(none)"
        parts.append(
            f"Scene {i} - {s.get('title', '')}: {s.get('visual_direction', '')[:700]}\n"
            f"  Voice-over: {' / '.join(s.get('voiceover_lines') or [])}\n"
            f"  On-screen text: {ost}"
        )
    if creator.get("final_screen_text"):
        parts.append("Final screen text: " + " | ".join(creator["final_screen_text"]))
    return "\n".join(parts)


def allowed_screen_text(creator: dict[str, Any] | None) -> set[str]:
    if not creator:
        return set()
    out = {_norm(t) for s in creator.get("scenes") or [] for t in s.get("on_screen_text") or []}
    out |= {_norm(t) for t in creator.get("final_screen_text") or []}
    return {t for t in out if t}


def filter_screen_text(text: str, creator: dict[str, Any] | None, locked: list[str]) -> str:
    """Keep only on-screen lines the creator wrote (creator scripts); fix numbers everywhere."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    allowed = allowed_screen_text(creator)
    if allowed:
        lines = [
            ln
            for ln in lines
            if _norm(ln) in allowed or any(_norm(ln) in a for a in allowed)
        ]
    return enforce_numbers("\n".join(lines), locked)
