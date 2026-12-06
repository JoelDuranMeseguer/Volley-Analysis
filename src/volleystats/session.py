"""Pure labeller state: ``apply(session, action) -> session``. No I/O, no UI."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from pydantic import BaseModel

from volleystats.clips import ClipInfo
from volleystats.labels import MAX_SET, LabelRow, SetterClick, hora_for, validate_row


class LabellerConfig(BaseModel):
    """configs/labeller.yaml."""

    cache_frames: int
    undo_depth: int
    panel_width_px: int
    display_scale: float = 1.0  # window zoom; click coordinates are mapped back to video pixels
    timezone: str
    align_max_gap_s: float
    clock_offset_s: float
    step_small: int
    step_large: int
    speeds: list[float]
    keys: dict[str, str]


@dataclass(frozen=True)
class Draft:
    """The row being built for the current frame."""

    start: int | None = None
    end: int | None = None
    pase: str = ""  # optional: may stay empty and be filled later
    destino: str = ""
    calidad: str = ""
    resultado: str = ""
    setter_x: int | None = None  # where she stands at ``start`` (original video pixels)
    setter_y: int | None = None


@dataclass(frozen=True)
class Session:
    """Everything the tool edits."""

    match: str
    partido: str
    fecha: str
    clips: tuple[ClipInfo, ...]
    timezone: str = "Europe/Madrid"
    clock_offset_s: float = 0.0
    rows: tuple[LabelRow, ...] = ()
    set_starts: tuple[str, ...] = ()  # clip_ids that begin a set
    clicks: tuple[SetterClick, ...] = ()
    no_sets: tuple[str, ...] = ()  # clip_ids reviewed with no set by her (key p)
    clip_idx: int = 0
    frame: int = 0
    draft: Draft = field(default_factory=Draft)
    selected: int | None = None  # index into rows
    message: str = ""


@dataclass(frozen=True)
class Seek:
    """Move by ``delta`` frames inside the clip (clamped)."""

    delta: int


@dataclass(frozen=True)
class GotoClip:
    """Move by ``delta`` clips (ignored past either end); frame resets to 0."""

    delta: int


@dataclass(frozen=True)
class SetField:
    """Set a draft field (destino / calidad / resultado)."""

    name: str
    value: str


@dataclass(frozen=True)
class Mark:
    """Mark the current frame as the draft's start or end."""

    which: str


@dataclass(frozen=True)
class Commit:
    """Turn the draft into a row (or replace the selected row)."""


@dataclass(frozen=True)
class Delete:
    """Delete the selected row."""


@dataclass(frozen=True)
class Select:
    """Select the next row of the current clip (cycles) and load it into the draft."""


@dataclass(frozen=True)
class MarkSetStart:
    """Toggle: the current clip starts a new set."""


@dataclass(frozen=True)
class Click:
    """Setter click at video pixel (x, y) on the current frame."""

    x: int
    y: int
    half: str = "near"


@dataclass(frozen=True)
class SetDraftPos:
    """Click on the setter at the draft's start frame: stores her position in the draft."""

    x: int
    y: int


@dataclass(frozen=True)
class MarkNoSets:
    """Toggle: this clip was reviewed and has no set by her."""


@dataclass(frozen=True)
class ToggleHalf:
    """Flip near/far on the setter click of the current set."""


Action = (
    Seek
    | GotoClip
    | SetField
    | Mark
    | Commit
    | Delete
    | Select
    | MarkSetStart
    | Click
    | SetDraftPos
    | MarkNoSets
    | ToggleHalf
)


def clip_index(s: Session, clip_id: str) -> int:
    """Position of a clip in the match list (``-1`` if unknown)."""
    for i, c in enumerate(s.clips):
        if c.clip_id == clip_id:
            return i
    return -1


def set_number_at(s: Session, idx: int) -> int:
    """Set number of clip ``idx`` = number of set starts at or before it (0 = no set yet)."""
    return sum(1 for cid in s.set_starts if 0 <= clip_index(s, cid) <= idx)


def renumber_sets(s: Session) -> tuple[LabelRow, ...]:
    """Rows with ``set`` recomputed from the set starts; sorted by clip then frame."""
    out = [
        replace(r, set=str(set_number_at(s, clip_index(s, r.video_id))))
        for r in s.rows
        if clip_index(s, r.video_id) >= 0
    ]
    out.sort(
        key=lambda r: (
            clip_index(s, r.video_id),
            int(r.frame_start) if r.frame_start.isdigit() else -1,
        )
    )
    return tuple(out)


def to_video_px(x: int, y: int, display_scale: float) -> tuple[int, int]:
    """Convert display pixels to original-video pixels."""
    return round(x / display_scale), round(y / display_scale)


def _msg(s: Session, text: str) -> Session:
    return replace(s, message=text)


def _commit(s: Session) -> Session:
    d = s.draft
    n_set = set_number_at(s, s.clip_idx)
    missing = [
        n
        for n, v in (
            ("start [", d.start is not None),
            ("destino", bool(d.destino)),
            ("resultado", bool(d.resultado)),
            ("calidad", bool(d.calidad)),
        )
        if not v
    ]
    if n_set == 0:
        return _msg(s, "mark where set 1 starts first (setstart key)")
    if missing:
        return _msg(s, "missing: " + ", ".join(missing))
    assert d.start is not None
    clip = s.clips[s.clip_idx]
    end = d.end if d.end is not None else d.start
    row = LabelRow(
        partido=s.partido,
        fecha=s.fecha,
        set=str(n_set),
        hora=hora_for(clip, d.start, s.clock_offset_s, s.timezone),
        accion="set",
        pase=d.pase,
        destino=d.destino,
        calidad=d.calidad,
        resultado=d.resultado,
        video_id=clip.clip_id,
        frame_start=str(d.start),
        frame_end=str(end),
        setter_x="" if d.setter_x is None else str(d.setter_x),
        setter_y="" if d.setter_y is None else str(d.setter_y),
    )
    rows = list(s.rows)
    if s.selected is not None and 0 <= s.selected < len(rows):
        rows[s.selected] = row
    else:
        rows.append(row)
    no_sets = tuple(c for c in s.no_sets if c != clip.clip_id)  # it has a set after all
    new = replace(
        s, rows=tuple(rows), no_sets=no_sets, draft=Draft(), selected=None, message="saved"
    )
    return replace(new, rows=renumber_sets(new))


def _select(s: Session) -> Session:
    here = [i for i, r in enumerate(s.rows) if r.video_id == s.clips[s.clip_idx].clip_id]
    if not here:
        return _msg(s, "no rows in this clip")
    nxt = here[0] if s.selected not in here else here[(here.index(s.selected) + 1) % len(here)]
    r = s.rows[nxt]
    d = Draft(
        start=int(r.frame_start) if r.frame_start.isdigit() else None,
        end=int(r.frame_end) if r.frame_end.isdigit() else None,
        pase=r.pase,
        destino=r.destino,
        calidad=r.calidad,
        resultado=r.resultado,
        setter_x=int(r.setter_x) if r.setter_x.isdigit() else None,
        setter_y=int(r.setter_y) if r.setter_y.isdigit() else None,
    )
    return replace(s, selected=nxt, draft=d, message=f"editing row {nxt + 1}")


def _set_start(s: Session) -> Session:
    cid = s.clips[s.clip_idx].clip_id
    if cid in s.set_starts:
        starts = tuple(c for c in s.set_starts if c != cid)
    elif len(s.set_starts) >= MAX_SET:
        return _msg(s, f"at most {MAX_SET} sets")
    else:
        starts = tuple(sorted((*s.set_starts, cid), key=lambda c: clip_index(s, c)))
    new = replace(s, set_starts=starts, message="set start toggled")
    return replace(new, rows=renumber_sets(new))


def _click(s: Session, a: Click) -> Session:
    """Add a setter mark to the current set (any clip, any frame); same clip+frame replaces."""
    n_set = set_number_at(s, s.clip_idx)
    if n_set == 0:
        return _msg(s, "mark where set 1 starts first (setstart key)")
    clip_id = s.clips[s.clip_idx].clip_id
    in_set = [c for c in s.clicks if set_number_at(s, clip_index(s, c.clip_id)) == n_set]
    half = in_set[0].half if in_set else a.half  # one half per set
    click = SetterClick(clip_id=clip_id, frame=s.frame, x=a.x, y=a.y, half=half)
    kept = tuple(c for c in s.clicks if (c.clip_id, c.frame) != (clip_id, s.frame))
    return replace(s, clicks=(*kept, click), message=f"setter marked in set {n_set}")


def _draft_pos(s: Session, a: SetDraftPos) -> Session:
    if s.draft.start is None:
        return _msg(s, "mark the start first")
    return replace(s, draft=replace(s.draft, setter_x=a.x, setter_y=a.y), message="position saved")


def _no_sets(s: Session) -> Session:
    cid = s.clips[s.clip_idx].clip_id
    if cid in s.no_sets:
        return replace(s, no_sets=tuple(c for c in s.no_sets if c != cid), message="no-set removed")
    if any(r.video_id == cid for r in s.rows):
        return _msg(s, "this clip has labels: delete them first")
    return replace(s, no_sets=(*s.no_sets, cid), message="clip reviewed: no sets by her")


def _toggle_half(s: Session) -> Session:
    n_set = set_number_at(s, s.clip_idx)
    new = tuple(
        c.model_copy(update={"half": "far" if c.half == "near" else "near"})
        if set_number_at(s, clip_index(s, c.clip_id)) == n_set
        else c
        for c in s.clicks
    )
    return replace(s, clicks=new)


def _seek(s: Session, a: Seek) -> Session:
    top = s.clips[s.clip_idx].n_frames - 1
    return replace(s, frame=max(0, min(top, s.frame + a.delta)), message="")


def _goto(s: Session, a: GotoClip) -> Session:
    i = s.clip_idx + a.delta
    if not 0 <= i < len(s.clips):
        return s
    return replace(s, clip_idx=i, frame=0, draft=Draft(), selected=None, message="")


def _field(s: Session, a: SetField) -> Session:
    d = s.draft
    if a.name == "pase":
        d = replace(d, pase=a.value)
    elif a.name == "destino":
        d = replace(d, destino=a.value)
    elif a.name == "calidad":
        d = replace(d, calidad=a.value)
    elif a.name == "resultado":
        d = replace(d, resultado=a.value, calidad="0" if a.value == "Falta" else d.calidad)
    return replace(s, draft=d)


def _mark(s: Session, a: Mark) -> Session:
    d = replace(s.draft, start=s.frame) if a.which == "start" else replace(s.draft, end=s.frame)
    return replace(s, draft=d)


def _delete(s: Session) -> Session:
    if s.selected is None:
        return _msg(s, "nothing selected")
    rows = tuple(r for i, r in enumerate(s.rows) if i != s.selected)
    return replace(s, rows=rows, selected=None, draft=Draft(), message="deleted")


def apply(s: Session, a: Action) -> Session:
    """Pure transition function."""
    if isinstance(a, Seek):
        out = _seek(s, a)
    elif isinstance(a, GotoClip):
        out = _goto(s, a)
    elif isinstance(a, SetField):
        out = _field(s, a)
    elif isinstance(a, Mark):
        out = _mark(s, a)
    elif isinstance(a, Click):
        out = _click(s, a)
    elif isinstance(a, SetDraftPos):
        out = _draft_pos(s, a)
    else:
        simple = {
            Commit: _commit,
            Delete: _delete,
            Select: _select,
            MarkSetStart: _set_start,
            ToggleHalf: _toggle_half,
            MarkNoSets: _no_sets,
        }
        out = simple[type(a)](s)
    return out


_NO_ARG: dict[str, Action] = {
    "commit": Commit(),
    "delete": Delete(),
    "select": Select(),
    "setstart": MarkSetStart(),
    "togglehalf": ToggleHalf(),
    "nosets": MarkNoSets(),
}


def parse_action(spec: str) -> Action:
    """Translate a keymap entry such as ``seek:-1`` or ``field:destino=Zona 4``."""
    name, _, arg = spec.partition(":")
    if name in _NO_ARG:
        return _NO_ARG[name]
    if name == "seek":
        return Seek(int(arg))
    if name == "goto":
        return GotoClip(int(arg))
    if name == "mark":
        return Mark(arg)
    if name == "field":
        k, _, v = arg.partition("=")
        return SetField(k, v)
    raise ValueError(f"unknown action {spec!r}")


UI_COMMANDS = {"undo", "play", "click", "slower", "faster"}  # handled by the UI, not by ``apply``


def keymap(cfg: LabellerConfig) -> Mapping[str, Action]:
    """Key character → Action from the config (UI commands excluded)."""
    return {k: parse_action(v) for k, v in cfg.keys.items() if v not in UI_COMMANDS}


def ui_keymap(cfg: LabellerConfig) -> Mapping[str, str]:
    """Key character → UI command (``undo``, ``play``, ``click``) from the config."""
    return {k: v for k, v in cfg.keys.items() if v in UI_COMMANDS}


@dataclass(frozen=True)
class History:
    """Session plus a bounded stack of earlier sessions (label changes only)."""

    now: Session
    past: tuple[Session, ...] = ()


def _data(s: Session) -> tuple[object, ...]:
    return (s.rows, s.set_starts, s.clicks, s.no_sets)


def step(h: History, a: Action, depth: int) -> History:
    """Apply an action; push the old session only when labels/set starts/clicks changed."""
    new = apply(h.now, a)
    if _data(new) == _data(h.now):
        return History(new, h.past)
    return History(new, (*h.past, h.now)[-depth:])


def undo(h: History) -> History:
    """Restore the last pushed session, keeping the current position."""
    if not h.past:
        return h
    prev = h.past[-1]
    restored = replace(
        prev,
        clip_idx=h.now.clip_idx,
        frame=h.now.frame,
        draft=Draft(),
        selected=None,
        message="undone",
    )
    return History(restored, h.past[:-1])


def check_session(s: Session) -> list[str]:
    """Problems to fix.

    Invalid rows, rows without her position, sets without a setter mark, clips with neither
    labels nor the no-set mark (or with both).
    """
    problems = [
        f"row {i + 1} ({r.video_id}): {e}" for i, r in enumerate(s.rows) for e in validate_row(r)
    ]
    for n, first in enumerate(s.set_starts, start=1):
        has = any(set_number_at(s, clip_index(s, c.clip_id)) == n for c in s.clicks)
        if not has:
            problems.append(f"set {n} (starts at {first}): no setter click")
    for i, r in enumerate(s.rows):
        if r.accion == "set" and not (r.setter_x.isdigit() and r.setter_y.isdigit()):
            problems.append(f"row {i + 1} ({r.video_id}): setter position missing")
    with_rows = {r.video_id for r in s.rows}
    for c in s.clips:
        if c.clip_id in with_rows and c.clip_id in s.no_sets:
            problems.append(f"{c.clip_id}: has labels and is marked as no-set")
        elif c.clip_id not in with_rows and c.clip_id not in s.no_sets:
            problems.append(f"{c.clip_id}: no labels and not marked as no-set")
    if not s.set_starts:
        problems.append("no set starts marked")
    return problems
