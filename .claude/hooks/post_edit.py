#!/usr/bin/env python3
"""PostToolUse hook: format + lint every Python file Claude edits.

Formatting is applied silently. Remaining lint errors are sent back to Claude
(exit 2 → stderr is shown to Claude; the edit itself has already happened).
"""

import json
import subprocess
import sys

data = json.load(sys.stdin)
path = data.get("tool_input", {}).get("file_path", "")
if not path.endswith(".py"):
    sys.exit(0)

subprocess.run(["uv", "run", "ruff", "format", path], capture_output=True, check=False)
lint = subprocess.run(
    ["uv", "run", "ruff", "check", "--fix", path], capture_output=True, text=True, check=False
)
if lint.returncode != 0:
    print(f"ruff found problems in {path}:\n{lint.stdout}{lint.stderr}", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
