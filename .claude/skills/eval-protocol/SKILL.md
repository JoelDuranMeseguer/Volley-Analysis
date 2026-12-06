---
name: eval-protocol
description: The fixed evaluation protocol for volleystats — which split, which metrics per component, matching rules, targets and noise band. Use whenever evaluating a model or pipeline, comparing runs, or claiming that something improved.
---
# Evaluation protocol

Always evaluate on the `test` split from `data/splits.yaml`. Use `val` for tuning; `test` only to
report. Same command every time:
`uv run python -m volleystats.eval --split test --out experiments/runs/<run-id>`

## Metrics per component
| Component | Metric | Match rule | Phase-1 target |
|---|---|---|---|
| Set detection | Precision, Recall, F1 | predicted set within ±8 frames of a labelled set | F1 ≥ 0.85 |
| Destination | Accuracy over matched sets | exact zone (`z4`/`c`/`z2`/`zag`/`seg`) | ≥ 0.80 |
| Setter identity | Accuracy per frame and per rally | setter track vs labelled setter | set after baseline |
| Result | Accuracy | Punto/Sigue/Error (`Falta` is review-only) | ≥ 0.75 |
| Set quality | Spearman ρ vs Joel's 0-3 label; ±1 accuracy | matched sets only | ρ ≥ 0.5, ±1 acc ≥ 0.80 |

Detection-level metrics (ball/player) are diagnostics, not targets: report mAP@0.5 and ball recall
per clip, but a run is judged on the event-level metrics above.

## Noise band
With < 300 labelled sets, differences smaller than **0.02 F1 / 2 accuracy points** are NO CHANGE.
Report bootstrap 95% CIs (1 000 resamples) for the primary metric. The `test` split is 2 matches
(match01 + match04): resample rallies (clips) pooled across both matches, and also report each match's
metric separately. Never resample frames.

## Rules
- Never tune thresholds on `test`.
- Never edit labels or splits to make a metric pass. If a label looks wrong, list it under
  "## Blocked" in docs/PLAN.md for Joel to check.
- Always save `metrics.json`, `errors.csv` (one row per miss/false positive) and the config used.
