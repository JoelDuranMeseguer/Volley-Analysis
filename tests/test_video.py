from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from volleystats.io.video import FrameSource, iter_frames

pytestmark = pytest.mark.slow

N = 60


def _make_clip(path: Path) -> None:
    """H.264 with B-frames (the case where POS_FRAMES seeking goes wrong)."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=128x96:rate=30:duration=2",
            "-c:v",
            "libx264",
            "-bf",
            "2",
            "-g",
            "30",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )


def test_random_access_matches_sequential_decode(tmp_path: Path) -> None:
    p = tmp_path / "c.mp4"
    _make_clip(p)
    seq = dict(iter_frames(p))
    assert len(seq) == N
    src = FrameSource(p, cache_frames=8)
    order = [30, 5, 59, 0, 31, 29, 58, 12]
    for i in order:
        assert np.array_equal(src.read(i), seq[i]), i
    with pytest.raises(IndexError):
        src.read(N)
    assert src.n_frames == N
    with pytest.raises(IndexError):
        src.read(N + 5)
    src.close()
