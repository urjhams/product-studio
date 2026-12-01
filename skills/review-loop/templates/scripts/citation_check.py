#!/usr/bin/env python3
"""Citation check: does every id that code cites exist in the registers? (spec P1-7)

  citation_check.py [--root <dir>]

An id written in parentheses (D, A, BH or Q, a dash, then digits) in a tracked file must resolve to a
`## <id>` heading in docs/agent/DECISIONS.md (D- and A-), BEHAVIORS.md (BH-) or OPEN_QUESTIONS.md (Q-). Markdown
files are not scanned: they are prose and the registers themselves. Exit 0 when all resolve or when
`profile.gates.citations` is `off`; exit 1 and name each file, id and fix otherwise. Standard library only.
verify_on_stop.py and land.py run it when the profile says `all` (production).

Answers: code that cites a decision which was never logged, or a typo in its number, reads as a reason and is not one
(Diaphana: boundary_check.py fails on an id that does not resolve).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty

CITED = re.compile(r"\(((?:D|A|BH|Q)-\d{3,})\)")
REGISTERS = {"D": "DECISIONS.md", "A": "DECISIONS.md", "BH": "BEHAVIORS.md", "Q": "OPEN_QUESTIONS.md"}
REGISTER_DIR = Path("docs/agent")


def known_ids(root: Path) -> set[str]:
    """Every id with a `## <id>` heading in the three registers."""
    found: set[str] = set()
    for name in sorted(set(REGISTERS.values())):
        try:
            found.update(re.findall(r"^## ((?:D|A|BH|Q)-\d+)\b", (root / REGISTER_DIR / name).read_text(), re.MULTILINE))
        except OSError:
            pass
    return found


def unresolved(files: dict[str, str], known: set[str]) -> list[tuple[str, str]]:
    """(file, id) for each cited id that is not in `known`, in file order, once per file."""
    missing = []
    for name, text in files.items():
        for cited in dict.fromkeys(CITED.findall(text)):
            if cited not in known:
                missing.append((name, cited))
    return missing


def message(name: str, cited: str) -> str:
    register = REGISTERS[cited.split("-")[0]]
    fix = ("run `python3 scripts/studio/studio.py decide ...` to log it, or fix the id"
           if register == "DECISIONS.md" else f"add it to docs/agent/{register}, or fix the id")
    return f"{name}: {cited} is not in docs/agent/{register}. {fix}."


def tracked_text(root: Path) -> dict[str, str]:
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, text=True).stdout
    files = {}
    for name in filter(None, listed.split("\0")):
        if name.endswith(".md"):
            continue
        try:
            files[name] = (root / name).read_text()
        except (OSError, UnicodeDecodeError):  # a binary file, or one deleted from the tree but still listed
            pass
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=".")
    root = Path(parser.parse_args().root).resolve()
    try:
        mode = json.loads((root / ".product-studio/project.json").read_text())["profile"]["gates"]["citations"]
    except (OSError, ValueError, KeyError, TypeError):
        mode = "off"
    if mode != "all":
        return 0
    missing = unresolved(tracked_text(root), known_ids(root))
    for name, cited in missing:
        print(message(name, cited), file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
