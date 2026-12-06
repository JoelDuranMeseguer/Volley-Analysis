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
data/raw/      matchNN/ — one folder per match, ~100 rally clips each, original file names (gitignored)
data/matches.yaml  per match: venue, date, split, camera mode, clock offset, confirmed sets (versioned)
data/clips.csv     clip index from ffprobe: clip_id, match, path, start_time, duration_s, fps, n_frames, set (versioned)
data/labels/   ground truth, written by Joel — read-only for Claude
experiments/   LOG.md + runs/<run-id>/
tests/fixtures/ tiny clips (< 5 s) and their labels for slow tests
```

## Units and coordinates
- Time: frame index (int) inside a clip; the canonical position is `(clip_id, frame)`. `clip_id` =
  `matchNN/<original-file-stem>`. Wall-clock (`fecha` + `hora`) is only used to align app CSV rows to
  clips: a row belongs to the clip whose interval contains it, else the latest clip that precedes it.
  Convert to seconds only for display, via the clip's real fps. Calibration is per clip; the setter's
  side is per set and propagates across its clips. A continuous recording is a one-clip match.
- Court: metres in the setter's half. Origin bottom-left (from the team's view, facing the net),
  x in [0, 9] left→right, y in [0, 9], net at y = 9, attack line at y = 6.
- Destination zones (names match the mobile app, Spanish): `Zona 4` x<3 front row, `Central` 3≤x<6
  front row, `Zona 2` x≥6 front row, `Zaguero` takes off behind the attack line (y<6), `Segunda` the
  setter sends the second ball over the net.

## Label format (data/labels/<match>.csv + <match>.sets.yaml)
Written by the labelling tool (`python -m volleystats.cli label --match match01`) on Joel's action.
`<match>.sets.yaml` is the sidecar: set starts (first clip of each set), setter marks per set
(any number, any clip/frame: clip, frame, x, y in video pixels, near/far half), the clips reviewed with
no set by her (`no_set_clips`, key `p`) and the resume cursor. `hora` is `""` when a clip
has no start time (never invented). Check with `python -m volleystats.cli check-labels --match match01`.
Mobile app CSV export schema plus video timing. UTF-8, comma-separated, every value double-quoted,
header row, empty fields are `""`:
`partido,fecha,set,hora,accion,pase,destino,calidad,resultado,video_id,frame_start,frame_end,setter_x,setter_y`
- `partido`: free text; `fecha`: dd/mm/yyyy; `set`: integer 1-5; `hora`: HH:MM:SS wall-clock of the tap
- `accion`: set | saque | bloqueo | defensa (phase 1 only produces `set`)
- `pase` (set only): Pase perfecto | Pase bueno | Pase malo | Sin pase (pipeline leaves it empty)
- `destino` (set only): Zona 4 | Central | Zona 2 | Zaguero | Segunda
- `calidad` (set only): 0-3 (0 = fault; empty in pipeline export until reviewed)
- `resultado`: set → Punto | Sigue | Error | Falta (Falta iff calidad=0, from review only);
  saque → ace | in | err; bloqueo → pt | toq | err; defensa → ok | mal | err
- `video_id` (= clip_id), `frame_start`, `frame_end` (inside that clip), `setter_x`, `setter_y` (where she stands at `frame_start`, original video pixels; `""` = not marked): appended columns; the app's analysis script ignores them.

## Naming
- Run id: `YYYYMMDD-<component>-<short-desc>`, e.g. `20261210-ball-yolov8s-640`.
- Weights: `models/<run-id>/best.pt` (gitignored); referenced by run id, never by path in code.

## Splits
Split by **match**, never by clip or frame — frames from the same match must not appear in both
train and test. Split file: `data/splits.yaml` (test = match04, val = match03, train = match02; match01 excluded), frozen.
