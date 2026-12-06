#!/usr/bin/env python3
"""Stop hook: Claude cannot end its turn while lint, types or fast tests fail.

Exit 2 → Claude keeps working with the failure output as feedback.
Claude Code caps consecutive Stop-hook continuations (8 by default), so a
condition that can never pass will not loop forever.
"""

import json
import subprocess
import sys

data = json.load(sys.stdin)

# Only gate turns that touched code: skip if the working tree has no Python changes.
changed = subprocess.run(
    ["git", "status", "--porcelain", "--", "*.py", "pyproject.toml"],
    capture_output=True,
    text=True,
    check=False,
).stdout.strip()
if not changed:
    sys.exit(0)

CHECKS = [
    ("ruff", ["uv", "run", "ruff", "check", "."]),
    ("mypy", ["uv", "run", "mypy", "src"]),
    ("pytest", ["uv", "run", "pytest", "-q", "-x", "-m", "not slow"]),
]

failures = []
for name, cmd in CHECKS:
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    # pytest exit code 5 = no tests collected (early in the project) → not a failure
    if r.returncode != 0 and not (name == "pytest" and r.returncode == 5):
        tail = (r.stdout + r.stderr)[-3000:]
        failures.append(f"## {name} failed\n{tail}")

if failures:
    attempt = " (already retried after a previous block)" if data.get("stop_hook_active") else ""
    print(
        "Quality gate failed" + attempt + ". Fix the root cause, do not silence checks "
        "(no blanket `# type: ignore`, `noqa` or skipped tests).\n\n" + "\n\n".join(failures),
        file=sys.stderr,
    )
    sys.exit(2)
sys.exit(0)
