"""Burned-in captions made from OUR voice track (never from the video model).

Each dialogue line's word timings (from forced alignment) are placed on the voice track the
same way the render plays it: lines back to back, each followed by its pause. Words are grouped
into short chunks (2-4 words, broken at punctuation and pauses); while a chunk is on screen the
word being spoken is highlighted (yellow by default) and pops slightly, viral-shorts style.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from typing import Any

from app.schemas.render import SubtitleConfig

_BREAK_AFTER = re.compile(r"[.,!?;:।]$")  # । = Devanagari danda
_GAP_BREAK_SECONDS = 0.35
_MAX_CHUNK_CHARS = 20


@dataclass(frozen=True)
class CaptionWord:
    word: str
    start: float
    end: float


@dataclass
class CaptionChunk:
    start: float
    end: float
    speaker_key: str
    words: list[CaptionWord] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(w.word for w in self.words)


def _line_words(d: dict[str, Any], line_start: float, duration: float) -> list[CaptionWord]:
    timings = d.get("word_timings") or []
    out: list[CaptionWord] = []
    for w in timings:
        word = str(w.get("word") or "").strip()
        if word:
            a = line_start + float(w.get("start") or 0.0)
            b = line_start + float(w.get("end") or 0.0)
            out.append(CaptionWord(word, round(a, 3), round(max(b, a + 0.05), 3)))
    if out:
        return out
    # No alignment yet: spread the words evenly across the spoken duration.
    words = str(d.get("text") or "").split()
    step = duration / max(1, len(words))
    return [
        CaptionWord(w, round(line_start + i * step, 3), round(line_start + (i + 1) * step, 3))
        for i, w in enumerate(words)
    ]


def build_caption_chunks(
    dialogues: list[dict[str, Any]], *, max_words: int = 3
) -> list[CaptionChunk]:
    """Word-timed caption chunks on the final voice-track timeline."""
    chunks: list[CaptionChunk] = []
    cursor = 0.0
    for d in dialogues:
        text = str(d.get("text") or "").strip()
        if not text:
            continue
        dur = float(d.get("duration_seconds") or 0.0)
        if dur <= 0:
            dur = max(1.2, len(text.split()) / 2.3)
        pause = max(0.0, float(d.get("pause_after_ms") or 350) / 1000.0)
        words = _line_words(d, cursor, dur)
        speaker = str(d.get("speaker_key") or "narrator")

        current: CaptionChunk | None = None
        for i, w in enumerate(words):
            if current is None:
                current = CaptionChunk(start=w.start, end=w.end, speaker_key=speaker)
            current.words.append(w)
            current.end = w.end
            nxt = words[i + 1] if i + 1 < len(words) else None
            full = len(current.words) >= max_words or len(current.text) >= _MAX_CHUNK_CHARS
            if (
                nxt is None
                or full
                or _BREAK_AFTER.search(w.word)
                or nxt.start - w.end > _GAP_BREAK_SECONDS
            ):
                chunks.append(current)
                current = None
        cursor = cursor + dur + pause

    # Hold each chunk a little after its last word (never into the next chunk).
    for i, ch in enumerate(chunks):
        limit = chunks[i + 1].start if i + 1 < len(chunks) else ch.end + 0.4
        ch.end = round(max(ch.end, min(ch.end + 0.25, limit)), 3)
    return chunks


# Vertical apps draw UI over the frame: bottom ~22 % (description/sound), right 15-17 %
# (like/comment/share), top 12.5-15 %, left 5-6 %. Feed formats use a 5 % title-safe border.
# Figures from kajisho5/ffmpeg-skill (MIT), references/gotchas.md#platform-safe-zones.
VERTICAL_SAFE = {"top": 0.15, "bottom": 0.22, "left": 0.06, "right": 0.17}
FEED_SAFE = {"top": 0.05, "bottom": 0.05, "left": 0.05, "right": 0.05}

# libass draws an empty box for every glyph a font lacks and ffmpeg still exits 0, so the
# caption font must cover the script being captioned (ffmpeg-skill gotchas#fonts-by-script).
# (pattern, Windows font, font elsewhere)
_SCRIPT_FONTS: tuple[tuple[str, str, str], ...] = (
    (r"[ऀ-ॿ]", "Nirmala UI", "Noto Sans Devanagari"),  # Hindi, Marathi
    (r"[ঀ-৿]", "Nirmala UI", "Noto Sans Bengali"),
    (r"[஀-௿]", "Nirmala UI", "Noto Sans Tamil"),
    (r"[؀-ۿ]", "Segoe UI", "Noto Sans Arabic"),
    (r"[぀-ヿ一-鿿가-힯]", "Microsoft YaHei", "Noto Sans CJK SC"),
)


def caption_font_for(text: str, preferred: str) -> str:
    """The preferred (Latin) font, or one that covers the script found in the text."""
    for pattern, windows_font, other_font in _SCRIPT_FONTS:
        if re.search(pattern, text):
            return windows_font if sys.platform == "win32" else other_font
    return preferred


def _ass_ts(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360_000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_color(hex_rgb: str) -> str:
    """#RRGGBB -> ASS &H00BBGGRR."""
    h = hex_rgb.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _escape(word: str) -> str:
    return word.replace("\\", "").replace("{", "(").replace("}", ")")


def render_karaoke_ass(
    chunks: list[CaptionChunk], config: SubtitleConfig, width: int, height: int
) -> str:
    """ASS captions: one event per spoken word; that word is highlighted and scaled up."""
    vertical = height > width
    size = round(min(width, height) * (0.085 if height > width else 0.068))
    safe = VERTICAL_SAFE if vertical else FEED_SAFE
    # Sit just above the app UI band (vertical) or low in the frame (feeds).
    margin_v = round(height * (safe["bottom"] + 0.02 if vertical else 0.09))
    margin_l = round(width * safe["left"])
    margin_r = round(width * safe["right"])
    font = caption_font_for(" ".join(c.text for c in chunks), config.font_name)
    hi = _ass_color(config.highlight_color)
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # Spacing MUST stay 0: non-zero letter spacing makes libass shape glyph by glyph, which
        # detaches Devanagari vowel signs (dotted circles). Verified with a Hindi test burn.
        f"Style: Caption,{font},{size},&H00FFFFFF,{hi},&H00000000,&H96000000,"
        f"-1,0,0,0,100,100,0,0,1,{max(4, size // 11)},2,2,{margin_l},{margin_r},{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    for ch in chunks:
        words = [_escape(w.word.upper() if config.uppercase else w.word) for w in ch.words]
        for i, w in enumerate(ch.words):
            start = ch.start if i == 0 else w.start
            end = ch.words[i + 1].start if i + 1 < len(ch.words) else ch.end
            if end <= start:
                continue
            parts = []
            for j, text in enumerate(words):
                if j == i:
                    parts.append(f"{{\\c{hi}&\\fscx112\\fscy112}}{text}{{\\r}}")
                else:
                    parts.append(text)
            fade = "{\\fad(70,0)}" if i == 0 else ""
            events.append(
                f"Dialogue: 0,{_ass_ts(start)},{_ass_ts(end)},Caption,,0,0,0,,{fade}"
                + " ".join(parts)
            )
    return header + "\n".join(events) + "\n"


def caption_payload(chunks: list[CaptionChunk]) -> list[dict[str, Any]]:
    """JSON for the editor's caption track."""
    return [
        {
            "start": c.start,
            "end": c.end,
            "speaker_key": c.speaker_key,
            "text": c.text,
            "words": [{"word": w.word, "start": w.start, "end": w.end} for w in c.words],
        }
        for c in chunks
    ]
