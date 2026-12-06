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
    Mark,
    Seek,
    Session,
    SetDraftPos,
    clip_index,
    keymap,
    set_number_at,
    step,
    to_video_px,
    ui_keymap,
    undo,
)

WINDOW = "volleystats labeller"
BAR_H = 110
WHITE = (255, 255, 255)
GREEN = (80, 220, 80)
YELLOW = (0, 220, 255)
RED = (60, 60, 255)
KEY_ESC = 27
IDLE_POLL_MS = 100  # paused: wake up regularly so mouse clicks are applied without a key press
BUTTON_W, BUTTON_H, BUTTON_MARGIN = 120, 34, 12
LIST_ROWS = 9
LINE_H = 17
FONT_SMALL = 0.42
WRAP = 52
KEY_NAMES = {" ": "espacio", "\r": "Enter", "\t": "Tab"}
GROUPS = (
    ("mover", ("seek", "goto")),
    ("marcar", ("mark",)),
    ("pase", ("field:pase",)),
    ("destino", ("field:destino",)),
    ("calidad", ("field:calidad",)),
    ("resultado", ("field:resultado",)),
)


def close_button_rect(video_w: int, video_h: int, panel_w: int) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the Close button, bottom-right under the side panel (video pixels)."""
    x1 = video_w + panel_w - BUTTON_MARGIN
    y0 = video_h + BUTTON_MARGIN
    return x1 - BUTTON_W, y0, x1, y0 + BUTTON_H


def _text(
    img: Frame,
    text: str,
    pos: tuple[int, int],
    color: tuple[int, int, int] = WHITE,
    *,
    scale: float = 0.5,
) -> None:
    cv2.putText(img, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def _wrap(text: str, width: int, indent: str = "  ") -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split(" "):
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = indent + word
        else:
            cur = f"{cur} {word}" if cur else word
    return [*lines, cur]


def _short(spec: str) -> str:
    """Short label of a keymap entry: ``field:destino=Zona 4`` becomes ``Zona 4``."""
    arg = spec.partition(":")[2]
    if spec.startswith("goto:"):
        return f"clip{int(arg):+d}"
    if spec.startswith("seek:"):
        return f"{int(arg):+d}f"
    return arg.partition("=")[2] or arg


def cheatsheet(cfg: LabellerConfig) -> list[str]:
    """Lines listing every key of the config, grouped (generated, so it never goes stale)."""
    lines: list[str] = []
    used: set[str] = set()
    for title, prefixes in GROUPS:
        items = [
            f"{KEY_NAMES.get(k, k)}={_short(v)}"
            for k, v in cfg.keys.items()
            if any(v.startswith(p) for p in prefixes)
        ]
        used.update(k for k, v in cfg.keys.items() if any(v.startswith(p) for p in prefixes))
        if items:
            lines += _wrap(f"{title}: " + "  ".join(items), WRAP)
    rest = [f"{KEY_NAMES.get(k, k)}={v}" for k, v in cfg.keys.items() if k not in used]
    return [*lines, *_wrap("otros: " + "  ".join(rest), WRAP)]


def _state_lines(s: Session) -> list[tuple[str, tuple[int, int, int]]]:
    d = s.draft
    fields = (
        ("inicio [", d.start, True),
        ("fin ]", d.end, False),
        ("pase", d.pase, False),
        ("posición", None if d.setter_x is None else f"{d.setter_x},{d.setter_y}", True),
        ("destino", d.destino, True),
        ("calidad", d.calidad, True),
        ("resultado", d.resultado, True),
    )
    out = []
    for label, value, required in fields:
        filled = value not in (None, "")
        color = GREEN if filled else (RED if required else WHITE)
        shown = str(value) if filled else ("FALTA" if required else "(vacío)")
        out.append((f"{label:10s} {shown}", color))
    return out


def next_speed(speeds: list[float], current: float, delta: int) -> float:
    """Move ``delta`` steps along the configured speeds (clamped at both ends)."""
    i = speeds.index(current) if current in speeds else len(speeds) - 1
    return speeds[max(0, min(len(speeds) - 1, i + delta))]


def frame_delay_ms(fps: float, speed: float) -> int:
    """Wait between frames so playback runs at ``speed`` times real time."""
    return max(1, round(1000.0 / (max(fps, 1.0) * speed)))


def render(  # noqa: PLR0913 - one drawing function; the view state arrives as keywords
    s: Session,
    frame: Frame,
    cfg: LabellerConfig,
    *,
    playing: bool = False,
    speed: float = 1.0,
    click_mode: str = "",
) -> Frame:
    """Frame + side panel (clip list, current label, key cheat sheet) + status bar."""
    h, w = frame.shape[:2]
    canvas = np.zeros((h + BAR_H, w + cfg.panel_width_px, 3), dtype=np.uint8)
    canvas[:h, :w] = frame
    clip = s.clips[s.clip_idx]
    n_set = set_number_at(s, s.clip_idx)
    for k in s.clicks:
        if k.clip_id == clip.clip_id and k.frame == s.frame:
            cv2.circle(canvas, (k.x, k.y), 14, YELLOW, 2)
    if s.draft.setter_x is not None and s.draft.setter_y is not None and s.frame == s.draft.start:
        cv2.circle(canvas, (s.draft.setter_x, s.draft.setter_y), 14, GREEN, 2)
    for r in s.rows:
        if r.video_id == clip.clip_id and r.frame_start == str(s.frame) and r.setter_x.isdigit():
            cv2.circle(canvas, (int(r.setter_x), int(r.setter_y)), 10, GREEN, 1)
    x = w + 8
    y = 16
    first = max(0, min(s.clip_idx - LIST_ROWS // 2, len(s.clips) - LIST_ROWS))
    for i in range(first, min(len(s.clips), first + LIST_ROWS)):
        c = s.clips[i]
        n_rows = sum(1 for r in s.rows if r.video_id == c.clip_id)
        mark = "*" if c.clip_id in s.set_starts else " "
        no_set = c.clip_id in s.no_sets
        label = f"{'>' if i == s.clip_idx else ' '}{mark}{i + 1:3d} {c.clip_id.split('/')[-1]}"
        _text(
            canvas,
            f"{label} {n_rows or ('sin colocación' if no_set else '')}",
            (x, y),
            GREEN if (n_rows or no_set) else WHITE,
            scale=FONT_SMALL,
        )
        y += LINE_H
    y += 8
    editing = f" (editando fila {s.selected + 1})" if s.selected is not None else ""
    _text(canvas, f"ETIQUETA ACTUAL{editing}", (x, y), YELLOW, scale=FONT_SMALL)
    y += LINE_H
    for text, color in _state_lines(s):
        _text(canvas, text, (x, y), color, scale=FONT_SMALL)
        y += LINE_H
    y += 8
    _text(canvas, "TECLAS", (x, y), YELLOW, scale=FONT_SMALL)
    y += LINE_H
    for line in cheatsheet(cfg):
        _text(canvas, line, (x, y), WHITE, scale=FONT_SMALL)
        y += LINE_H
    _text(
        canvas,
        f"{clip.clip_id}  clip {s.clip_idx + 1}/{len(s.clips)}  "
        f"frame {s.frame}/{clip.n_frames - 1}  set {n_set or '-'}  "
        f"{'PLAY' if playing else 'PAUSA'} {speed:g}x",
        (8, h + 25),
    )
    marked = n_set > 0 and any(
        set_number_at(s, clip_index(s, k.clip_id)) == n_set for k in s.clicks
    )
    if marked:
        _text(canvas, f"colocadora: marcada (set {n_set})", (8, h + 55), GREEN)
    else:
        _text(canvas, f"colocadora: SIN MARCAR (set {n_set or '-'})", (8, h + 55), RED)
    if click_mode:
        _text(canvas, "haz clic sobre la colocadora", (8, h + 85), YELLOW)
    else:
        _text(canvas, s.message, (8, h + 85), RED)
    bx0, by0, bx1, by1 = close_button_rect(w, h, cfg.panel_width_px)
    cv2.rectangle(canvas, (bx0, by0), (bx1, by1), WHITE, 1)
    _text(canvas, "Cerrar (Esc)", (bx0 + 8, by0 + 23), WHITE, scale=FONT_SMALL)
    return canvas


class _Ui:
    """Mutable UI-only state (current reader, click mode, play flag). Labels live in History."""

    def __init__(self, s: Session, cfg: LabellerConfig, root: Path) -> None:
        self.cfg, self.root = cfg, root
        self.keys = keymap(cfg)
        self.ui_keys = ui_keymap(cfg)
        self.hist = History(s)
        self.src: FrameSource | None = None
        self.src_clip = ""
        self.click_mode = ""  # "" | "mark" (t: any-frame setter mark) | "start" (after [)
        self.quit = False
        self.playing = False
        self.speed = cfg.speeds[-1]
        self.pending: list[Action] = []

    def on_mouse(self, event: int, x: int, y: int, _flags: int, _param: object) -> None:
        """Queue a setter click when click mode is on and the click is inside the video."""
        vx, vy = to_video_px(x, y, self.cfg.display_scale)
        clip = self.hist.now.clips[0]
        bx0, by0, bx1, by1 = close_button_rect(clip.width, clip.height, self.cfg.panel_width_px)
        if event == cv2.EVENT_LBUTTONDOWN and bx0 <= vx <= bx1 and by0 <= vy <= by1:
            self.quit = True
            return
        if event == cv2.EVENT_LBUTTONDOWN and self.click_mode and vx < self.hist.now.clips[0].width:
            self.pending.append(Click(vx, vy) if self.click_mode == "mark" else SetDraftPos(vx, vy))
            self.click_mode = ""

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
        before_clip = self.hist.now.clip_idx
        char = chr(key & 0xFF) if key != -1 else ""
        command = self.ui_keys.get(char)
        if key != -1:
            self.click_mode = ""  # any key cancels a pending click request
        if command == "play":
            self.playing = not self.playing
        elif command in ("slower", "faster"):
            self.speed = next_speed(self.cfg.speeds, self.speed, -1 if command == "slower" else 1)
        elif command == "undo":
            self.hist = undo(self.hist)
        elif command == "click":
            self.click_mode = "mark"
        elif char in self.keys:
            action = self.keys[char]
            self.hist = step(self.hist, action, depth)
            if isinstance(action, Mark) and action.which == "start":
                self.click_mode = "start"  # also ask where she is, at this frame
        elif key == -1 and self.playing:
            self.hist = step(self.hist, Seek(1), depth)
        while self.pending:
            self.hist = step(self.hist, self.pending.pop(), depth)
        now = self.hist.now
        if now.clip_idx != before_clip or now.frame >= now.clips[now.clip_idx].n_frames - 1:
            self.playing = False  # every clip opens paused; playback stops at the last frame


def _changed(a: Session, b: Session) -> bool:
    return (a.rows, a.set_starts, a.clicks, a.no_sets, a.clip_idx) != (
        b.rows,
        b.set_starts,
        b.clicks,
        b.no_sets,
        b.clip_idx,
    )


def run(s: Session, cfg: LabellerConfig, labels_dir: Path, root: Path) -> Session:
    """Interactive loop. Saves after every change that touches labels; Esc saves and quits."""
    ui = _Ui(s, cfg, root)
    cv2.namedWindow(WINDOW)
    cv2.setMouseCallback(WINDOW, ui.on_mouse)
    try:
        while True:
            drawn = render(
                ui.hist.now,
                ui.frame(),
                cfg,
                playing=ui.playing,
                speed=ui.speed,
                click_mode=ui.click_mode,
            )
            shown = (
                drawn
                if cfg.display_scale == 1.0
                else np.asarray(
                    cv2.resize(
                        drawn,
                        None,
                        fx=cfg.display_scale,
                        fy=cfg.display_scale,
                        interpolation=cv2.INTER_LINEAR,
                    ),
                    dtype=np.uint8,
                )
            )
            cv2.imshow(WINDOW, shown)
            fps = ui.hist.now.clips[ui.hist.now.clip_idx].fps
            key = cv2.waitKeyEx(frame_delay_ms(fps, ui.speed) if ui.playing else IDLE_POLL_MS)
            window_closed = cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1
            if key == KEY_ESC or ui.quit or window_closed:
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
