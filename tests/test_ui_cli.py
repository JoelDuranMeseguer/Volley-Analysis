from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import yaml

from volleystats.cli import main
from volleystats.clips import ClipInfo, write_clip_index
from volleystats.io.labeller_ui import (
    BAR_H,
    _Ui,
    cheatsheet,
    close_button_rect,
    frame_delay_ms,
    next_speed,
    render,
)
from volleystats.io.labels import label_paths, save_session
from volleystats.session import (
    Click,
    Commit,
    GotoClip,
    History,
    LabellerConfig,
    Mark,
    MarkNoSets,
    MarkSetStart,
    Session,
    SetDraftPos,
    SetField,
    apply,
    keymap,
    ui_keymap,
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
        SetDraftPos(1, 2),
        SetField("destino", "Zona 4"),
        SetField("calidad", "3"),
        SetField("resultado", "Punto"),
        Commit(),
    ):
        s = apply(s, a)
    save_session(s, labels)
    assert label_paths(labels, "match01")[0].exists()
    assert main(argv) == 1  # clips 1 and 2 are neither labelled nor marked p
    s = apply(apply(apply(apply(s, GotoClip(1)), MarkNoSets()), GotoClip(1)), MarkNoSets())
    save_session(s, labels)
    assert main(argv) == 0


def test_config_has_pase_undo_play_click_keys() -> None:
    km, ui = keymap(CFG), ui_keymap(CFG)
    assert km["z"] == SetField("pase", "Pase perfecto")
    assert km["c"] == SetField("pase", "Pase bueno")
    assert km["v"] == SetField("pase", "Pase malo")
    assert km["m"] == SetField("pase", "Sin pase")
    assert ui == {
        "u": "undo",
        " ": "play",
        "t": "click",
        "-": "slower",
        "+": "faster",
    }
    assert len(set(CFG.keys)) == len(CFG.keys)


def test_pase_is_optional_and_written_when_set() -> None:
    s = apply(Session("match01", "P", "f", _clips()), MarkSetStart())
    base = (
        Mark("start"),
        SetField("destino", "Zona 4"),
        SetField("calidad", "2"),
        SetField("resultado", "Sigue"),
    )
    a = s
    for act in base:
        a = apply(a, act)
    a = apply(a, Commit())
    assert a.rows[0].pase == ""
    b = apply(s, SetField("pase", "Pase malo"))
    for act in base:
        b = apply(b, act)
    b = apply(b, Commit())
    assert b.rows[0].pase == "Pase malo"


def test_cheatsheet_lists_every_key() -> None:
    text = " ".join(cheatsheet(CFG))
    for key in (
        "z=Pase perfecto",
        "q=Zona 4",
        "u=undo",
        "espacio=play",
        "t=click",
        "]=",
        "Enter=commit",
    ):
        assert key in text, key


def test_speeds_step_and_clamp() -> None:
    assert CFG.speeds == [0.25, 0.5, 1.0]
    assert next_speed(CFG.speeds, 1.0, -1) == 0.5
    assert next_speed(CFG.speeds, 0.5, -1) == 0.25
    assert next_speed(CFG.speeds, 0.25, -1) == 0.25
    assert next_speed(CFG.speeds, 0.5, 1) == 1.0
    assert next_speed(CFG.speeds, 1.0, 1) == 1.0


def test_frame_delay_matches_speed() -> None:
    assert frame_delay_ms(30.0, 1.0) == 33
    assert frame_delay_ms(30.0, 0.25) == 133
    assert frame_delay_ms(0.0, 1.0) == 1000


def test_clip_change_pauses_and_speed_keys_work() -> None:
    ui = _Ui(Session("match01", "P", "f", _clips()), CFG, Path())
    assert ui.playing is False and ui.speed == 1.0
    ui.handle(ord(" "))
    assert ui.playing is True
    ui.handle(ord("-"))
    ui.handle(ord("-"))
    assert ui.speed == 0.25
    ui.handle(ord("+"))
    assert ui.speed == 0.5
    ui.handle(ord("n"))  # next clip: opens paused
    assert ui.hist.now.clip_idx == 1
    assert ui.playing is False
    ui.handle(ord(" "))
    ui.handle(ord("o"))  # +10 frames, still mid-clip: keeps playing
    assert ui.playing is True
    ui.hist = History(replace(ui.hist.now, frame=148), ui.hist.past)
    ui.handle(-1)  # play tick reaches the last frame (149)
    assert ui.hist.now.frame == 149
    assert ui.playing is False


def test_config_keys_do_not_collide_ignoring_case_or_shift() -> None:
    """The window may give n and N (or , and <) the same code, so such keys must not coexist."""
    keys = list(CFG.keys)
    folded = [k.lower() for k in keys]
    assert len(set(folded)) == len(folded), "keys collide when case is ignored"
    assert not [k for k in keys if k != k.lower()], "uppercase keys cannot be told from lowercase"
    assert not [k for k in keys if k in "<>"], "shifted keys (< >) are not reliable"


def test_cheatsheet_lists_setstart_and_jump_keys() -> None:
    text = " ".join(cheatsheet(CFG))
    assert "g=setstart" in text
    assert "i=-10f" in text and "o=+10f" in text


def test_bracket_asks_for_setter_click_and_t_marks_any_frame() -> None:
    ui = _Ui(apply(Session("match01", "P", "f", _clips()), MarkSetStart()), CFG, Path())
    ui.handle(ord("["))
    assert ui.click_mode == "start"
    z = CFG.display_scale
    ui.on_mouse(cv2.EVENT_LBUTTONDOWN, round(300 * z), round(200 * z), 0, None)
    ui.handle(-1)
    assert (ui.hist.now.draft.setter_x, ui.hist.now.draft.setter_y) == (300, 200)
    assert ui.click_mode == ""
    ui.handle(ord("t"))
    assert ui.click_mode == "mark"
    ui.handle(ord("x"))  # any other key cancels the request
    assert ui.click_mode == ""
    ui.handle(ord("t"))
    ui.on_mouse(cv2.EVENT_LBUTTONDOWN, round(10 * z), round(20 * z), 0, None)
    ui.handle(-1)
    assert [(c.x, c.y) for c in ui.hist.now.clicks] == [(10, 20)]
    ui.handle(ord("p"))
    assert ui.hist.now.no_sets == ("match01/0",)


def test_keys_p_nosets_and_jump_keys() -> None:
    assert CFG.keys["p"] == "nosets"
    assert (CFG.keys["i"], CFG.keys["o"]) == ("seek:-10", "seek:10")


def test_close_button_sets_quit_and_is_not_a_setter_click() -> None:
    ui = _Ui(apply(Session("match01", "P", "f", _clips()), MarkSetStart()), CFG, Path())
    x0, y0, x1, y1 = close_button_rect(1024, 576, CFG.panel_width_px)
    z = CFG.display_scale
    ui.click_mode = "mark"
    ui.on_mouse(cv2.EVENT_LBUTTONDOWN, round((x0 + 5) * z), round((y0 + 5) * z), 0, None)
    assert ui.quit is True
    assert not ui.pending
    img = render(ui.hist.now, np.zeros((576, 1024, 3), dtype=np.uint8), CFG)
    assert img[y0:y1, x0:x1].any()
