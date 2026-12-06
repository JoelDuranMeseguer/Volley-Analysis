from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from volleystats.clips import ClipInfo
from volleystats.labels import (
    APP_COLUMNS,
    LabelRow,
    assign_rows_to_clips,
    format_label_csv,
    hora_for,
    parse_label_csv,
    validate_row,
)

FIXTURE = Path(__file__).parent / "fixtures" / "app_draft.csv"
TZ = "Europe/Madrid"


def test_round_trip_is_byte_identical() -> None:
    text = FIXTURE.read_text(encoding="utf-8")
    rows = parse_label_csv(text)
    assert len(rows) == 4
    assert rows[0].partido == 'CV "Rival, A"'
    assert rows[2].accion == "saque"
    assert format_label_csv(rows) == text


def test_parse_accepts_bom_crlf_and_nine_columns() -> None:
    header = ",".join(f'"{c}"' for c in APP_COLUMNS)
    body = '"P","08/11/2026","1","20:00:00","set","","Central","2","Sigue"'
    rows = parse_label_csv("﻿" + header + "\r\n" + body + "\r\n")
    assert rows[0].destino == "Central"
    assert rows[0].video_id == ""


def test_parse_rejects_unknown_column() -> None:
    with pytest.raises(ValueError, match="unknown"):
        parse_label_csv('"partido","fecha","extra"\n"a","b","c"\n')


def _ok(**kw: str) -> LabelRow:
    base = {
        "partido": "P",
        "fecha": "08/11/2026",
        "set": "1",
        "accion": "set",
        "destino": "Zona 4",
        "calidad": "3",
        "resultado": "Punto",
    }
    return LabelRow(**{**base, **kw})


def test_validate_row_ok_and_failures() -> None:
    assert validate_row(_ok()) == []
    assert validate_row(_ok(destino="Zona 9"))
    assert validate_row(_ok(calidad="4"))
    assert validate_row(_ok(resultado="Falta", calidad="2"))
    assert validate_row(_ok(set="6"))
    assert validate_row(_ok(frame_start="x"))
    assert validate_row(_ok(frame_start="10", frame_end="5"))
    assert validate_row(_ok(calidad="", resultado="Punto")) == []


def _clip(order: int, start: datetime | None, dur: float = 10.0) -> ClipInfo:
    return ClipInfo(
        f"m/{order}", "m", f"{order}.mp4", order, dur, 30.0, int(dur * 30), 10, 10, start
    )


def test_hora_for() -> None:
    assert hora_for(_clip(1, None), 0, 0.0, TZ) == ""
    t = datetime(2026, 11, 8, 19, 14, 30, tzinfo=UTC)  # 20:14:30 in Madrid (CET, UTC+1)
    assert hora_for(_clip(1, t), 60, 0.0, TZ) == "20:14:32"
    assert hora_for(_clip(1, t), 0, 3.0, TZ) == "20:14:33"
    late = datetime(2026, 11, 8, 22, 59, 59, tzinfo=UTC)
    assert hora_for(_clip(1, late), 30, 0.0, TZ) == "00:00:00"


def _row(hora: str) -> LabelRow:
    return _ok(hora=hora)


def test_assign_inside_after_gap_and_before() -> None:
    t0 = datetime(2026, 11, 8, 19, 0, 0, tzinfo=UTC)  # 20:00:00 Madrid
    clips = [_clip(1, t0), _clip(2, datetime(2026, 11, 8, 19, 1, 0, tzinfo=UTC))]
    rows = [
        _row("20:00:05"),  # inside clip 1
        _row("20:00:15"),  # after clip 1 (ends 20:00:10), before clip 2 -> precedes
        _row("20:00:10"),  # exactly at clip 1 end
        _row("19:59:00"),  # before first clip
        _row("20:20:00"),  # far after last clip
    ]
    ok, bad = assign_rows_to_clips(rows, clips, 0.0, TZ, max_gap_s=60.0)
    assert [r.video_id for r in ok] == ["m/1", "m/1", "m/1"]
    assert ok[0].frame_start == "150"
    assert ok[1].frame_start == ""
    assert len(bad) == 2


def test_assign_without_start_times_reports_reason() -> None:
    ok, bad = assign_rows_to_clips([_row("20:00:05")], [_clip(1, None)], 0.0, TZ, 60.0)
    assert ok == []
    assert bad[0][1] == "no start time"
