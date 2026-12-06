from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_splits_are_frozen_and_disjoint() -> None:
    s = yaml.safe_load((ROOT / "data/splits.yaml").read_text(encoding="utf-8"))
    assert s["test"] == ["match01"]
    assert s["val"] == ["match02"]
    assert s["train"] == ["match03", "match04"]
    all_m = s["test"] + s["val"] + s["train"]
    assert len(all_m) == len(set(all_m))


def test_splits_agree_with_matches_yaml() -> None:
    s = yaml.safe_load((ROOT / "data/splits.yaml").read_text(encoding="utf-8"))
    m = yaml.safe_load((ROOT / "data/matches.yaml").read_text(encoding="utf-8"))["matches"]
    for entry in m:
        assert entry["id"] in s[entry["split"]]
