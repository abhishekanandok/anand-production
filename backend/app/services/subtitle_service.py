"""SRT and ASS subtitle generation with speaker colors and word-level timing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.schemas.render import SubtitleConfig

# ASS BGR color codes (&H00BBGGRR) for distinct speakers
SPEAKER_ASS_COLORS: tuple[str, ...] = (
    "&H00FFFFFF",  # Crisp white
    "&H00F7C34F",  # Cyan-blue
    "&H0084C781",  # Soft emerald
    "&H00658AFF",  # Warm coral
    "&H004FD5FF",  # Amber gold
)


@dataclass(frozen=True)
class SubtitleCue:
    index: int
    start_sec: float
    end_sec: float
    speaker_key: str
    speaker_name: str
    text: str
    word_timings: tuple[dict[str, Any], ...] = ()


def _format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _format_ass_ts(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    hrs, rem = divmod(cs_total, 360_000)
    mins, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hrs:d}:{mins:02d}:{secs:02d}.{cs:02d}"


def build_subtitle_cues(dialogues: list[dict[str, Any]]) -> list[SubtitleCue]:
    """Derive monotonic sequential subtitle cues from ordered project dialogues."""
    cues: list[SubtitleCue] = []
    cursor = 0.0
    idx = 1
    for d in dialogues:
        text = (d.get("text") or "").strip()
        if not text:
            continue
        dur = float(d.get("duration_seconds") or 0.0)
        if dur <= 0:
            dur = max(1.2, len(text.split()) / 2.3)
        pause = max(0.0, float(d.get("pause_after_ms") or 350) / 1000.0)
        start = round(cursor, 3)
        end = round(cursor + dur, 3)
        cues.append(
            SubtitleCue(
                index=idx,
                start_sec=start,
                end_sec=end,
                speaker_key=d.get("speaker_key") or "narrator",
                speaker_name=d.get("speaker_name") or "Narrator",
                text=text,
                word_timings=tuple(d.get("word_timings") or ()),
            )
        )
        cursor = end + pause
        idx += 1
    return cues


def render_srt(cues: list[SubtitleCue], show_speaker_labels: bool = True) -> str:
    """Format cues as valid UTF-8 SRT subtitles."""
    blocks: list[str] = []
    for cue in cues:
        prefix = f"[{cue.speaker_name}] " if show_speaker_labels else ""
        blocks.append(
            f"{cue.index}\n"
            f"{_format_srt_ts(cue.start_sec)} --> {_format_srt_ts(cue.end_sec)}\n"
            f"{prefix}{cue.text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def _word_highlighted_text(
    text: str, duration_sec: float, word_timings: tuple[dict[str, Any], ...] = ()
) -> str:
    if word_timings:
        parts: list[str] = []
        for wt in word_timings:
            word = str(wt.get("word") or "").strip()
            if not word:
                continue
            w_dur = max(0.05, float(wt.get("end", 0.0)) - float(wt.get("start", 0.0)))
            cs = max(5, int(round(w_dur * 100)))
            parts.append(f"{{\\k{cs}}}{word}")
        if parts:
            return " ".join(parts)

    words = text.split()
    if not words:
        return text
    total_cs = max(10, int(round(duration_sec * 100)))
    per_word = max(5, total_cs // len(words))
    return " ".join(f"{{\\k{per_word}}}{w}" for w in words)


def render_ass(
    cues: list[SubtitleCue],
    config: SubtitleConfig,
    width: int,
    height: int,
) -> str:
    """Format cues as styled ASS subtitles with speaker colors and alignment."""
    alignment = {"bottom": 2, "center": 5, "top": 8}[config.position]
    margin_v = 60 if config.position == "bottom" else 40

    speaker_styles: dict[str, str] = {}
    style_lines: list[str] = []
    unique_speakers = list(dict.fromkeys(c.speaker_key for c in cues)) or ["narrator"]

    for i, spk in enumerate(unique_speakers):
        style_name = f"Speaker_{i}"
        speaker_styles[spk] = style_name
        color = (
            SPEAKER_ASS_COLORS[i % len(SPEAKER_ASS_COLORS)]
            if config.use_speaker_colors
            else "&H00FFFFFF"
        )
        style_lines.append(
            f"Style: {style_name},{config.font_name},{config.font_size},{color},&H0000FFFF,"
            f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,1,{alignment},40,40,{margin_v},1"
        )

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "\n".join(style_lines)
        + "\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    for cue in cues:
        style = speaker_styles.get(cue.speaker_key, "Speaker_0")
        body = (
            _word_highlighted_text(cue.text, cue.end_sec - cue.start_sec, cue.word_timings)
            if config.word_highlighting
            else cue.text
        )
        label = f"{{\\b1}}{cue.speaker_name}: {{\\b0}}" if config.show_speaker_labels else ""
        events.append(
            f"Dialogue: 0,{_format_ass_ts(cue.start_sec)},{_format_ass_ts(cue.end_sec)},"
            f"{style},{cue.speaker_name},0,0,0,,{label}{body}"
        )

    return header + "\n".join(events) + "\n"
