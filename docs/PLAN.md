# Plan

Each milestone has a single "Done when" criterion that Claude can verify on its own.
Work top to bottom; skip a milestone only if it is listed under "Blocked".
Spec: docs/SPEC.md.

## Blocked
- [ ] **Labels (test = match 1, val = match 2):** Joel corrects/labels them in the M0b tool. Needed from M3 onwards.
- [ ] **Clips on this machine:** `data/raw/match01..04/` is not on this machine yet (and `ffprobe` is not installed), so `data/clips.csv` could not be generated. Joel must copy the clips (or run the indexer where they are). Needed for M3.
- [ ] **Clock check:** Joel confirms the app's `hora` and the clips' start times use the same clock (or gives the offset per match). Needed for alignment (M0b/M3).
- [ ] **Setter click per set:** Joel records it in the M0b tool. Needed for M3b.

## Milestones

### M0 — Project skeleton
- [ ] Done when: `uv sync` works, the Stop-hook checks pass, CI runs ruff + mypy + pytest on push.

### M0b — Labelling tool and label I/O
- [ ] Done when: the tool (keyboard-driven, frame-accurate, same vocabulary as the app) exports the app CSV
  schema plus `video_id, frame_start, frame_end` (clip-relative); a round-trip test (import app CSV → edit → export →
  re-import) is lossless on a fixture; it also records the per-set setter click. It loads a match as a list of clips from `data/clips.csv`, shows
  the clip list, and moves to the next clip with one key; app CSV rows are assigned to clips as in SPEC §5. `data/splits.yaml` is frozen
  (test = match 1, val = match 2, train = matches 3-4).

### M1 — Video I/O and court calibration (moving camera)
- [ ] Done when: given a clip and 4 clicked court corners (per clip), pixel ↔ court-metre mapping has < 0.3 m error
  on 10 hand-marked test points, AND per-frame calibration (court-line or feature tracking) holds the
  same error on a shaky/panning fixture clip, with unreliable frames flagged. Both-halves court and
  mirroring into setter's-half coordinates are covered by unit tests.

### M2 — Ball and player detection baseline, runtime check
- [ ] Done when: an off-the-shelf detector runs on the fixture clip; ball recall per frame and person
  mAP@0.5 are reported in experiments/LOG.md (no target — baseline). The same models exported to OpenVINO
  and timed on Joel's laptop; the speed extrapolated to a full match is recorded (budget: ≤ 3× match duration).

### M3 — Clip index and set boundaries
- [ ] Done when: `data/clips.csv` and `data/matches.yaml` are generated from `data/raw/matchNN/` (ffprobe: start
  time, duration, fps per clip; fixture-tested with a stubbed ffprobe), consecutive-clip time gaps give
  proposed set boundaries, and Joel confirms them (confirmed sets stored in `data/matches.yaml`). Every
  row of an app CSV is assigned to a clip by the contain-or-precede rule, with unmatched rows listed.
  Rallies are already cut (one clip each), so no segmentation is needed for these matches. The setter
  side is propagated inside each set.

### M3b — Setter identity
- [ ] Done when: given Joel's per-set setter click, the setter is tracked with appearance re-ID, and
  setter-ID accuracy per frame and per rally is reported on val; low-confidence frames are flagged.
  The baseline is recorded and the target is set in eval-protocol.

### M4 — Set detection (second touch by the setter)
- [ ] Done when: set-detection F1 ≥ 0.85 on the test split (eval-protocol). Second touches by other
  players are excluded; ambiguous ones are flagged for review.

### M5 — Destination and result
- [ ] Done when: destination accuracy ≥ 0.80 and result accuracy ≥ 0.75 (Punto/Sigue/Error) on matched sets,
  also reported split by near/far half. Role-based mismatches (middle slide at zone 2) are listed in the
  error analysis.

### M6 — Semi-automatic review export
- [ ] Done when: the pipeline exports a CSV that `analizar_colocadora.py` reads without changes (all values
  double-quoted, es-ES dates and times, `pase` and `calidad` empty, `video_id/frame_start/frame_end`
  appended), plus clips of flagged items for review.

### M7 — Set-quality estimation
- [ ] Done when: Spearman ρ ≥ 0.5 between predicted quality and Joel's labels on the test split. Before
  starting: the quadratic-weighted κ from Joel's 40-set re-label is reported; if κ < 0.6 the rubric is
  refined first. Blocker count, net distance, height and antenna distance are model features, not labels.

### M9 (conditional) — Rally segmentation for continuous recordings
- [ ] Only if future matches are recorded continuously. Done when: rallies are cut automatically with
  ≥ 0.90 recall vs labelled rally boundaries (±1 s), producing the same clip index as M3. Until then the
  pipeline just accepts a one-clip match.

### M8 (stretch, after M7) — Pass quality (`pase`)
- [ ] Done when: `pase` is estimated from setter displacement to the ball, with ±1 accuracy ≥ 0.85
  (4 classes) on the test split. Not a phase-1 target.
