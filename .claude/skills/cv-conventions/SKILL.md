---
name: cv-conventions
description: Project conventions for volleystats — folder layout, data and label formats, court coordinates, naming of runs and models. Use whenever creating or moving files, reading or writing labels, or handling video frames and court coordinates.
---
# volleystats conventions

## Layout
```
src/volleystats/
  io/          video reading (frame iterator), label I/O — the only place that touches disk
  court/       court calibration: image pixels <-> court metres (homography)
  detect/      player + ball detection per frame
  track/       tracking across frames, ball trajectory smoothing
  actions/     touch detection and action classification (serve, reception, set, attack...)
  setter/      phase-1 logic: set events, destination, result, quality features
  eval/        metrics + `python -m volleystats.eval`
  cli.py
configs/       YAML configs, one per experiment family
data/raw/      videos (gitignored)
data/labels/   ground truth, written by Joel — read-only for Claude
experiments/   LOG.md + runs/<run-id>/
tests/fixtures/ tiny clips (< 5 s) and their labels for slow tests
```

## Units and coordinates
- Time: frame index (int). Convert to seconds only for display, via the video's real fps.
- Court: metres in the setter's half. Origin bottom-left (from the team's view, facing the net),
  x in [0, 9] left→right, y in [0, 9], net at y = 9, attack line at y = 6.
- Destination zones (match the mobile app): `z4` x<3 front row, `c` 3≤x<6 front row,
  `z2` x≥6 front row, `zag` y<6 (back-row attack), `seg` setter attacks/dumps on second touch.

## Label format (data/labels/<video-id>.csv)
Same columns as the mobile app export, plus video timing:
`video_id, frame_start, frame_end, set, accion, pase, destino, calidad, resultado`
- `pase`: Pase perfecto | Pase bueno | Pase malo | Sin pase
- `calidad`: 0-3 (0 = fault)
- `resultado`: Punto | Sigue | Error | Falta

## Naming
- Run id: `YYYYMMDD-<component>-<short-desc>`, e.g. `20261210-ball-yolov8s-640`.
- Weights: `models/<run-id>/best.pt` (gitignored); referenced by run id, never by path in code.

## Splits
Split by **match**, never by clip or frame — frames from the same match must not appear in both
train and test. Split file: `data/splits.yaml`, frozen once created.
