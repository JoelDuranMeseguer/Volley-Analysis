"""Frame-exact video reading. The frame index is the number of the decoded frame (0-based).

``CAP_PROP_POS_FRAMES`` is never used: it can land off-target with B-frames. Seeking forward grabs
sequentially; seeking back beyond the cache reopens the file. This is the single definition of
"frame index" for labels and for the pipeline.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import cv2
import numpy as np
from numpy.typing import NDArray

Frame = NDArray[np.uint8]


class FrameSource:
    """Random access to frames of one clip, with an LRU cache of decoded frames."""

    def __init__(self, path: Path, cache_frames: int) -> None:
        """Open ``path``; keep at most ``cache_frames`` decoded frames."""
        self._path = path
        self._max = cache_frames
        self._cache: OrderedDict[int, Frame] = OrderedDict()
        self._cap = self._open()
        self._next = 0  # index of the next frame the capture will decode
        self.n_frames: int | None = None
        self.fps = float(self._cap.get(cv2.CAP_PROP_FPS))

    def _open(self) -> cv2.VideoCapture:
        cap = cv2.VideoCapture(str(self._path))
        if not cap.isOpened():
            raise OSError(f"cannot open {self._path}")
        return cap

    def _remember(self, idx: int, frame: Frame) -> None:
        self._cache[idx] = frame
        self._cache.move_to_end(idx)
        while len(self._cache) > self._max:
            self._cache.popitem(last=False)

    def read(self, idx: int) -> Frame:
        """Return decoded frame ``idx``. Raises IndexError past the end of the clip."""
        if idx < 0:
            raise IndexError(idx)
        if idx in self._cache:
            self._cache.move_to_end(idx)
            return self._cache[idx]
        if self.n_frames is not None and idx >= self.n_frames:
            raise IndexError(idx)
        if idx < self._next:
            self._cap.release()
            self._cap = self._open()
            self._next = 0
        while self._next <= idx:
            ok, frame = self._cap.read()
            if not ok:
                self.n_frames = self._next
                raise IndexError(idx)
            self._remember(self._next, cast(Frame, frame))  # cv2 returns BGR uint8 frames
            self._next += 1
        return self._cache[idx]

    def close(self) -> None:
        """Release the file."""
        self._cap.release()


def iter_frames(path: Path) -> Iterator[tuple[int, Frame]]:
    """Yield ``(index, frame)`` sequentially."""
    cap = cv2.VideoCapture(str(path))
    try:
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                return
            yield i, cast(Frame, frame)  # cv2 returns BGR uint8 frames
            i += 1
    finally:
        cap.release()
