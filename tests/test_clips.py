from __future__ import annotations

import csv
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from volleystats.clips import (
    ClipInfo,
    order_key,
    parse_ffprobe,
    propose_sets,
    read_clip_index,
    write_clip_index,
)
from volleystats.io.index import ClipsConfig, build_index

PROBE = {
    "streams": [
        {
            "codec_type": "video",
            "width": 1024,
            "height": 576,
            "avg_frame_rate": "30/1",
            "nb_frames": "111",
            "duration": "3.700000",
        },
        {"codec_type": "audio"},
    ],
    "format": {"duration": "3.700000", "tags": {}},
}


def test_parse_ffprobe_basic() -> None:
    c = parse_ffprobe("match02", Path("VID-20261206-WA0072.mp4"), PROBE)
    assert c.clip_id == "match02/VID-20261206-WA0072"
    assert (c.width, c.height, c.n_frames) == (1024, 576, 111)
    assert c.fps == pytest.approx(30.0)
    assert c.duration_s == pytest.approx(3.7)
    assert c.start_time is None
    assert c.order == 72


def test_parse_ffprobe_fractional_fps_and_creation_time() -> None:
    probe = {
        "streams": [
            {
                "codec_type": "video",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30000/1001",
                "nb_frames": "300",
            }
        ],
        "format": {"duration": "10.01", "tags": {"creation_time": "2026-11-08T20:14:32.000000Z"}},
    }
    c = parse_ffprobe("m", Path("a.mp4"), probe)
    assert c.fps == pytest.approx(29.97, abs=0.01)
    assert c.start_time == datetime(2026, 11, 8, 20, 14, 32, tzinfo=UTC)


def test_parse_ffprobe_without_video_stream_raises() -> None:
    with pytest.raises(ValueError, match="video"):
        parse_ffprobe("m", Path("a.mp4"), {"streams": [{"codec_type": "audio"}], "format": {}})


def test_parse_ffprobe_missing_nb_frames_estimates_from_duration() -> None:
    probe = {
        "streams": [{"codec_type": "video", "width": 10, "height": 10, "avg_frame_rate": "25/1"}],
        "format": {"duration": "2.0"},
    }
    assert parse_ffprobe("m", Path("a.mp4"), probe).n_frames == 50


def test_order_key_sorts_numerically_not_lexically() -> None:
    names = ["VID-1-WA0100.mp4", "VID-1-WA0009.mp4", "VID-1-WA0072.mp4"]
    assert sorted(names, key=order_key) == [names[1], names[2], names[0]]


def test_order_key_without_digits_goes_last_alphabetically() -> None:
    assert sorted(["b.mp4", "WA0001.mp4", "a.mp4"], key=order_key) == [
        "WA0001.mp4",
        "a.mp4",
        "b.mp4",
    ]


def _clip(order: int, start: datetime | None, dur: float = 4.0) -> ClipInfo:
    return ClipInfo(
        clip_id=f"m/{order}",
        match="m",
        path=f"{order}.mp4",
        order=order,
        duration_s=dur,
        fps=30.0,
        n_frames=int(dur * 30),
        width=10,
        height=10,
        start_time=start,
    )


def test_propose_sets_splits_on_gap() -> None:
    t = datetime(2026, 1, 1, 20, 0, 0, tzinfo=UTC)
    clips = [
        _clip(1, t),
        _clip(2, t + timedelta(seconds=30)),
        _clip(3, t + timedelta(seconds=30 + 4 + 120)),  # 120 s gap -> new set
        _clip(4, t + timedelta(seconds=30 + 4 + 120 + 30)),
    ]
    assert propose_sets(clips, gap_s=60.0) == [1, 1, 2, 2]


def test_propose_sets_without_times_returns_none() -> None:
    assert propose_sets([_clip(1, None), _clip(2, None)], gap_s=60.0) is None


def test_write_clip_index_columns_and_empty_values(tmp_path: Path) -> None:
    out = tmp_path / "clips.csv"
    write_clip_index(out, [_clip(1, None)], sets=None)
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[0]["clip_id"] == "m/1"
    assert rows[0]["start_time"] == ""
    assert rows[0]["set"] == ""
    assert rows[0]["order"] == "1"


@pytest.mark.slow
def test_index_real_fixture_clip(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    match = tmp_path / "raw" / "match01"
    match.mkdir(parents=True)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=64x48:rate=30:duration=1",
            str(match / "VID-1-WA0010.mp4"),
        ],
        check=True,
    )
    out = tmp_path / "clips.csv"
    clips = build_index(
        tmp_path / "raw", tmp_path, out, ClipsConfig(set_gap_s=60, clip_glob="*.mp4")
    )
    assert len(clips) == 1
    assert clips[0].n_frames == 30
    assert clips[0].path == "raw/match01/VID-1-WA0010.mp4"


def test_read_clip_index_round_trip(tmp_path: Path) -> None:
    t = datetime(2026, 1, 1, 20, 0, 0, tzinfo=UTC)
    clips = [_clip(1, t), _clip(2, None)]
    out = tmp_path / "c.csv"
    write_clip_index(out, clips, sets=None)
    back = read_clip_index(out.read_text(encoding="utf-8"))
    assert [c.clip_id for c in back] == ["m/1", "m/2"]
    assert back[0].start_time == t
    assert back[1].start_time is None
    assert back[0].n_frames == clips[0].n_frames
    assert back[0].fps == pytest.approx(30.0)
