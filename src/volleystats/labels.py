"""Label rows (app CSV schema + clip timing): pure parsing, formatting, validation, alignment."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from volleystats.clips import ClipInfo

APP_COLUMNS = [
    "partido",
    "fecha",
    "set",
    "hora",
    "accion",
    "pase",
    "destino",
    "calidad",
    "resultado",
]
LABEL_COLUMNS = [*APP_COLUMNS, "video_id", "frame_start", "frame_end", "setter_x", "setter_y"]

ACCIONES = {"set", "saque", "bloqueo", "defensa"}
PASES = {"Pase perfecto", "Pase bueno", "Pase malo", "Sin pase"}
DESTINOS = {"Zona 4", "Central", "Zona 2", "Zaguero", "Segunda"}
RESULTADOS = {
    "set": {"Punto", "Sigue", "Error", "Falta"},
    "saque": {"ace", "in", "err"},
    "bloqueo": {"pt", "toq", "err"},
    "defensa": {"ok", "mal", "err"},
}
MAX_SET = 5
MAX_CALIDAD = 3


@dataclass(frozen=True)
class LabelRow:
    """One CSV row; every field is the exact string read (lossless)."""

    partido: str = ""
    fecha: str = ""
    set: str = ""
    hora: str = ""
    accion: str = "set"
    pase: str = ""
    destino: str = ""
    calidad: str = ""
    resultado: str = ""
    video_id: str = ""
    frame_start: str = ""
    frame_end: str = ""
    setter_x: str = ""  # setter position (original video pixels) at frame_start; "" = not marked
    setter_y: str = ""


def parse_label_csv(text: str) -> list[LabelRow]:
    """Parse an app export (9 columns) or a label file (12 or 14); unknown columns raise."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿"), newline=""))
    header = reader.fieldnames or []
    unknown = [c for c in header if c not in LABEL_COLUMNS]
    missing = [c for c in APP_COLUMNS if c not in header]
    if unknown or missing:
        raise ValueError(f"bad header: unknown={unknown} missing={missing}")
    return [LabelRow(**{c: row.get(c) or "" for c in LABEL_COLUMNS}) for row in reader]


def format_label_csv(rows: Sequence[LabelRow]) -> str:
    """Canonical output: all values quoted, LF line ends, 14 columns."""
    buf = io.StringIO(newline="")
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow(LABEL_COLUMNS)
    for r in rows:
        w.writerow([getattr(r, f.name) for f in fields(r)])
    return buf.getvalue()


def _is_int(v: str) -> bool:
    return v.lstrip("-").isdigit()


def validate_row(r: LabelRow) -> list[str]:
    """Return a list of problems (empty if the row is valid). Does not rewrite anything."""
    errs: list[str] = []
    if r.accion not in ACCIONES:
        return [f"accion {r.accion!r}"]
    if not r.set.isdigit() or not 1 <= int(r.set) <= MAX_SET:
        errs.append(f"set {r.set!r}")
    if r.resultado not in RESULTADOS[r.accion]:
        errs.append(f"resultado {r.resultado!r}")
    if r.accion == "set":
        if r.destino not in DESTINOS:
            errs.append(f"destino {r.destino!r}")
        if r.pase and r.pase not in PASES:
            errs.append(f"pase {r.pase!r}")
        if r.calidad and (not r.calidad.isdigit() or int(r.calidad) > MAX_CALIDAD):
            errs.append(f"calidad {r.calidad!r}")
        if (r.resultado == "Falta") != (r.calidad == "0") and r.calidad:
            errs.append("Falta iff calidad=0")
    for name in ("frame_start", "frame_end", "setter_x", "setter_y"):
        v = getattr(r, name)
        if v and not (v.isdigit()):
            errs.append(f"{name} {v!r}")
    if r.frame_start.isdigit() and r.frame_end.isdigit() and int(r.frame_end) < int(r.frame_start):
        errs.append("frame_end < frame_start")
    return errs


def hora_for(clip: ClipInfo, frame: int, offset_s: float, tz: str) -> str:
    """HH:MM:SS local wall-clock of a frame, or "" when the clip has no start time."""
    if clip.start_time is None:
        return ""
    t = clip.start_time + timedelta(seconds=offset_s + frame / clip.fps)
    return t.astimezone(ZoneInfo(tz)).strftime("%H:%M:%S")


def _row_time(r: LabelRow, tz: str) -> datetime | None:
    try:
        return datetime.strptime(f"{r.fecha} {r.hora}", "%d/%m/%Y %H:%M:%S").replace(
            tzinfo=ZoneInfo(tz)
        )
    except ValueError:
        return None


def assign_rows_to_clips(
    rows: Sequence[LabelRow],
    clips: Sequence[ClipInfo],
    offset_s: float,
    tz: str,
    max_gap_s: float,
) -> tuple[list[LabelRow], list[tuple[LabelRow, str]]]:
    """Assign app rows to the clip containing their time, else the latest clip that precedes it.

    Returns (assigned rows with ``video_id`` set, unmatched rows with a reason). A row inside a clip
    also gets ``frame_start``/``frame_end`` = the frame of the tap; a row after a clip keeps
    them empty.
    """
    timed = sorted(
        (c for c in clips if c.start_time is not None),
        key=lambda c: c.start_time,  # type: ignore[arg-type,return-value]
    )
    assigned: list[LabelRow] = []
    unmatched: list[tuple[LabelRow, str]] = []
    for r in rows:
        if not timed:
            unmatched.append((r, "no start time"))
            continue
        t = _row_time(r, tz)
        if t is None:
            unmatched.append((r, "bad fecha/hora"))
            continue
        hit: tuple[ClipInfo, bool] | None = None
        for c in timed:
            assert c.start_time is not None
            start = c.start_time + timedelta(seconds=offset_s)
            end = start + timedelta(seconds=c.duration_s)
            if start <= t <= end:
                hit = (c, True)
                break
            if end < t and (t - end).total_seconds() <= max_gap_s:
                hit = (c, False)
        if hit is None:
            unmatched.append((r, "outside every clip and gap limit"))
            continue
        c, inside = hit
        if inside:
            assert c.start_time is not None
            frame = str(
                min(
                    c.n_frames - 1,
                    round((t - c.start_time - timedelta(seconds=offset_s)).total_seconds() * c.fps),
                )
            )
            assigned.append(
                LabelRow(
                    **{
                        **r.__dict__,
                        "video_id": c.clip_id,
                        "frame_start": frame,
                        "frame_end": frame,
                    }
                )
            )
        else:
            assigned.append(replace(r, video_id=c.clip_id))
    return assigned, unmatched


class SetterClick(BaseModel):
    """Where Joel clicked the setter (original video pixels), any clip and frame of a set."""

    clip_id: str
    frame: int
    x: int
    y: int
    half: str  # "near" | "far"


class SetEntry(BaseModel):
    """One set: its first clip and every setter mark made in it."""

    set: int
    first_clip: str
    setters: list[SetterClick] = []


class SetsFile(BaseModel):
    """Sidecar ``data/labels/<match>.sets.yaml``."""

    match: str
    partido: str
    fecha: str
    sets: list[SetEntry] = []
    no_set_clips: list[str] = []  # clips reviewed with no set by her (key p)
    cursor_clip: str = ""
    cursor_frame: int = 0
