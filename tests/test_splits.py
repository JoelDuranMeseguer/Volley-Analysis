from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_splits_are_frozen_and_disjoint() -> None:
    """Splits are per match; a clip can never be in two splits because its match is in one."""
    s = yaml.safe_load((ROOT / "data/splits.yaml").read_text(encoding="utf-8"))
    assert s["test"] == ["match04"]
    assert s["val"] == ["match03"]
    assert s["train"] == ["match02"]
    assert s["excluded"] == ["match01"]
    all_m = s["test"] + s["val"] + s["train"] + s["excluded"]
    assert len(all_m) == len(set(all_m))


def test_splits_agree_with_matches_yaml() -> None:
    s = yaml.safe_load((ROOT / "data/splits.yaml").read_text(encoding="utf-8"))
    m = yaml.safe_load((ROOT / "data/matches.yaml").read_text(encoding="utf-8"))["matches"]
    for entry in m:
        assert entry["id"] in s[entry["split"]]
