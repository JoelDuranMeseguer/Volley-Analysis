from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from volleystats.clips import ClipInfo
from volleystats.io.labels import (
    label_paths,
    load_session,
    read_labels,
    save_session,
    write_labels_atomic,
)
from volleystats.labels import LabelRow
from volleystats.session import (
    Click,
    Commit,
    GotoClip,
    LabellerConfig,
    Mark,
    MarkNoSets,
    MarkSetStart,
    Seek,
    SetDraftPos,
    SetField,
    apply,
)

CFG = LabellerConfig.model_validate(
    yaml.safe_load(Path("configs/labeller.yaml").read_text(encoding="utf-8"))
)
CLIPS = [
    ClipInfo(f"match01/{i}", "match01", f"{i}.mp4", i, 5.0, 30.0, 150, 1024, 576, None)
    for i in range(3)
]


def test_atomic_write_leaves_no_temp_file(tmp_path: Path) -> None:
    p = tmp_path / "x.csv"
    write_labels_atomic(p, [LabelRow(partido="P", set="1")])
    assert [f.name for f in tmp_path.iterdir()] == ["x.csv"]
    assert read_labels(p)[0].partido == "P"


def test_first_launch_needs_partido_and_fecha(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="partido"):
        load_session("match01", tmp_path, CLIPS, CFG)


def test_save_and_resume_restores_everything(tmp_path: Path) -> None:
    s = load_session("match01", tmp_path, CLIPS, CFG, ("Rival", "08/11/2026"))
    s = apply(s, MarkSetStart())
    s = apply(s, Click(100, 200, "far"))
    s = apply(s, Seek(12))
    s = apply(s, Click(110, 210))  # second mark in the same set
    for a in (
        Mark("start"),
        SetDraftPos(120, 220),
        SetField("destino", "Central"),
        SetField("calidad", "2"),
        SetField("resultado", "Sigue"),
        Commit(),
        GotoClip(1),
        MarkNoSets(),
        Seek(7),
    ):
        s = apply(s, a)
    save_session(s, tmp_path)
    csv_path, sets_path = label_paths(tmp_path, "match01")
    assert csv_path.exists() and sets_path.exists()
    assert not list(tmp_path.glob("*.tmp"))
    back = load_session("match01", tmp_path, CLIPS, CFG)
    assert back.rows == s.rows
    assert back.set_starts == s.set_starts
    assert back.clicks == s.clicks and len(back.clicks) == 2
    assert back.no_sets == s.no_sets == ("match01/1",)
    assert (back.rows[0].setter_x, back.rows[0].setter_y) == ("120", "220")
    assert (back.clip_idx, back.frame) == (1, 7)
    assert (back.partido, back.fecha) == ("Rival", "08/11/2026")
