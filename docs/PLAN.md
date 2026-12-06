# Plan

Each milestone has a single "Done when" criterion that Claude can verify on its own.
Work top to bottom; skip a milestone only if it is listed under "Blocked".

## Blocked
<!-- Things only Joel can provide. Claude: add items here instead of guessing. -->
- [ ] **Labelled data:** 20-30 rallies from ≥ 3 matches, labelled in data/labels/ (format in cv-conventions). Needed from M3 onwards.

## Milestones

### M0 — Project skeleton
- [ ] Done when: `uv sync` works, the Stop-hook checks pass, CI runs ruff + mypy + pytest on push.

### M1 — Video I/O and court calibration
- [ ] Done when: given a video and 4 manually clicked court corners, pixel ↔ court-metre mapping has
  < 0.3 m error on 10 hand-marked test points (unit test with fixture frame).

### M2 — Ball and player detection baseline
- [ ] Done when: an off-the-shelf detector runs on the fixture clip; ball recall per frame and
  person mAP@0.5 are reported in experiments/LOG.md (no target — this is the baseline).

### M3 — Rally segmentation
- [ ] Done when: rallies are cut automatically with ≥ 0.90 recall vs labelled rally boundaries (±1 s).

### M4 — Set detection (second touch by the setter)
- [ ] Done when: set-detection F1 ≥ 0.85 on the test split (eval-protocol).

### M5 — Destination and result
- [ ] Done when: destination accuracy ≥ 0.80 and result accuracy ≥ 0.75 on matched sets.

### M6 — Semi-automatic review export
- [ ] Done when: the pipeline exports a CSV that the mobile app's analysis script reads without
  changes, with `calidad` empty for Joel to fill in while reviewing clips.

### M7 — Set-quality estimation
- [ ] Done when: Spearman ρ ≥ 0.5 between predicted quality and Joel's labels on the test split.
