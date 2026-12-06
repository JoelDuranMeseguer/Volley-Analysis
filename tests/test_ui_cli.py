from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from volleystats.cli import main
from volleystats.clips import ClipInfo, write_clip_index
from volleystats.io.labeller_ui import BAR_H, render
from volleystats.io.labels import label_paths, save_session
from volleystats.session import (
    Click,
    Commit,
    LabellerConfig,
    Mark,
    MarkSetStart,
    Session,
    SetField,
    apply,
)

CFG = LabellerConfig.model_validate(
    yaml.safe_load(Path("configs/labeller.yaml").read_text(encoding="utf-8"))
)


def _clips() -> tuple[ClipInfo, ...]:
    return tuple(
        ClipInfo(f"match01/{i}", "match01", f"{i}.mp4", i, 5.0, 30.0, 150, 1024, 576, None)
        for i in range(3)
    )


def test_render_size_without_display() -> None:
    s = Session("match01", "P", "08/11/2026", _clips())
    s = apply(apply(s, MarkSetStart()), Click(50, 60))
    img = render(s, np.zeros((576, 1024, 3), dtype=np.uint8), CFG)
    assert img.shape == (576 + BAR_H, 1024 + CFG.panel_width_px, 3)
    assert img.any()


def test_check_labels_cli_reports_problems_and_ok(tmp_path: Path, capsys: object) -> None:
    clips_csv = tmp_path / "clips.csv"
    write_clip_index(clips_csv, list(_clips()), sets=None)
    labels = tmp_path / "labels"
    s = Session("match01", "P", "08/11/2026", _clips())
    s = apply(s, MarkSetStart())
    save_session(s, labels)
    argv = [
        "check-labels",
        "--match",
        "match01",
        "--clips",
        str(clips_csv),
        "--labels-dir",
        str(labels),
        "--config",
        "configs/labeller.yaml",
    ]
    assert main(argv) == 1  # no setter click yet
    s = apply(s, Click(1, 2))
    for a in (
        Mark("start"),
        SetField("destino", "Zona 4"),
        SetField("calidad", "3"),
        SetField("resultado", "Punto"),
        Commit(),
    ):
        s = apply(s, a)
    save_session(s, labels)
    assert label_paths(labels, "match01")[0].exists()
    assert main(argv) == 0
