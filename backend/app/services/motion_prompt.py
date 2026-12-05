"""Prompts for the AI video model: turn a storyboard shot into acting, camera and lip-sync."""

from __future__ import annotations

import re
from typing import Any

from app.services.style_context import ProjectStyle, ensure_visual_prompt

_LINE_LABEL = re.compile(r"\s*,?\s*(speaking|says|saying|delivering)?\s*line\s+L\d+\b", re.I)


def _clean(text: Any, limit: int = 400) -> str:
    # Planner sometimes writes "speaking line L3"; the real words are added separately.
    return " ".join(_LINE_LABEL.sub("", str(text or "")).split())[:limit]


_QUOTED = re.compile(r"[\"“”'‘’«»]([^\"“”'‘’«»]{2,120})[\"“”'‘’«»]")
_LONG_DIGITS = re.compile(r"\+?\d[\d\s\-]{4,}\d")
_DEVANAGARI_RUN = re.compile(r"[ऀ-ॿ][ऀ-ॿ\s।,!?\-]*")
_TEXT_ASKS = re.compile(
    r"\b(?:on-?screen text|text overlays?|captions?|title cards?|headlines?|lettering|"
    r"signage|signboards?|banners?|logos?|phone numbers?|hud|text)\b",
    re.I,
)
# Brand names written in capitals (e.g. "NURSHING TRADERS") invite the model to letter them.
_CAPS_RUN = re.compile(r"\b[A-Z][A-Z&'.\-]{2,}(?:\s+[A-Z][A-Z&'.\-]{1,})*\b")


def strip_text_requests(text: str) -> str:
    """Remove what an image/video model would try to draw as text (quoted copy, long numbers,
    Devanagari words, capitalised brand names, 'logo', 'banner', 'HUD'...). AI models misspell
    text, so exact text is burned in by our renderer instead."""
    out = _QUOTED.sub("", text or "")
    out = _LONG_DIGITS.sub("", out)
    out = _DEVANAGARI_RUN.sub("", out)
    out = _TEXT_ASKS.sub("", out)
    out = _CAPS_RUN.sub("", out)
    out = re.sub(r"\s+([,.;:])", r"\1", out)
    out = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", out)
    return " ".join(out.split())


NO_TEXT_RULE = (
    "Absolutely no text, letters, numbers, signs, labels, logos or watermarks anywhere in the "
    "frame (blank surfaces where branding would be); keep the upper area uncluttered."
)


def build_keyframe_prompt(
    scene: dict[str, Any], style: ProjectStyle, characters: dict[str, dict[str, Any]]
) -> str:
    """First frame of the shot: same composition the clip will animate from."""
    parts = [strip_text_requests(ensure_visual_prompt(scene))]
    cast = _cast_lines(scene, characters)
    if cast:
        parts.append("Characters in frame: " + "; ".join(cast))
    if scene.get("facial_expressions"):
        parts.append(f"Expressions: {_clean(scene['facial_expressions'], 200)}")
    parts.append(NO_TEXT_RULE)
    return " ".join(p for p in parts if p)[:1800]


def _cast_lines(scene: dict[str, Any], characters: dict[str, dict[str, Any]]) -> list[str]:
    out = []
    for key in scene.get("characters") or []:
        ch = characters.get(str(key))
        if not ch or not ch.get("on_camera", True):
            continue
        look = _clean(ch.get("consistency_instructions") or ch.get("description"), 260)
        out.append(f"{ch['name']} ({look})" if look else str(ch["name"]))
    return out


def build_motion_prompt(
    scene: dict[str, Any], style: ProjectStyle, characters: dict[str, dict[str, Any]]
) -> str:
    """Direct the clip: what moves, how the camera moves, who says which words on camera."""
    medium = style.animation_medium or "Cinematic, photoreal"
    lines: list[str] = [
        f"{medium} video. Animate the attached first frame into a living shot with real motion "
        "and acting; keep the exact characters, design, colours and setting of the image.",
        f"Scene: {strip_text_requests(_clean(scene.get('visual_description'), 600))}",
    ]
    cast = _cast_lines(scene, characters)
    if cast:
        lines.append("On screen: " + "; ".join(cast))
    if scene.get("character_actions"):
        lines.append(f"Action: {_clean(scene['character_actions'], 300)}")
    if scene.get("facial_expressions"):
        lines.append(f"Expressions: {_clean(scene['facial_expressions'], 200)}")
    camera = " ".join(
        x
        for x in (_clean(scene.get("camera_angle"), 80), _clean(scene.get("camera_movement"), 80))
        if x
    )
    if camera:
        lines.append(f"Camera: {camera}, smooth and motivated.")
    if scene.get("lighting") or scene.get("environment"):
        lines.append(
            f"Setting: {_clean(scene.get('environment'), 160)}; lighting: "
            f"{_clean(scene.get('lighting'), 120)}"
        )

    spoken = scene.get("spoken_lines") or []
    on_cam = [s for s in spoken if s.get("on_camera") and str(s.get("text") or "").strip()]
    if on_cam:
        for s in on_cam:
            lines.append(
                f"{s.get('speaker_name') or 'The character'} speaks on camera with accurate "
                f'lip sync and natural gestures, saying: "{_clean(s["text"], 300)}"'
            )
            cue = lip_sync_cue(s)
            if cue:
                lines.append(cue)
        others = {s.get("speaker_name") for s in on_cam}
        lines.append(
            "Only " + ", ".join(sorted(n for n in others if n)) + " moves their lips; "
            "everyone else listens and reacts."
        )
    elif spoken:
        lines.append(
            "A narrator speaks off-screen (voice-over); nobody on screen talks. Characters act, "
            "react and move expressively instead."
        )
    else:
        lines.append("No dialogue in this shot; focus on expressive motion and atmosphere.")
    lines.append(NO_TEXT_RULE)
    suffix = style.image_style_suffix().strip()
    if suffix:
        lines.append(suffix[:500])
    return "\n".join(lines)[:2400]


def lip_sync_cue(line: dict[str, Any], max_words: int = 28) -> str:
    """Exact mouth timing for one on-camera line, from the voice track's word alignment."""
    words = line.get("words") or []
    if not words or line.get("start") is None:
        return ""
    name = line.get("speaker_name") or "The character"
    stamps = ", ".join(
        f"{_clean(w.get('w'), 30)}@{float(w.get('t', 0)):.1f}s" for w in words[:max_words]
    )
    start, end = float(line["start"]), float(line.get("end") or line["start"])
    return (
        f"LIP-SYNC TIMING (seconds from the first frame of this clip): {name}'s mouth is closed "
        f"until {start:.1f}s, moves on every syllable from {start:.1f}s to {end:.1f}s, "
        f"then closes. Each word starts at: {stamps}. Match open-mouth vowels and closed-lip "
        "consonants (m, b, p) to these times."
    )


def build_safe_motion_prompt(
    scene: dict[str, Any], style: ProjectStyle, characters: dict[str, dict[str, Any]]
) -> str:
    """Fallback after a safety block: no quoted dialogue, no risky actions, same look."""
    medium = style.animation_medium or "Cinematic"
    speaking = [
        s.get("speaker_name") for s in scene.get("spoken_lines") or [] if s.get("on_camera")
    ]
    action = (
        f"{', '.join(n for n in speaking if n)} talks cheerfully to the camera with natural lip "
        "movement and friendly gestures."
        if speaking
        else "The characters react with gentle, expressive motion; the camera moves slowly."
    )
    return (
        f"{medium} video. Animate the attached first frame: keep the exact characters, "
        f"colours and setting. {action} Wholesome, family-friendly, calm, everyone safe. "
        "No on-screen text."
    )


def build_safe_keyframe_prompt(
    scene: dict[str, Any], style: ProjectStyle, characters: dict[str, dict[str, Any]]
) -> str:
    """Fallback first frame after a safety block: who is in frame + where, nothing risky.

    Names only: detailed descriptions (especially of child characters' ages and bodies) are
    the most common reason image filters refuse a frame.
    """
    names = [
        str(characters[k]["name"])
        for k in scene.get("characters") or []
        if k in characters and characters[k].get("on_camera", True)
    ]
    who = (
        "friendly cartoon characters " + " and ".join(names)
        if names
        else "a friendly cartoon character"
    )
    place = _clean(scene.get("environment"), 160) or "a bright, friendly room"
    return (
        f"{who}, smiling and talking to the camera in {place}. Medium shot, warm friendly "
        "lighting, wholesome family-friendly scene. No text, captions or watermarks."
    )
