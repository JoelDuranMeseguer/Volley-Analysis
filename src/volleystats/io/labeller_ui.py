"""OpenCV-highgui front end of the labeller: keys and clicks become Actions, state is drawn."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from volleystats.io.labels import save_session
from volleystats.io.video import Frame, FrameSource
from volleystats.session import (
    Action,
    Click,
    History,
    LabellerConfig,
    Seek,
    Session,
    keymap,
    set_number_at,
    step,
    undo,
)

WINDOW = "volleystats labeller"
BAR_H = 90
WHITE = (255, 255, 255)
GREEN = (80, 220, 80)
YELLOW = (0, 220, 255)
RED = (60, 60, 255)
KEY_ESC = 27
KEY_SPACE = 32
LIST_ROWS = 24


def _text(img: Frame, text: str, x: int, y: int, color: tuple[int, int, int] = WHITE) -> None:
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def render(s: Session, frame: Frame, cfg: LabellerConfig) -> Frame:
    """Frame + clip-list panel + status bar. Pure drawing; works without a display."""
    h, w = frame.shape[:2]
    canvas = np.zeros((h + BAR_H, w + cfg.panel_width_px, 3), dtype=np.uint8)
    canvas[:h, :w] = frame
    clip = s.clips[s.clip_idx]
    n_set = set_number_at(s, s.clip_idx)
    for k in s.clicks:
        if k.clip_id == clip.clip_id and k.frame == s.frame:
            cv2.circle(canvas, (k.x, k.y), 14, YELLOW, 2)
    first = max(0, min(s.clip_idx - LIST_ROWS // 2, len(s.clips) - LIST_ROWS))
    for row, i in enumerate(range(first, min(len(s.clips), first + LIST_ROWS))):
        c = s.clips[i]
        n_rows = sum(1 for r in s.rows if r.video_id == c.clip_id)
        mark = "*" if c.clip_id in s.set_starts else " "
        label = f"{'>' if i == s.clip_idx else ' '}{mark}{i + 1:3d} {c.clip_id.split('/')[-1][-8:]}"
        _text(canvas, f"{label} {n_rows or ''}", w + 8, 20 + row * 22, GREEN if n_rows else WHITE)
    d = s.draft
    _text(
        canvas,
        f"{clip.clip_id}  clip {s.clip_idx + 1}/{len(s.clips)}  "
        f"frame {s.frame}/{clip.n_frames - 1}  set {n_set or '-'}",
        8,
        h + 22,
    )
    _text(
        canvas,
        f"draft: start={d.start} end={d.end} destino={d.destino or '-'} "
        f"calidad={d.calidad or '-'} resultado={d.resultado or '-'}",
        8,
        h + 46,
        YELLOW,
    )
    _text(canvas, s.message, 8, h + 70, RED)
    return canvas


class _Ui:
    """Mutable UI-only state (current reader, click mode, play flag). Labels live in History."""

    def __init__(self, s: Session, cfg: LabellerConfig, root: Path) -> None:
        self.cfg, self.root = cfg, root
        self.keys = keymap(cfg)
        self.hist = History(s)
        self.src: FrameSource | None = None
        self.src_clip = ""
        self.click_mode = False
        self.playing = False
        self.pending: list[Action] = []

    def on_mouse(self, event: int, x: int, y: int, _flags: int, _param: object) -> None:
        """Queue a setter click when click mode is on and the click is inside the video."""
        if event == cv2.EVENT_LBUTTONDOWN and self.click_mode and x < self.hist.now.clips[0].width:
            self.pending.append(Click(x, y))
            self.click_mode = False

    def frame(self) -> Frame:
        """Return the decoded frame at the cursor (clamps it if past the clip end)."""
        s = self.hist.now
        clip = s.clips[s.clip_idx]
        if self.src is None or self.src_clip != clip.clip_id:
            self.close()
            self.src = FrameSource(self.root / clip.path, self.cfg.cache_frames)
            self.src_clip = clip.clip_id
        try:
            return self.src.read(s.frame)
        except IndexError:
            last = (self.src.n_frames or 1) - 1
            self.hist = History(replace(s, frame=max(0, last)), self.hist.past)
            return self.src.read(self.hist.now.frame)

    def close(self) -> None:
        """Release the current reader."""
        if self.src is not None:
            self.src.close()
            self.src = None

    def handle(self, key: int) -> None:
        """Apply one key press (or a play tick when ``key == -1``)."""
        depth = self.cfg.undo_depth
        char = chr(key & 0xFF) if key != -1 else ""
        if key == KEY_SPACE:
            self.playing = not self.playing
        elif char == "u":
            self.hist = undo(self.hist)
        elif char == "t":
            self.click_mode = True
        elif char in self.keys:
            self.hist = step(self.hist, self.keys[char], depth)
        elif key == -1 and self.playing:
            self.hist = step(self.hist, Seek(1), depth)
        while self.pending:
            self.hist = step(self.hist, self.pending.pop(), depth)


def _changed(a: Session, b: Session) -> bool:
    return (a.rows, a.set_starts, a.clicks, a.clip_idx) != (
        b.rows,
        b.set_starts,
        b.clicks,
        b.clip_idx,
    )


def run(s: Session, cfg: LabellerConfig, labels_dir: Path, root: Path) -> Session:
    """Interactive loop. Saves after every change that touches labels; Esc saves and quits."""
    ui = _Ui(s, cfg, root)
    cv2.namedWindow(WINDOW)
    cv2.setMouseCallback(WINDOW, ui.on_mouse)
    try:
        while True:
            cv2.imshow(WINDOW, render(ui.hist.now, ui.frame(), cfg))
            key = cv2.waitKeyEx(30 if ui.playing else 0)
            if key == KEY_ESC:
                break
            before = ui.hist.now
            ui.handle(key)
            if _changed(before, ui.hist.now):
                save_session(ui.hist.now, labels_dir)
    finally:
        save_session(ui.hist.now, labels_dir)
        ui.close()
        cv2.destroyAllWindows()
    return ui.hist.now
