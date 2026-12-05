"""Beat analysis of the background score so cuts and motion land on the music.

Method (after video-shotcraft's beat-sync workflow, implemented with librosa):

1. Measure the score's tempo and beat grid (librosa beat tracker), and pick the downbeat
   phase (which of every 4 beats carries the most onset energy).
2. The cuts are fixed by the voice track, so instead of moving cuts we choose WHERE in the
   score the video starts: the music offset whose beats line up best with the shot cuts
   (a downbeat on the opening cut scores extra).
3. Each code-animated shot gets its beats as frame numbers so its motion hits the beat.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

_SIGMA = 0.06  # seconds: a cut within ~2 frames of a beat counts as "on the beat"


@dataclass
class BeatGrid:
    tempo_bpm: float
    beats: list[float]
    downbeats: list[float]
    duration: float
    offset: float = 0.0
    alignment: float = 0.0  # 0..1, share of cuts landing on a beat
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "tempo_bpm": round(self.tempo_bpm, 2),
            "beats": [round(b, 3) for b in self.beats],
            "downbeats": [round(b, 3) for b in self.downbeats],
            "duration": round(self.duration, 3),
            "offset": round(self.offset, 3),
            "alignment": round(self.alignment, 3),
        }

    @classmethod
    def from_dict(cls, d: dict) -> BeatGrid:
        return cls(
            tempo_bpm=float(d.get("tempo_bpm") or 0),
            beats=list(d.get("beats") or []),
            downbeats=list(d.get("downbeats") or []),
            duration=float(d.get("duration") or 0),
            offset=float(d.get("offset") or 0),
            alignment=float(d.get("alignment") or 0),
        )

    def video_beats(self, total: float) -> list[float]:
        """Beat times on the video timeline (music looped like the renderer does)."""
        if not self.beats or self.duration <= 0:
            return []
        out: list[float] = []
        loop = 0
        while True:
            base = loop * self.duration - self.offset
            if base > total:
                break
            out.extend(b + base for b in self.beats if 0 <= b + base <= total)
            loop += 1
            if loop > 50:
                break
        return sorted(out)

    def shot_beat_frames(self, start: float, length: float, fps: int, total: float) -> list[int]:
        return [
            int(round((b - start) * fps))
            for b in self.video_beats(total)
            if start <= b < start + length
        ]


def analyze_beats(path: Path) -> BeatGrid | None:
    """Tempo, beats and downbeats of an audio file. None if analysis is unavailable."""
    try:
        import librosa
        import numpy as np
    except Exception as exc:  # optional dependency
        logger.warning("[Beats] librosa unavailable: %s", exc)
        return None
    try:
        y, sr = librosa.load(str(path), sr=22050, mono=True)
        duration = float(len(y) / sr)
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        tempo, beat_frames = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr)
        beats = librosa.frames_to_time(beat_frames, sr=sr).tolist()
        if len(beats) < 4:
            return None
        strengths = onset_env[np.clip(beat_frames, 0, len(onset_env) - 1)]
        phase = max(range(4), key=lambda p: float(strengths[p::4].sum()))
        tempo_val = float(np.atleast_1d(tempo)[0])
        return BeatGrid(
            tempo_bpm=tempo_val,
            beats=[float(b) for b in beats],
            downbeats=[float(b) for b in beats[phase::4]],
            duration=duration,
        )
    except Exception as exc:
        logger.warning("[Beats] Analysis failed for %s: %s", path.name, exc)
        return None


def _score(beats: list[float], downbeats: list[float], cuts: list[float], offset: float) -> float:
    if not cuts:
        return 0.0
    total = 0.0
    for i, c in enumerate(cuts):
        target = c + offset
        d = min(abs(target - b) for b in beats)
        w = 1.0
        if i == 0 and downbeats:
            d = min(d, min(abs(target - b) for b in downbeats))
            w = 2.0
        total += w * math.exp(-((d / _SIGMA) ** 2))
    return total


def choose_offset(grid: BeatGrid, cut_times: list[float], *, max_offset: float = 8.0) -> BeatGrid:
    """Pick the music start offset that puts the most shot cuts on beats."""
    if not grid.beats or not cut_times:
        return grid
    limit = max(0.0, min(max_offset, grid.duration - 1.0))
    # Only cuts that fall inside the first pass of the music can be aligned by the offset.
    usable = [c for c in cut_times if c + limit < grid.duration]
    best_o, best_s = 0.0, -1.0
    steps = int(limit / 0.01) + 1
    for k in range(steps):
        o = k * 0.01
        sc = _score(grid.beats, grid.downbeats, usable, o)
        if sc > best_s + 1e-9:
            best_o, best_s = o, sc
    on_beat = sum(
        1 for c in usable if min(abs(c + best_o - b) for b in grid.beats) <= 2 * _SIGMA
    )
    grid.offset = round(best_o, 3)
    grid.alignment = on_beat / max(1, len(usable))
    return grid
