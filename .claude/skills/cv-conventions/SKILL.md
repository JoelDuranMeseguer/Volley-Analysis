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
- Destination zones (names match the mobile app, Spanish): `Zona 4` x<3 front row, `Central` 3≤x<6
  front row, `Zona 2` x≥6 front row, `Zaguero` takes off behind the attack line (y<6), `Segunda` the
  setter sends the second ball over the net.

## Label format (data/labels/<video-id>.csv)
Mobile app CSV export schema plus video timing. UTF-8, comma-separated, every value double-quoted,
header row, empty fields are `""`:
`partido,fecha,set,hora,accion,pase,destino,calidad,resultado,video_id,frame_start,frame_end`
- `partido`: free text; `fecha`: dd/mm/yyyy; `set`: integer 1-5; `hora`: HH:MM:SS wall-clock of the tap
- `accion`: set | saque | bloqueo | defensa (phase 1 only produces `set`)
- `pase` (set only): Pase perfecto | Pase bueno | Pase malo | Sin pase (pipeline leaves it empty)
- `destino` (set only): Zona 4 | Central | Zona 2 | Zaguero | Segunda
- `calidad` (set only): 0-3 (0 = fault; empty in pipeline export until reviewed)
- `resultado`: set → Punto | Sigue | Error | Falta (Falta iff calidad=0, from review only);
  saque → ace | in | err; bloqueo → pt | toq | err; defensa → ok | mal | err
- `video_id`, `frame_start`, `frame_end`: appended columns; the app's analysis script ignores them.

## Naming
- Run id: `YYYYMMDD-<component>-<short-desc>`, e.g. `20261210-ball-yolov8s-640`.
- Weights: `models/<run-id>/best.pt` (gitignored); referenced by run id, never by path in code.

## Splits
Split by **match**, never by clip or frame — frames from the same match must not appear in both
train and test. Split file: `data/splits.yaml`, frozen once created.
