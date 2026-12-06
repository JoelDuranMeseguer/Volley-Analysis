---
name: experiment-log
description: How to record an experiment in experiments/LOG.md so work can resume across sessions without context. Use after every evaluation run, and read the log before starting any new modelling work.
---
# Experiment log

`experiments/LOG.md` is append-only and newest-first. It is the project's memory: a new session
must be able to read it and know what was tried, what worked and what to try next.

## Entry template
```markdown
## <run-id> — <one-line what changed>
- **Milestone:** M<n> · **Verdict:** IMPROVED | NO CHANGE | REGRESSED
- **Change:** what differs from the parent run (config diff, data, code) — 1-3 lines
- **Parent run:** <run-id or "baseline">
- **Primary metric:** <name> <value> (95% CI <lo>-<hi>) vs best <value>
- **Other metrics:** compact table or inline list
- **Worst errors:** 1-2 lines on the dominant failure pattern
- **Next:** the single most promising next step, and why
```

## Rules
- Write the entry even when the run failed or regressed — negative results prevent repeats.
- Keep each entry under 15 lines; details live in experiments/runs/<run-id>/.
- Keep a "## Current best" block at the top of the file, updated whenever a run IMPROVES.
- Before proposing a new experiment, grep the log for it; do not repeat a tried idea without saying
  what is different this time.
