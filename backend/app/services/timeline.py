"""Audio-driven shot timeline: makes every scene start and end exactly with its spoken lines.

The final soundtrack is the dialogue clips played back to back (each followed by its pause).
If scene lengths are only the planner's guesses, the picture drifts away from the voices and a
character's mouth moves while someone else is talking. This module:

1. assigns every dialogue line to exactly one scene, in script order;
2. gives each scene the exact duration of its lines (+ pauses);
3. shares a line's time with any no-dialogue "cutaway" scenes the planner put after it;
4. splits shots longer than MAX_SHOT_SECONDS (AI video clips top out around 8-10 s), using
   word timings so each part knows which words are spoken during it;
5. records `spoken_lines` per shot so the video model can lip-sync the right words.
"""

from __future__ import annotations

import math
from typing import Any

MAX_SHOT_SECONDS = 8.0
MIN_SHOT_SECONDS = 1.6


def _line_seconds(d: dict[str, Any]) -> float:
    dur = float(d.get("duration_seconds") or 0.0)
    pause = float(d.get("pause_after_ms") if d.get("pause_after_ms") is not None else 350) / 1000.0
    return max(0.3, dur) + max(0.05, pause)


def _timed_words_in_window(
    d: dict[str, Any], line_start: float, win_start: float, win_end: float
) -> list[tuple[str, float, float]]:
    """(word, start, end) of a line's words inside the window, times relative to win_start."""
    timings = d.get("word_timings") or []
    raw: list[tuple[str, float, float]] = []
    if timings:
        for w in timings:
            word = str(w.get("word", "")).strip()
            if word:
                raw.append(
                    (
                        word,
                        line_start + float(w.get("start", 0)),
                        line_start + float(w.get("end", 0)),
                    )
                )
    else:
        words = str(d.get("text") or "").split()
        dur = max(0.3, float(d.get("duration_seconds") or 0.0))
        step = dur / max(1, len(words))
        raw = [(w, line_start + i * step, line_start + (i + 1) * step) for i, w in enumerate(words)]
    out = []
    for word, a, b in raw:
        if win_start <= (a + b) / 2.0 < win_end:
            out.append((word, round(max(0.0, a - win_start), 2), round(max(0.0, b - win_start), 2)))
    return out


def _spread_in_order(lines: list[dict[str, Any]], n_scenes: int) -> list[list[dict[str, Any]]]:
    """Split lines into n contiguous groups of roughly equal spoken time (order preserved)."""
    groups: list[list[dict[str, Any]]] = [[] for _ in range(n_scenes)]
    n = min(n_scenes, len(lines))
    total = sum(_line_seconds(d) for d in lines)
    target = total / max(1, n)
    g, acc = 0, 0.0
    for idx, d in enumerate(lines):
        remaining_lines = len(lines) - idx
        remaining_groups = n - g
        if groups[g] and (acc >= target * 0.85 or remaining_lines <= remaining_groups - 1):
            if g < n - 1:
                g += 1
                acc = 0.0
        groups[g].append(d)
        acc += _line_seconds(d)
    return groups


def timeline_ready(dialogues: list[dict[str, Any]]) -> bool:
    return bool(dialogues) and all(d.get("duration_seconds") for d in dialogues)


def build_shot_timeline(
    scenes: list[dict[str, Any]],
    dialogues: list[dict[str, Any]],
    *,
    on_camera_keys: set[str] | None = None,
    max_shot: float = MAX_SHOT_SECONDS,
) -> list[dict[str, Any]]:
    """Return a new scene list whose durations follow the voice track exactly."""
    if not scenes or not timeline_ready(dialogues):
        return scenes
    lines = sorted(dialogues, key=lambda d: int(d.get("order_index") or 0))
    on_camera = on_camera_keys if on_camera_keys is not None else None

    # 1. Assign each line to exactly one scene, never going backwards.
    listed = [set(sc.get("dialogue_ids") or []) for sc in scenes]
    assigned: list[list[dict[str, Any]]] = [[] for _ in scenes]
    cur = 0
    for d in lines:
        j = next((k for k in range(cur, len(scenes)) if d["id"] in listed[k]), None)
        if j is None:
            # Unlisted line: keep it on the current scene, or move to the next empty one.
            j = cur
            if assigned[cur] and cur + 1 < len(scenes) and not listed[cur + 1]:
                j = cur + 1
        assigned[j].append(d)
        cur = j

    # Safety net: if the planner's assignment collapsed (most lines piled on a few scenes
    # while most scenes got none), spread the lines across the scenes in order instead.
    anchors = sum(1 for a in assigned if a)
    if len(lines) >= 2 and anchors < min(len(scenes), len(lines)) / 2:
        assigned = _spread_in_order(lines, len(scenes))

    # 2. Group anchors (scenes with lines) with the cutaways that follow them.
    groups: list[tuple[int, list[int]]] = []
    pending_leading: list[int] = []
    for i, sc_lines in enumerate(assigned):
        if sc_lines:
            groups.append((i, list(pending_leading)))
            pending_leading = []
        elif groups:
            groups[-1][1].append(i)
        else:
            pending_leading.append(i)

    # Global start time of every line on the voice track.
    starts: dict[str, float] = {}
    t = 0.0
    for d in lines:
        starts[d["id"]] = t
        t += _line_seconds(d)

    out: list[dict[str, Any]] = []
    for anchor_idx, cutaways in groups:
        group_lines = assigned[anchor_idx]
        g_start = starts[group_lines[0]["id"]]
        g_total = sum(_line_seconds(d) for d in group_lines)
        # Leading cutaways (planned before the first line) play first; trailing ones after.
        leading = [c for c in cutaways if c < anchor_idx]
        trailing = [c for c in cutaways if c > anchor_idx]
        shots = [*leading, anchor_idx, *trailing]
        while len(shots) > 1 and g_total / len(shots) < MIN_SHOT_SECONDS:
            shots.remove(trailing.pop() if trailing else leading.pop(0))

        # Split every shot that is still longer than the clip limit.
        per_shot = g_total / len(shots)
        parts_per_shot = max(1, math.ceil(per_shot / max_shot - 1e-9))
        seg = per_shot / parts_per_shot
        cursor = g_start
        for shot_idx in shots:
            base = scenes[shot_idx]
            for part in range(parts_per_shot):
                win_start, win_end = cursor, cursor + seg
                spoken = []
                for d in group_lines:
                    timed = _timed_words_in_window(d, starts[d["id"]], win_start, win_end)
                    if timed:
                        spoken.append(
                            {
                                "dialogue_id": d["id"],
                                "speaker_key": d.get("speaker_key"),
                                "speaker_name": d.get("speaker_name"),
                                "text": " ".join(w for w, _a, _b in timed),
                                # Seconds from the start of THIS shot: lets the video model
                                # move the mouth exactly when each word is heard.
                                "start": timed[0][1],
                                "end": timed[-1][2],
                                "words": [{"w": w, "t": a, "e": b} for w, a, b in timed],
                                "on_camera": (
                                    shot_idx == anchor_idx
                                    and (on_camera is None or d.get("speaker_key") in on_camera)
                                ),
                            }
                        )
                shot = dict(base)
                shot["duration_seconds"] = round(seg, 3)
                shot["start_seconds"] = round(win_start, 3)
                shot["dialogue_ids"] = (
                    [d["id"] for d in group_lines] if shot_idx == anchor_idx else []
                )
                shot["spoken_lines"] = spoken
                if parts_per_shot > 1:
                    shot["title"] = f"{base.get('title', 'Shot')} ({part + 1}/{parts_per_shot})"
                    if part > 0:
                        shot["camera_angle"] = (
                            "Closer angle" if part % 2 else str(base.get("camera_angle") or "")
                        )
                        shot["transition"] = "cut"
                out.append(shot)
                cursor = win_end
    return out
