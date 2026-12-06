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
- Camera: behind one end line, elevated, **handheld or panning** (small shake or occasional pans; the
  court is mostly in view). Some matches may be on a tripod. Teams switch sides every set.
- Video: 1080p, 30 fps (variable frame rate possible; frame index is the canonical time).
- Venues: 4 matches = 4 different venues. Lighting and backgrounds vary.
- Calibration: full court (both halves and net) calibrated once per video from clicked corners, then
  kept up to date per frame (court-line or background-feature tracking) because the camera moves.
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

| Column | Rule |
|---|---|
| partido | free text, from config |
| fecha | dd/mm/yyyy |
| set | integer 1-5 |
| hora | HH:MM:SS wall-clock; match start time plus frame offset |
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
- Budget: up to ~3× match duration (overnight). Cheap stage first (rally segmentation), heavy ball and
  player detection only inside detected rallies.

## 5. Data
- 4 filmed matches (350+ rallies), 4 venues, not yet labelled. Going forward ~1 match per week,
  labelled live with the mobile app (wall-clock timestamps aligned to video).
- **Labelling tool (new M0b)**: minimal frame-accurate video labeller, same vocabulary and keyboard shortcuts
  as the app, exports the app CSV + `frame_start`/`frame_end`, can import an existing app CSV as a draft.
- Splits (by match, frozen in `data/splits.yaml`): match 1 = **test**, match 2 = **val**, matches 3-4 = train.
  Test is the match from the least-seen venue (all venues are distinct, so every split is a new venue).
  - Match 1 has only rough live labels: import as draft and correct fully in the tool.
  - Match 2: hand-labelled. Matches 3-4: pre-labelled by the pipeline, corrected later.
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
  depend on it. Fallback if per-frame tracking is unreliable: per-rally re-calibration with a manual click.
- **Ball detection at 1080p/30 fps**: ball is a few pixels at distance; motion blur; 30 fps means large
  displacement between frames. It may force a trajectory model instead of per-frame detection.
- **One test match** (≈ 90 sets?) means wide confidence intervals; the noise band in eval-protocol applies.
- **Training data is small and venues all differ**; generalisation is measured honestly but may be poor.
- **Laptop budget**: 3× match duration on an Iris Xe is unverified; measure in M2.
- **Rubric subjectivity** limits M7 (see κ above).
- Open: ground-truth source of `hora` alignment (wall-clock offset per video: where Joel records it).
- Open: setter-ID target value; set after the first baseline.
- Open: camera-mode note: the interview gave conflicting answers (tripod vs handheld). The spec assumes
  handheld/pan as the worst case; confirm per match in `data/` metadata.
