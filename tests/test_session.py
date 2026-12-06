from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import yaml

from volleystats.clips import ClipInfo
from volleystats.session import (
    Click,
    Commit,
    Delete,
    GotoClip,
    History,
    LabellerConfig,
    Mark,
    MarkNoSets,
    MarkSetStart,
    Seek,
    Select,
    Session,
    SetDraftPos,
    SetField,
    ToggleHalf,
    apply,
    check_session,
    keymap,
    step,
    to_video_px,
    undo,
)


def _clips(n: int = 3, start: datetime | None = None) -> tuple[ClipInfo, ...]:
    return tuple(
        ClipInfo(f"m/{i}", "m", f"{i}.mp4", i, 5.0, 30.0, 150, 1024, 576, start) for i in range(n)
    )


def _s(**kw: object) -> Session:
    return Session(match="m", partido="P", fecha="08/11/2026", clips=_clips(), **kw)  # type: ignore[arg-type]


def _label(s: Session, frame: int = 10) -> Session:
    s = apply(s, Seek(frame - s.frame))
    s = apply(s, Mark("start"))
    for a in (
        SetField("destino", "Zona 4"),
        SetField("calidad", "3"),
        SetField("resultado", "Punto"),
        Commit(),
    ):
        s = apply(s, a)
    return s


def test_seek_clamps_and_goto_resets_frame() -> None:
    s = apply(_s(), Seek(-5))
    assert s.frame == 0
    s = apply(s, Seek(10_000))
    assert s.frame == 149
    s = apply(s, GotoClip(1))
    assert (s.clip_idx, s.frame) == (1, 0)
    assert apply(apply(s, GotoClip(-1)), GotoClip(-1)).clip_idx == 0


def test_goto_past_the_ends_does_nothing() -> None:
    s = _s()
    assert apply(s, GotoClip(-1)) == s
    last = apply(apply(s, GotoClip(1)), GotoClip(1))
    assert apply(last, GotoClip(1)) == last


def test_commit_needs_a_set_start_and_all_fields() -> None:
    s = apply(_s(), Commit())
    assert s.rows == () and "set 1" in s.message
    s = apply(_s(), MarkSetStart())
    s = apply(s, Commit())
    assert s.rows == () and "missing" in s.message


def test_commit_builds_row_with_empty_hora_when_no_start_time() -> None:
    s = _label(apply(_s(), MarkSetStart()))
    (r,) = s.rows
    assert (r.set, r.video_id, r.frame_start, r.frame_end, r.hora) == ("1", "m/0", "10", "10", "")
    assert (r.accion, r.pase, r.destino, r.calidad, r.resultado) == (
        "set",
        "",
        "Zona 4",
        "3",
        "Punto",
    )
    assert s.draft.destino == ""


def test_hora_uses_clip_start_time() -> None:
    s = Session("m", "P", "08/11/2026", _clips(1, datetime(2026, 11, 8, 19, 0, 0, tzinfo=UTC)))
    s = _label(apply(s, MarkSetStart()), frame=30)
    assert s.rows[0].hora == "20:00:01"


def test_falta_forces_calidad_zero() -> None:
    s = apply(_s(), SetField("resultado", "Falta"))
    assert s.draft.calidad == "0"


def test_rows_sorted_and_renumbered_when_set_start_moves() -> None:
    s = apply(_s(), MarkSetStart())
    s = _label(s, 50)
    s = _label(s, 10)
    assert [r.frame_start for r in s.rows] == ["10", "50"]
    s = apply(s, GotoClip(2))
    s = apply(s, MarkSetStart())
    s = apply(apply(s, GotoClip(-1)), GotoClip(-1))
    assert [r.set for r in s.rows] == ["1", "1"]
    s = apply(s, MarkSetStart())  # toggles clip 0 off, so no set before clip 2
    assert s.set_starts == ("m/2",)
    assert [r.set for r in s.rows] == ["0", "0"]


def test_sixth_set_is_rejected() -> None:
    s = Session("m", "P", "f", _clips(7))
    for _ in range(5):
        s = apply(apply(s, MarkSetStart()), GotoClip(1))
    s = apply(s, MarkSetStart())
    assert len(s.set_starts) == 5
    assert "at most" in s.message


def test_select_edit_delete() -> None:
    s = _label(apply(_s(), MarkSetStart()))
    s = apply(s, Select())
    assert s.selected == 0 and s.draft.destino == "Zona 4"
    s = apply(s, SetField("destino", "Central"))
    s = apply(s, Commit())
    assert [r.destino for r in s.rows] == ["Central"]
    s = apply(apply(s, Select()), Delete())
    assert s.rows == ()


def test_clicks_accumulate_per_set_in_any_clip_and_toggle_half() -> None:
    s = apply(_s(), MarkSetStart())
    s = apply(s, Click(10, 20))
    s = apply(apply(s, Seek(5)), Click(30, 40))
    s = apply(s, Click(31, 41))  # same clip and frame: replaces
    s = apply(apply(s, GotoClip(1)), Click(50, 60))  # another clip of the same set
    assert [(c.clip_id, c.frame, c.x, c.y) for c in s.clicks] == [
        ("m/0", 0, 10, 20),
        ("m/0", 5, 31, 41),
        ("m/1", 0, 50, 60),
    ]
    s = apply(s, ToggleHalf())
    assert {c.half for c in s.clicks} == {"far"}
    s = apply(s, Click(1, 1))  # a new mark inherits the set's half
    assert s.clicks[-1].half == "far"


def test_commit_stores_setter_position_and_check_flags_missing() -> None:
    s = apply(_s(), MarkSetStart())
    s = apply(s, Click(1, 1))
    base = (SetField("destino", "Zona 4"), SetField("calidad", "2"), SetField("resultado", "Sigue"))
    a = apply(s, Mark("start"))
    assert apply(a, SetDraftPos(7, 8)).draft.setter_x == 7
    for act in (*base, SetDraftPos(412, 300), Commit()):
        a = apply(a, act)
    assert (a.rows[0].setter_x, a.rows[0].setter_y) == ("412", "300")
    b = apply(s, Mark("start"))
    for act in (*base, Commit()):
        b = apply(b, act)
    assert b.rows[0].setter_x == ""
    assert any("setter position missing" in p for p in check_session(b))
    assert not any("setter position" in p for p in check_session(a))
    assert apply(s, SetDraftPos(1, 2)).draft.setter_x is None  # needs [ first


def test_nosets_toggle_and_check_session_flags_unreviewed_clips() -> None:
    s = apply(_s(), MarkSetStart())
    s = apply(s, Click(1, 1))
    assert sum("no labels and not marked" in p for p in check_session(s)) == 3
    s = apply(s, MarkNoSets())
    assert s.no_sets == ("m/0",)
    assert sum("no labels and not marked" in p for p in check_session(s)) == 2
    s = apply(s, MarkNoSets())
    assert s.no_sets == ()
    for act in (
        Mark("start"),
        SetField("destino", "Zona 4"),
        SetField("calidad", "2"),
        SetField("resultado", "Sigue"),
        Commit(),
    ):
        s = apply(s, act)
    assert apply(s, MarkNoSets()).no_sets == ()  # refused: the clip has labels
    both = replace(s, no_sets=("m/0",))
    assert any("has labels and is marked" in p for p in check_session(both))
    assert to_video_px(512, 288, 0.5) == (1024, 576)


def test_undo_restores_labels_not_position() -> None:
    h = History(apply(_s(), MarkSetStart()))
    h = step(h, Seek(10), 200)
    assert h.past == ()  # navigation is not pushed
    for a in (
        Mark("start"),
        SetField("destino", "Zona 4"),
        SetField("calidad", "1"),
        SetField("resultado", "Sigue"),
        Commit(),
    ):
        h = step(h, a, 200)
    assert len(h.now.rows) == 1
    h = step(h, Seek(5), 200)
    h = undo(h)
    assert h.now.rows == () and h.now.frame == 15
    assert undo(History(_s())).now == _s()


def test_undo_depth_is_bounded() -> None:
    h = History(_s())
    for _ in range(10):
        h = step(h, MarkSetStart(), 3)
        h = step(h, MarkSetStart(), 3)
    assert len(h.past) == 3


def test_default_keymap_parses() -> None:
    cfg = LabellerConfig.model_validate(
        yaml.safe_load(Path("configs/labeller.yaml").read_text(encoding="utf-8"))
    )
    km = keymap(cfg)
    assert km["q"] == SetField("destino", "Zona 4")
    assert km[","] == Seek(-1)
