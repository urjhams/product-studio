#!/usr/bin/env python3
"""Check the team plan in .product-studio/team.json before a lane starts.

  team_check.py             check the plan; exit 1 and list every problem
  team_check.py --fan-out   also exit 1 while the spike has not passed

A plan passes when: every lane has an owner and owned paths; no two lanes own the same
files; each owned path is one exact file or a whole directory (dir/**), so ownership is
decided by reading, not by running; each lane's mechanism is one the plan profile allows;
a design-polish lane starts at hour 0, or the plan says why there is no UI; the spike is
named with a pass rule and at most two lanes; the time allocation adds up to 100; spine_paths,
when present, is a list of globs (they add to the profile's spine paths, spec P0-2).
Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TEAM, PROJECT, TEAM_DOC = ".product-studio/team.json", ".product-studio/project.json", "docs/agent/TEAM.md"
MECHANISMS = ("inline", "subagent", "agent-team", "workflow", "session", "person")
SPIKE_STATES = ("pending", "passed", "failed")


def read(path: Path) -> dict:
    try:
        loaded = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def owned(pattern: str) -> tuple[str, bool] | None:
    """(prefix, is_directory) for dir/** or an exact file. None for any other glob."""
    text = pattern.strip().removeprefix("./").lower()
    if text.endswith("/") and not text.endswith("/**"):
        return None  # App/Views/ reads as one file, so it would never be seen to overlap App/Views/Home.swift
    if text.endswith("/**"):
        text, directory = text[:-3], True
    else:
        directory = False
    if not text or re.search(r"[*?\[\]]", text):
        return None
    return text.rstrip("/"), directory


def overlap(first: tuple[str, bool], second: tuple[str, bool]) -> bool:
    (a, a_dir), (b, b_dir) = first, second
    if a == b:
        return True
    return (a_dir and b.startswith(a + "/")) or (b_dir and a.startswith(b + "/"))


def doc_lanes(text: str) -> set[str] | None:
    """Lane names in the Lanes table of TEAM.md. None when the table is still the template."""
    section = re.search(r"^## Lanes\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not section:
        return None
    rows = [line for line in section.group(1).splitlines() if line.startswith("|")][2:]
    names = {row.split("|")[1].strip().strip("`").lower() for row in rows}
    names = {name for name in names if name and not name.startswith("<")}
    return names or None


def check(root: Path) -> tuple[list[str], dict]:
    team = read(root / TEAM)
    if not team:
        return [f"no readable {TEAM}: write the lanes there first"], {}
    problems: list[str] = []
    capabilities = read(root / PROJECT).get("capabilities", {})
    budget = capabilities.get("budget", {}) if isinstance(capabilities, dict) else None
    if not isinstance(budget, dict):
        problems.append(f"{PROJECT}: capabilities and capabilities.budget must be objects")
        budget = {}
    raw = team.get("lanes", [])
    if not isinstance(raw, list) or not all(isinstance(lane, dict) for lane in raw):
        problems.append(f"{TEAM}: lanes must be a list of objects, one per lane")
        raw = raw if isinstance(raw, list) else []
    lanes = [lane for lane in raw if isinstance(lane, dict)]
    if not lanes:
        problems.append("no lanes")
    names: list[str] = []
    claims: list[tuple[str, str, tuple[str, bool]]] = []
    for lane in lanes:
        name = str(lane.get("name") or "").strip()
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            problems.append(f"lane name {name!r}: use lower-case letters, digits and hyphens")
            continue
        if name in names:
            problems.append(f"lane {name} is listed twice")
        names.append(name)
        if not str(lane.get("owner") or "").strip():
            problems.append(f"lane {name} has no owner (a person's name, or agent)")
        mechanism = lane.get("mechanism")
        if mechanism not in MECHANISMS:
            problems.append(f"lane {name}: mechanism must be one of {', '.join(MECHANISMS)}")
        elif mechanism == "workflow" and budget.get("workflows") != "allowed" and not lane.get("approved"):
            problems.append(f"lane {name}: a workflow on this plan profile needs the builder's approval; "
                            "record it with studio.py decide and put the id in the lane's `approved` field")
        elif mechanism == "agent-team" and budget.get("agent_teams", "no") == "no":
            problems.append(f"lane {name}: agent teams are outside this plan profile; use subagents in small batches")
        paths = lane.get("paths") or []
        if not isinstance(paths, list) or not all(isinstance(pattern, str) for pattern in paths):
            problems.append(f"lane {name}: paths must be a list of text values")
            paths = []
        elif not paths:
            problems.append(f"lane {name} owns no paths")
        for pattern in paths:
            parsed = owned(str(pattern))
            if parsed is None:
                problems.append(f"lane {name}: {pattern!r} must be one exact file or a whole directory (dir/**)")
            else:
                claims.append((name, str(pattern), parsed))
    for index, (lane_a, text_a, claim_a) in enumerate(claims):
        for lane_b, text_b, claim_b in claims[index + 1:]:
            if lane_a != lane_b and overlap(claim_a, claim_b):
                problems.append(f"lanes {lane_a} and {lane_b} own the same files: {text_a} and {text_b}")
    polish = [lane for lane in lanes if lane.get("agent") == "design-polish"]
    if not polish and not str(team.get("no_ui_reason") or "").strip():
        problems.append("no design-polish lane: add one that starts at hour 0, or set no_ui_reason")
    for lane in polish:
        if lane.get("starts_at_hour") != 0:
            problems.append(f"lane {lane.get('name')}: design-polish starts at hour 0, not at the end")
    spike = team.get("spike") if isinstance(team.get("spike"), dict) else {}
    if not str(spike.get("what") or "").strip() or not str(spike.get("pass_rule") or "").strip():
        problems.append("the spike needs `what` and a `pass_rule` written before it runs")
    if spike.get("status") not in SPIKE_STATES:
        problems.append(f"spike.status must be one of {', '.join(SPIKE_STATES)}")
    spike_lanes = spike.get("lanes") or []
    if not isinstance(spike_lanes, list) or not 1 <= len(spike_lanes) <= 2 or any(name not in names for name in spike_lanes):
        problems.append("the spike runs in one or two of the lanes above: list them in spike.lanes")
    time = team.get("time") if isinstance(team.get("time"), dict) else {}
    try:
        shares = [float(time[key]) for key in ("build", "eval", "demo")]
        if abs(sum(shares) - 100) > 0.01 or float(time["hours"]) <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        problems.append("time needs hours above 0 and build, eval and demo shares that add up to 100")
    spine = team.get("spine_paths", [])
    if not isinstance(spine, list) or not all(isinstance(pattern, str) and pattern.strip() for pattern in spine):
        problems.append("spine_paths must be a list of globs, such as \"db/**\"")
    try:
        listed = doc_lanes((root / TEAM_DOC).read_text())
    except OSError:
        listed = None
    if listed is not None and listed != set(names):
        problems.append(f"{TEAM_DOC} lists lanes {sorted(listed)}, the plan has {sorted(names)}")
    return problems, team


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    fan_out = "--fan-out" in args
    unknown = [arg for arg in args if arg != "--fan-out"]
    if unknown:
        print(__doc__)
        return 2
    problems, team = check(Path.cwd())
    for problem in problems:
        print(f"team plan: {problem}", file=sys.stderr)
    if problems:
        return 1
    status = team["spike"]["status"]
    if fan_out and status != "passed":
        print(f"team plan: the spike is {status}. Until it passes, only the spike lanes "
              f"({', '.join(team['spike']['lanes'])}) and design-polish run.", file=sys.stderr)
        return 1
    print(f"team plan ok: {len(team['lanes'])} lanes, spike {status}"
          + ("" if status == "passed" else " (fan out only after it passes)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
