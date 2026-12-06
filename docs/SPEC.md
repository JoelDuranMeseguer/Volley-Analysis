# Spec — volleystats, phase 1 (setter only)

Status: agreed with Joel in the interview of 2026-12-06. Changes need Joel's decision.

## 1. Goal and non-goals
**Goal.** From match video, detect every set by *the* setter and output, in the mobile app's CSV format:
destination (`destino`), result (`resultado`) and a set-quality estimate (`calidad` 0-3), so Joel
reviews clips instead of tapping live.

**Non-goals (phase 1).**
- Other players' stats, serves, blocks, defences (the CSV `accion` is always `set`).
- `pase` (quality of the pass the setter received): exported empty `""`, filled by Joel in review.
  Stretch after M7: estimate it from setter displacement to the ball.
- `Falta` (ball-handling fault): never predicted. It comes only from Joel's review, together with `calidad = 0`.
- Real-time use. Scoreboard OCR. Tracking of the opposing team.

## 2. Input
- Camera: behind one end line, elevated. The 4 current matches were filmed **handheld** (small shake or
  occasional pans; the court is mostly in view); future matches will use a **tripod**. Teams switch
  sides every set.
- Video (measured on the 394 clips): **1024×576** (a few 640×368), ~30 fps (some clips 25-30), re-encoded by
  WhatsApp, so **no recording timestamp**: `creation_time` is stripped and file times are the copy time.
  Clips are 0.7-60 s (median ~11 s). Frame index is the canonical time. Ball detection at this resolution
  is harder than the original 1080p assumption.
- Recording unit: the 4 current matches are **~100 clips each (one clip per rally)**, ~400 clips in total,
  in `data/raw/matchNN/` with their original file names. Future matches may be recorded per rally or
  continuously (decision pending); the pipeline accepts both. A continuous recording is just a one-clip
  match that still needs rally segmentation (stretch M9). Frame indices are always relative to a clip:
  the canonical position is `(clip_id, frame)`.
- Clip index: `data/clips.csv` (one row per clip, from `ffprobe`: start time, duration, fps) and
  `data/matches.yaml` (per match: venue, date, split, camera mode, clip folder). Clip order inside a match
  is the numeric suffix of the file name (`WAnnnn`, WhatsApp send order). Set boundaries are proposed
  from time gaps only when clips carry a start time (future original files); for matches 1-4 Joel marks
  where each set starts in the labelling tool.
- Venues: 4 matches = 4 different venues. Lighting and backgrounds vary.
- Calibration: full court (both halves and net) calibrated **per clip** from clicked corners (the camera
  moved between rallies), then kept up to date per frame inside the clip (court-line or
  background-feature tracking) because the camera moves.
  Frames where the calibration is unreliable are flagged.
- Setter identity: Joel clicks the setter once at the start of each set (~5 clicks per match).
  Tracking and appearance re-ID (jersey colour or number embedding) recover her after occlusions,
  substitutions and timeouts. Her side of the net per set is derived from that click, and coordinates
  are mirrored into "setter's half" (net at y = 9) when she is on the far side.
  Identity is resolved **before** set detection. Low re-ID confidence or an ambiguous second touch
  goes to the review queue.

## 3. Output
CSV compatible with `analizar_colocadora.py` (pandas, `dtype=str`, extra columns ignored).
UTF-8, comma-separated, every value double-quoted, header row:

`partido,fecha,set,hora,accion,pase,destino,calidad,resultado` + appended `video_id,frame_start,frame_end`
(`video_id` = clip id, e.g. `match01/<original-name>`; `frame_start/frame_end` are frames inside that clip)

| Column | Rule |
|---|---|
| partido | free text, from config |
| fecha | dd/mm/yyyy |
| set | integer 1-5 |
| hora | HH:MM:SS wall-clock: clip start time (ffprobe) + frame offset / fps, local time zone from config; `""` when the clip has no start time (all of matches 1-4) |
| accion | `set` |
| pase | `""` |
| destino | Zona 4 / Central / Zona 2 / Zaguero / Segunda |
| calidad | integer 0-3; `""` in M6 export, estimated from M7 |
| resultado | Punto / Sigue / Error (never `Falta`; see non-goals) |

**Operational definitions** (setter's-half metres, origin bottom-left, net y = 9, attack line y = 6).
- **destino** = position of the next attacker of the setter's team at ball contact. Zaguero if she takes
  off behind the attack line (y < 6); otherwise Zona 4 if x < 3, Central if 3 ≤ x < 6, Zona 2 if x ≥ 6.
  Segunda = the setter herself sends the second ball over. If nobody attacks, fall back to the ball
  trajectory extrapolated to the attack zone and flag it low confidence.
  Known mismatch: Joel labels a middle's slide hit at zone 2 as Central (by role); the rule says Zona 2.
  Report these in the error analysis; do not force the rule.
- **resultado**: *Punto* = the attack after her set wins the rally directly (lands in, or out off the
  block, no further playable touch). *Error* = it loses the rally directly (out, net, blocked down on
  our side). *Sigue* = anything else (dug, covered, free ball back).
- **calidad** (judged from the hitter's perspective at contact; matches the app's "ataque libre / atacable /
  forzada"): 3 = full approach and swing, ball in ideal window (≈ 0.5-1.5 m off the net; outsides within
  ~1 m of the antenna), all shot options. 2 = attackable but the hitter must adjust (shortened approach,
  ball tight or > 1.5 m off, too inside, late). 1 = no real attack (tip, roll, free ball, bad position).
  0 = fault or unplayable. Number of blockers is **not** part of the label (logged as a model feature).
  Ball geometry (net distance, height, distance to antenna) are model features, not the label.

**Review workflow.** The pipeline exports the CSV plus clips of flagged items (low-confidence set,
identity, destination fallback, calibration). Joel corrects in the labelling tool (M0b), fills `calidad`
and `pase`, and sets `Falta` where applicable.

## 4. Hardware and runtime budget
- Training: cloud GPU (Colab free T4, rented when needed).
- Inference: Joel's laptop (MSI Modern 14, Intel i5/i7 12th gen U-series, Iris Xe, no NVIDIA), offline.
  Models exported to OpenVINO (CPU/iGPU).
- Budget: up to ~3× match duration (sum of clip durations) (overnight). Cheap stage first (rally segmentation), heavy ball and
  player detection only inside detected rallies.

## 5. Data
- 4 filmed matches (394 rally clips: 102 / 30 / 156 / 106), 4 venues (match01 unused, see splits), not yet labelled. Match 1 (30 clips, 6.9 min) is the
  small one and is excluded. Going forward ~1 match
  per week, labelled live with the mobile app (wall-clock timestamps aligned to the clips).
- **Alignment of app rows to clips (future matches only):** each app CSV row (`fecha` + `hora`) is assigned to the clip whose
  time interval contains it, or else to the latest clip that precedes it (the tap often comes after the
  rally ends). There is no per-video sync point. Rows that fall in a long gap or before the first clip
  are flagged for Joel. This depends on the clip start times from `ffprobe`; the phone clock and the
  camera clock must agree (open risk below).
- **Labelling tool (new M0b)**: minimal frame-accurate video labeller, same vocabulary and keyboard shortcuts
  as the app, exports the app CSV + `video_id`/`frame_start`/`frame_end`/`setter_x`/`setter_y` (her position at the set's start frame, clicked when marking `[`), can import an existing app CSV as a
  draft. It loads a match as a **list of clips** and jumps to the next clip with one key.
- Splits (by match, never by clip; frozen in `data/splits.yaml`): **test = match04 (S.A., 102 clips)**, **val = match03 (Mataró, 106 clips)**, **train = match02 (Sant Celoni, 156
  clips)**. match01 (Montgat, 30 clips) is **excluded**: the setter did not set there. All venues are distinct, so every split is a new venue.
  - Test and val matches are labelled by hand from scratch in the tool .
  - Train (match02): pre-labelled by the pipeline, corrected later.
  - Test and val labels are always fully human-reviewed.
- Models: mostly pretrained, light fine-tuning.
- Label reliability: Joel re-labels 40 test sets ≥ 1 week later without seeing the first labels;
  report quadratic-weighted Cohen's κ. If κ < 0.6, refine the calidad rubric before M7.
  The M7 target is capped by this self-agreement.

## 6. Success metrics
Defined in the `eval-protocol` skill. Event-level targets: set detection F1 ≥ 0.85; destination
accuracy ≥ 0.80; result accuracy ≥ 0.75 (Punto/Sigue/Error); calidad ρ ≥ 0.5 and ±1 accuracy ≥ 0.80;
setter-ID accuracy per frame and per rally on val/test (target set after the baseline).
All metrics are also reported split by setter on the near vs far half (far half is expected to be worse).

## 7. Risks and open questions
- **Camera motion** makes calibration the first risk: far-half accuracy and zone boundaries (3 m, 6 m)
  depend on it. Fallback if per-frame tracking is unreliable: a manual re-click inside the clip.
- **Ball detection at 1080p/30 fps**: ball is a few pixels at distance; motion blur; 30 fps means large
  displacement between frames. It may force a trajectory model instead of per-frame detection.
- **Small test set** (1 match, 102 clips) means wide confidence intervals;
  the noise band in eval-protocol applies. Train is a single match (156 clips), so expect weak fine-tuning.
- **Training data is small and venues all differ**; generalisation is measured honestly but may be poor.
- **Laptop budget**: 3× match duration on an Iris Xe is unverified; measure in M2.
- **Rubric subjectivity** limits M7 (see κ above).
- **Clock agreement:** alignment needs clip start times (ffprobe) and the app's `hora` to use the same clock
  (or a known per-match offset, stored in `data/matches.yaml`). To verify on the real clips.
- Open: record future matches per rally or continuously (decide after the first tripod matches).
- Open: setter-ID target value; set after the first baseline.
