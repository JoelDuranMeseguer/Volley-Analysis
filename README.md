# volleystats

Volleyball stats from match video. Phase 1: the setter — set detection, destination, result and
set quality, exported in the same CSV format as the mobile stats app.

## Setup
```bash
uv sync
claude            # inside this folder
```
Recommended plugins (run inside Claude Code):
```
/plugin marketplace add obra/superpowers-marketplace
/plugin marketplace add anthropics/skills
```
Then `/plugin` to install superpowers and skill-creator, plus a Python code-intelligence plugin.

## How the agent workflow is wired
| Piece | File | What it guarantees |
|---|---|---|
| Project rules | `CLAUDE.md` | Workflow, code rules, commands |
| Plan | `docs/PLAN.md` | Milestones with a verifiable "Done when" |
| Memory across sessions | `experiments/LOG.md` | What was tried, what worked, what's next |
| Format + lint on every edit | `.claude/hooks/post_edit.py` | ruff on each edited `.py` |
| Quality gate | `.claude/hooks/stop_gate.py` | Turn can't end with failing ruff / mypy / fast tests |
| Planning | `.claude/agents/architect.md` | Plan before code (Opus, read-only) |
| Tests first | `.claude/agents/test-writer.md` | Tests written before implementation |
| Review | `.claude/agents/reviewer.md` | Fresh-context review, correctness only |
| ML evaluation | `.claude/agents/ml-evaluator.md` | Same protocol every run, compared to best |
| Knowledge | `.claude/skills/*` | Conventions, eval protocol, log format |

## First session
1. Run the interview prompt in `docs/SPEC.md`.
2. `/clear`, then: *"Work through docs/PLAN.md from M0, following CLAUDE.md."*

## Long unattended runs
```bash
claude --permission-mode auto
# then: /goal M2 in docs/PLAN.md is ticked and its "Done when" criterion is met
```
One milestone per session or git worktree. Check `docs/PLAN.md` → "Blocked" when you come back.
