"""Clip index (M3): pure parsing of ffprobe output and set proposal from time gaps.

Disk and subprocess access lives in ``volleystats.io.index``; this module is pure.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

CSV_COLUMNS = [
    "clip_id",
    "match",
    "path",
    "order",
    "start_time",
    "duration_s",
    "fps",
    "n_frames",
    "width",
    "height",
    "set",
]

_DIGITS = re.compile(r"(\d+)(?=\D*$)")


@dataclass(frozen=True)
class ClipInfo:
    """One clip (normally one rally)."""

    clip_id: str
    match: str
    path: str
    order: int
    duration_s: float
    fps: float
    n_frames: int
    width: int
    height: int
    start_time: datetime | None


def order_key(name: str) -> tuple[int, int, str]:
    """Sort key: numeric suffix of the file name first, names without digits last."""
    m = _DIGITS.search(Path(name).stem)
    if m is None:
        return (1, 0, name)
    return (0, int(m.group(1)), name)


def _parse_fps(rate: str) -> float:
    num, _, den = rate.partition("/")
    d = float(den) if den else 1.0
    return float(num) / d if d else 0.0


# ffprobe -show_*  JSON is untyped, hence dict[str, Any].
def parse_ffprobe(match: str, path: Path, probe: dict[str, Any]) -> ClipInfo:
    """Build a ClipInfo from ``ffprobe -of json`` output. Raises ValueError without video."""
    video = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"no video stream in {path}")
    fmt = probe.get("format", {})
    fps = _parse_fps(str(video.get("avg_frame_rate", "0/1")))
    duration = float(video.get("duration") or fmt.get("duration") or 0.0)
    nb = video.get("nb_frames")
    n_frames = int(nb) if nb not in (None, "N/A") else round(duration * fps)
    created = (fmt.get("tags") or {}).get("creation_time")
    start = None
    if created:
        start = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(UTC)
    m = _DIGITS.search(path.stem)
    return ClipInfo(
        clip_id=f"{match}/{path.stem}",
        match=match,
        path=str(path),
        order=int(m.group(1)) if m else 0,
        duration_s=duration,
        fps=fps,
        n_frames=n_frames,
        width=int(video.get("width", 0)),
        height=int(video.get("height", 0)),
        start_time=start,
    )


def propose_sets(clips: list[ClipInfo], gap_s: float) -> list[int] | None:
    """Set number (from 1) per clip, from gaps between clips. None if any start time is missing."""
    if any(c.start_time is None for c in clips):
        return None
    sets: list[int] = []
    current = 1
    prev_end: datetime | None = None
    for c in clips:
        assert c.start_time is not None
        if prev_end is not None and (c.start_time - prev_end).total_seconds() > gap_s:
            current += 1
        sets.append(current)
        prev_end = c.start_time + timedelta(seconds=c.duration_s)
    return sets


def write_clip_index(out: Path, clips: list[ClipInfo], sets: list[int] | None) -> None:
    """Write data/clips.csv. Unknown values (start_time, set) are empty strings."""
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for i, c in enumerate(clips):
            w.writerow(
                {
                    "clip_id": c.clip_id,
                    "match": c.match,
                    "path": c.path,
                    "order": c.order,
                    "start_time": c.start_time.isoformat() if c.start_time else "",
                    "duration_s": f"{c.duration_s:.3f}",
                    "fps": f"{c.fps:.3f}",
                    "n_frames": c.n_frames,
                    "width": c.width,
                    "height": c.height,
                    "set": sets[i] if sets else "",
                }
            )


def read_clip_index(text: str) -> list[ClipInfo]:
    """Inverse of :func:`write_clip_index` (the ``set`` column is ignored)."""
    clips = []
    for row in csv.DictReader(text.splitlines()):
        start = row["start_time"]
        clips.append(
            ClipInfo(
                clip_id=row["clip_id"],
                match=row["match"],
                path=row["path"],
                order=int(row["order"]),
                duration_s=float(row["duration_s"]),
                fps=float(row["fps"]),
                n_frames=int(row["n_frames"]),
                width=int(row["width"]),
                height=int(row["height"]),
                start_time=datetime.fromisoformat(start) if start else None,
            )
        )
    return clips
