#!/usr/bin/env python3
"""Refresh scripts/token_ratios.json: the characters per real token of each kind of text the budget counts (D-056).

  python3 scripts/calibrate_tokens.py            measure every file of the bundle and write the ratios
  python3 scripts/calibrate_tokens.py --check    measure, print, write nothing

No model call: each text is put in a CLAUDE.md, inside a fence (Claude Code drops HTML comments outside one), and
`claude -p /context` reports the tokens the host counts for that file. The same folder with an empty fence is subtracted.
A kind's ratio is its characters over its tokens, summed over every file of that kind, rounded down to two places so
the validator errs high. Needs the claude command on PATH and a login; costs no usage.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate_bundle  # noqa: E402

FENCE = "``````"


def measured(text: str, fence: bool = True) -> int:
    """The tokens /context reports for a CLAUDE.md that holds text, in a fence unless it is loaded as a CLAUDE.md is."""
    with tempfile.TemporaryDirectory() as temp:  # the system temp folder: a CLAUDE.md under some sandboxes is not read
        (Path(temp) / "CLAUDE.md").write_text(f"{FENCE}text\n{text}\n{FENCE}\n" if fence else text)
        subprocess.run(["git", "init", "-q", "."], cwd=temp, check=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        done = subprocess.run(["claude", "-p", "/context", "--setting-sources", "project", "--strict-mcp-config",
                               "--model", "claude-sonnet-5-5", "--no-session-persistence", "--tools", "Read"],
                              cwd=temp, env=env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    found = re.search(r"CLAUDE\.md \| (\d+) \|", done.stdout)
    if not found:
        raise RuntimeError(f"no CLAUDE.md row in /context: {done.stdout[-300:]} {done.stderr[-300:]}")
    return int(found.group(1))


def pieces(text: str, size: int = 1500) -> list[str]:
    """text in pieces under size characters, cut at line ends, a long line at spaces: /context rounds a file of 1,000
    tokens or more to "1k"."""
    found, piece = [], ""
    lines = [part for line in text.splitlines(keepends=True) for part in re.findall(rf".{{1,{size}}}(?:\s|$)|\S+", line, re.DOTALL)]
    for line in lines:
        if piece and len(piece) + len(line) > size:
            found.append(piece)
            piece = ""
        piece += line
    return found + [piece] if piece else found


def texts() -> dict[str, list[str]]:
    """Every text of each kind, as the validator counts it."""
    kinds = {kind: [path.read_text() for path in paths] for kind, paths in validate_bundle.kind_files().items()}
    studio = validate_bundle.load_studio()
    kinds["pin"] = [studio.render_pin(studio.new_project("budget", state, plan)) for state in validate_bundle.STATES
                    for plan in ("pro", "max")]
    kinds["card"] = [validate_bundle.session_card(studio)]
    kinds["listing"] = [validate_bundle.listing([])]
    return kinds


def main() -> int:
    kinds = texts()
    jobs = [(kind, piece) for kind, items in kinds.items() for text in items for piece in pieces(text)]
    # The pin is read as AGENTS.md is, without a fence: the host drops its HTML comment markers. The rest reaches the
    # model whole, through the Skill and Read tools or a hook. "x" is one token.
    base, plain = measured(""), measured("x", fence=False) - 1
    with ThreadPoolExecutor(8) as pool:
        counts = list(pool.map(lambda job: measured(job[1]) - base if job[0] != "pin" else measured(job[1], fence=False) - plain, jobs))
    ratios = {}
    for kind in kinds:
        chars = sum(len(text) for (k, text) in jobs if k == kind)
        real = sum(count for (k, _), count in zip(jobs, counts) if k == kind)
        ratios[kind] = math.floor(chars / real * 100) / 100
        print(f"{kind:<10} {len(kinds[kind]):>3} texts {chars:>7} characters {real:>6} tokens  {ratios[kind]}")
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.split()[0]
    if "--check" not in sys.argv:
        (ROOT / "scripts/token_ratios.json").write_text(json.dumps(
            {"claude_code": version, "model": "claude-sonnet-5-5", "method": "claude -p /context of a CLAUDE.md: the text in a fence minus an empty fence; the pin as it is, minus the file overhead",
             "ratios": ratios}, indent=2) + "\n")
        print("wrote scripts/token_ratios.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
