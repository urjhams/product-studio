#!/usr/bin/env python3
"""PostModelSwitch: queue the instruction audit when the model changes.

Answers: harness assumptions go stale as models improve, and nothing noticed that a hook or lens had stopped
earning its place (spec P1-22; Anthropic, "Scaling Managed Agents", 2026-04-08). Cannot block, removes nothing:
it only runs `studio.py audit-instructions`, which queues one brief and prints nothing for a pair it has seen.
"""
from __future__ import annotations

import subprocess
import sys

from _common import project_root, read_input


def main() -> None:
    data = read_input()
    old, new = str(data.get("from_model") or ""), str(data.get("to_model") or "")
    root = project_root(data)
    script = root / "scripts/studio/studio.py"
    if not (old and new and script.is_file()):
        return
    done = subprocess.run([sys.executable, str(script), "--dir", str(root), "audit-instructions", "--from", old, "--to", new],
                          capture_output=True, text=True)
    if done.stdout.strip():
        print(done.stdout.strip())


if __name__ == "__main__":
    main()
