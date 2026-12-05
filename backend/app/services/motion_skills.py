"""Loads motion-design skills (assets/motion-skills: vendored + studio) as prompt craft.

The skills were written for coding agents: each SKILL.md mixes craft rules (story structure,
timing, hooks, composition, safe areas, checklists) with agent tooling instructions and code
samples. Prompts here need the craft, so this loader keeps headings, prose, tables and
checklists, and drops frontmatter, fenced code, "deliver & verify" tool steps and links.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.config import REPO_ROOT

SKILLS_ROOT = REPO_ROOT / "assets" / "motion-skills" / "iart-ai"
# Skills written for this studio (same <pack>/skills/<skill>/SKILL.md layout).
STUDIO_SKILLS_ROOT = REPO_ROOT / "assets" / "motion-skills" / "studio"

_DROP_SECTION = re.compile(
    r"^(deliver|verify|render|install|scripts?|packaged helper|references?|see also|tooling)",
    re.I,
)


@dataclass(frozen=True)
class MotionSkill:
    id: str  # "<pack>/<skill>"
    name: str
    description: str
    craft: str  # condensed guidance
    path: Path


def _condense(markdown: str) -> str:
    body = re.sub(r"\A---\n.*?\n---\n", "", markdown, flags=re.S)
    body = re.sub(r"```.*?```", "", body, flags=re.S)  # code samples
    body = re.sub(r"^>.*$", "", body, flags=re.M)  # helper call-outs
    out: list[str] = []
    skipping = False
    for line in body.splitlines():
        heading = re.match(r"^(#{2,4})\s+(.*)", line)
        if heading:
            skipping = bool(_DROP_SECTION.match(heading.group(2).strip()))
        if skipping:
            continue
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)  # links -> text
        line = re.sub(r"`([^`]+)`", r"\1", line)
        out.append(line.rstrip())
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _parse(path: Path, skill_id: str) -> MotionSkill:
    raw = path.read_text(encoding="utf-8")
    meta = re.search(r"\A---\n(.*?)\n---\n", raw, flags=re.S)
    name = skill_id.split("/")[-1]
    description = ""
    if meta:
        for line in meta.group(1).splitlines():
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
    return MotionSkill(
        id=skill_id, name=name, description=description, craft=_condense(raw), path=path
    )


@lru_cache(maxsize=1)
def all_skills() -> dict[str, MotionSkill]:
    found: dict[str, MotionSkill] = {}
    for root in (SKILLS_ROOT, STUDIO_SKILLS_ROOT):
        if not root.exists():
            continue
        for path in sorted(root.glob("*/skills/*/SKILL.md")):
            pack = path.parents[2].name
            skill_id = f"{pack}/{path.parent.name}"
            found[skill_id] = _parse(path, skill_id)
    return found


def get_skill(skill_id: str) -> MotionSkill | None:
    return all_skills().get(skill_id)


def craft_brief(skill_ids: list[str], *, budget_chars: int = 14000) -> str:
    """Concatenate condensed craft for the given skills, sharing a character budget."""
    skills = [s for s in (get_skill(i) for i in skill_ids) if s is not None]
    if not skills:
        return ""
    # Fair share: short skills keep everything, their unused share goes to the longer ones.
    allowance: dict[str, int] = {}
    remaining = budget_chars
    pending = sorted(skills, key=lambda sk: len(sk.craft))
    while pending:
        share = max(1200, remaining // len(pending))
        sk = pending.pop(0)
        allowance[sk.id] = min(len(sk.craft), share)
        remaining = max(0, remaining - allowance[sk.id])
    parts = []
    for s in skills:
        craft = s.craft
        if len(craft) > allowance[s.id]:
            craft = craft[: allowance[s.id]].rsplit("\n", 1)[0] + "\n[...]"
        parts.append(f"### Craft skill: {s.name}\n{craft}")
    return "\n\n".join(parts)
