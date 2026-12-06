"""Edge code for the clip index: runs ffprobe and writes data/clips.csv."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from volleystats.clips import ClipInfo, order_key, parse_ffprobe, propose_sets, write_clip_index


class ClipsConfig(BaseModel):
    """configs/clips.yaml."""

    set_gap_s: float
    clip_glob: str


def load_config(path: Path) -> ClipsConfig:
    """Read the clip-index config."""
    return ClipsConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def ffprobe_json(path: Path) -> dict[str, Any]:
    """Run ffprobe on one file and return its JSON."""
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    result: dict[str, Any] = json.loads(out)
    return result


def index_match(match_dir: Path, root: Path, clip_glob: str) -> list[ClipInfo]:
    """Probe every clip of a match folder, in numeric file order; paths are relative to root."""
    files = sorted(match_dir.glob(clip_glob), key=lambda p: order_key(p.name))
    clips = []
    for f in files:
        info = parse_ffprobe(match_dir.name, f.relative_to(root), ffprobe_json(f))
        clips.append(info)
    return clips


def build_index(raw_dir: Path, root: Path, out: Path, config: ClipsConfig) -> list[ClipInfo]:
    """Index all matchNN folders under raw_dir and write the CSV."""
    raw_dir, root = raw_dir.resolve(), root.resolve()
    all_clips: list[ClipInfo] = []
    all_sets: list[int] | None = []
    for match_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
        clips = index_match(match_dir, root, config.clip_glob)
        sets = propose_sets(clips, config.set_gap_s)
        all_clips.extend(clips)
        all_sets = None if sets is None or all_sets is None else [*all_sets, *sets]
    write_clip_index(out, all_clips, all_sets)
    return all_clips
