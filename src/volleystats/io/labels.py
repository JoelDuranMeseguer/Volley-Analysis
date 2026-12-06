"""Disk I/O for labels: atomic writes, the sets sidecar, and loading/saving a Session."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import yaml

from volleystats.clips import ClipInfo
from volleystats.labels import (
    LabelRow,
    SetEntry,
    SetsFile,
    format_label_csv,
    parse_label_csv,
)
from volleystats.session import LabellerConfig, Session, set_number_at


def _atomic_write(path: Path, text: str) -> None:
    """Write via a temp file in the same folder, then ``os.replace`` (no half-written files)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    tmp.replace(path)


def read_labels(path: Path) -> list[LabelRow]:
    """Read a label or app CSV."""
    return parse_label_csv(path.read_text(encoding="utf-8"))


def write_labels_atomic(path: Path, rows: Sequence[LabelRow]) -> None:
    """Write the canonical 12-column CSV."""
    _atomic_write(path, format_label_csv(rows))


def read_sets_file(path: Path) -> SetsFile | None:
    """Read the sidecar, or None if it does not exist."""
    if not path.exists():
        return None
    return SetsFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def write_sets_file_atomic(path: Path, sets: SetsFile) -> None:
    """Write the sidecar."""
    _atomic_write(path, yaml.safe_dump(sets.model_dump(), sort_keys=False, allow_unicode=True))


def label_paths(labels_dir: Path, match: str) -> tuple[Path, Path]:
    """(csv path, sidecar path) of a match."""
    return labels_dir / f"{match}.csv", labels_dir / f"{match}.sets.yaml"


def session_to_sets_file(s: Session) -> SetsFile:
    """Sidecar content of a session (set starts, setter clicks, cursor)."""
    entries = []
    for n, first in enumerate(s.set_starts, start=1):
        click = next(
            (
                c
                for c in s.clicks
                if set_number_at(
                    s, next(i for i, k in enumerate(s.clips) if k.clip_id == c.clip_id)
                )
                == n
            ),
            None,
        )
        entries.append(SetEntry(set=n, first_clip=first, setter=click))
    return SetsFile(
        match=s.match,
        partido=s.partido,
        fecha=s.fecha,
        sets=entries,
        cursor_clip=s.clips[s.clip_idx].clip_id,
        cursor_frame=s.frame,
    )


def save_session(s: Session, labels_dir: Path) -> None:
    """Autosave: CSV then sidecar, each atomic."""
    csv_path, sets_path = label_paths(labels_dir, s.match)
    write_labels_atomic(csv_path, s.rows)
    write_sets_file_atomic(sets_path, session_to_sets_file(s))


def load_session(
    match: str,
    labels_dir: Path,
    clips: Sequence[ClipInfo],
    cfg: LabellerConfig,
    new_match: tuple[str, str] | None = None,
) -> Session:
    """Resume from disk if files exist; else start fresh (needs ``new_match`` = partido, fecha)."""
    csv_path, sets_path = label_paths(labels_dir, match)
    sets = read_sets_file(sets_path)
    if sets is None and new_match is None:
        raise ValueError("first launch of a match needs partido and fecha")
    partido, fecha = new_match or ("", "")
    s = Session(
        match=match,
        partido=sets.partido if sets else partido,
        fecha=sets.fecha if sets else fecha,
        clips=tuple(clips),
        timezone=cfg.timezone,
        clock_offset_s=cfg.clock_offset_s,
        rows=tuple(read_labels(csv_path)) if csv_path.exists() else (),
    )
    if sets is None:
        return s
    ids = [c.clip_id for c in s.clips]
    clicks = tuple(e.setter for e in sets.sets if e.setter is not None)
    idx = ids.index(sets.cursor_clip) if sets.cursor_clip in ids else 0
    return replace(
        s,
        set_starts=tuple(e.first_clip for e in sets.sets),
        clicks=clicks,
        clip_idx=idx,
        frame=min(sets.cursor_frame, s.clips[idx].n_frames - 1),
    )
