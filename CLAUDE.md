# volleystats

Computer-vision system that extracts volleyball stats from match video. Phase 1 scope: a single
player (the setter) — detect each set, its destination, its result, and estimate set quality (0-3).
Spec: @docs/SPEC.md · Plan and milestones: @docs/PLAN.md · Experiment history: @experiments/LOG.md

## Commands (always through uv)
- Install: `uv sync`
- Fast check (what the Stop hook runs): `uv run ruff check . && uv run mypy src && uv run pytest -q -m "not slow"`
- Full tests: `uv run pytest -q`
- Evaluate a model: `uv run python -m volleystats.eval --split test --out experiments/runs/<run-id>`

## Workflow (IMPORTANT)
1. Work on ONE milestone of docs/PLAN.md at a time. Read its "Done when" criterion before starting.
2. Non-trivial change → use the `architect` subagent to plan first. Write the plan into the milestone.
3. Tests first: use `test-writer` for new behaviour, then implement until they pass.
4. Before marking a milestone done: run the `reviewer` subagent on the diff and fix correctness findings only.
5. Any model change → `ml-evaluator` subagent compares against the best previous run. Never claim an
   improvement without the metric table.
6. Tick the milestone in docs/PLAN.md, add an entry to experiments/LOG.md, commit (conventional commits).
7. If blocked by something only Joel can provide (labels, video, a decision), write it under
   "## Blocked" in docs/PLAN.md and move to the next unblocked milestone instead of guessing.

## Code rules
- Python 3.12, full type hints, `mypy --strict` clean. No `Any` without a comment saying why.
- Pure functions in `src/volleystats/`; I/O and CLI only at the edges (`cli.py`, `io/`).
- Config via pydantic models + YAML in `configs/`; no magic numbers in code.
- Every module has unit tests; anything touching video or models gets a `@pytest.mark.slow` test
  on the tiny fixture clip in `tests/fixtures/`.
- Never edit files in `data/labels/` — they are ground truth written by Joel.
- Never commit videos, weights or anything under `data/raw/` (gitignored).

## Gotchas
- Court coordinates are metres in the setter's half: origin bottom-left, net at y=9.
- Frame indices, not timestamps, are the canonical time unit (videos may have variable frame rate).
- When compacting, preserve: current milestone, files modified, last eval metrics.
