#!/usr/bin/env python3
"""Check the team plan in .product-studio/team.json before a lane starts.

  team_check.py             check the plan; exit 1 and list every problem
  team_check.py --fan-out   also exit 1 while the spike has not passed

A plan passes when: every lane has an owner and owned paths; no two lanes own the same
files; each owned path is one exact file or a whole directory (dir/**), so ownership is
decided by reading, not by running; each lane's mechanism is one the plan profile allows;
the spike is named with a pass rule and at most two lanes; the time allocation adds up to 100; spine_paths,
when present, is a list of globs (they add to the profile's spine paths, spec P0-2);
each slice (spec P1-8) is one behaviour with a check, 10 to 40 minutes long, owned by a lane, at most 10 under
one feature, with one active slice per builder agent.
  Outside an event, a task row in docs/agent/FACTORY.md with an empty answer fails ("not wired", spec P1-17).
  It warns, and still passes, when product files have no owner or every dated checkpoint has passed (D-100).
  Each invariant in docs/agent/CONTRACTS.md names its test, and has a planted bug (D-105): a warning, a failure in production.
  team_check.py --invariants       check only that, for CI
  team_check.py --stacked lane=n   also fail a lane that already holds 5 stacked pull requests (the count is
                                   passed in, never fetched)
Standard library only.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

TEAM, PROJECT, TEAM_DOC = ".product-studio/team.json", ".product-studio/project.json", "docs/agent/TEAM.md"
FACTORY_DOC = "docs/agent/FACTORY.md"
CONTRACTS, MUTANTS = "docs/agent/CONTRACTS.md", "docs/agent/mutants.json"
FACTORY_TASKS = ("implement", "review", "triage", "retro", "lesson")
FACTORY_QUESTIONS = ("trigger", "reads and writes", "triggers next", "builder re-enters", "stops two runs doing the same work")
MECHANISMS = ("inline", "subagent", "workflow", "session", "person")
SPIKE_STATES = ("pending", "passed", "failed")
SLICE_MIN, SLICE_MAX, SLICES_PER_FEATURE, STACK_CAP = 10, 40, 10, 5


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


def factory_problems(text: str) -> list[str]:
    """Answers: a task nobody wired runs twice, or waits for a person (spec 4.8). Each task row of FACTORY.md needs all five answers."""
    section = re.search(r"^## Tasks\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    rows = [line for line in section.group(1).splitlines() if line.startswith("|")][2:] if section else []
    problems: list[str] = []
    seen: set[str] = set()
    for row in rows:
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        task = cells[0].strip("`").lower()
        seen.add(task)
        for question, answer in zip(FACTORY_QUESTIONS, cells[1:] + [""] * len(FACTORY_QUESTIONS)):
            if not answer or answer.startswith("<"):
                problems.append(f"{FACTORY_DOC}: task {task} is not wired: no answer to \"{question}\"")
    for task in FACTORY_TASKS:
        if task not in seen:
            problems.append(f"{FACTORY_DOC}: task {task} has no row")
    return problems


def check_slices(team: dict, lanes: list[dict], stacked: dict[str, int]) -> list[str]:
    """The slicing and WIP rules of spec 4.2. Answers: slices with no check, slices too big to review, and two
    agents' work piling up on one builder or one lane."""
    raw = team.get("slices", [])
    if not isinstance(raw, list) or not all(isinstance(item, dict) for item in raw):
        return [f"{TEAM}: slices must be a list of objects, one per slice"]
    problems: list[str] = []
    lane_agent = {str(lane.get("name")): str(lane.get("agent") or lane.get("name")) for lane in lanes}
    ids = [str(item.get("id") or "").strip() for item in raw]
    seen: set[str] = set()
    per_feature: dict[str, int] = {}
    active: dict[str, list[str]] = {}
    for item, sid in zip(raw, ids):
        if not sid:
            problems.append("a slice has no id")
        elif sid in seen:
            problems.append(f"slice {sid} is listed twice")
        seen.add(sid)
        if not str(item.get("behaviour") or "").strip():
            problems.append(f"slice {sid}: write the behaviour in one sentence")
        if not str(item.get("check") or "").strip():
            problems.append(f"slice {sid} has no check")
        minutes = item.get("est_min")
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not SLICE_MIN <= minutes <= SLICE_MAX:
            problems.append(f"slice {sid}: est_min must be {SLICE_MIN} to {SLICE_MAX} minutes of agent time, split a bigger slice")
        owner = str(item.get("owner") or "")
        if owner not in lane_agent:
            problems.append(f"slice {sid}: owner {owner!r} is not a lane")
        deps = item.get("depends_on") or []
        if not isinstance(deps, list) or any(dep not in ids for dep in deps):
            problems.append(f"slice {sid}: depends_on must list ids of other slices")
        feature = str(item.get("feature") or "")
        per_feature[feature] = per_feature.get(feature, 0) + 1
        if item.get("status") == "active" and owner in lane_agent:
            active.setdefault(lane_agent[owner], []).append(sid)
    for feature, count in per_feature.items():
        if count > SLICES_PER_FEATURE:
            problems.append(f"feature {feature or '(none)'} has {count} slices, the most is {SLICES_PER_FEATURE}: it is two features")
    for agent, sids in active.items():
        if len(sids) > 1:
            problems.append(f"builder agent {agent} has {len(sids)} active slices ({', '.join(sids)}): one at a time")
    for lane, count in stacked.items():
        if lane not in lane_agent:
            problems.append(f"--stacked names {lane!r}, which is no lane")
        elif count >= STACK_CAP:
            problems.append(f"lane {lane} has {count} stacked pull requests, the cap is {STACK_CAP}: stop and report to the lead")
    return problems


def slice_warnings(team: dict) -> list[str]:
    """The riskiest unknown goes first. A warning, because a plan can have no unknown left."""
    raw = [item for item in team.get("slices", []) if isinstance(item, dict)] if isinstance(team.get("slices"), list) else []
    if raw and not raw[0].get("riskiest") and any(item.get("riskiest") for item in raw):
        return [f"the first slice is {raw[0].get('id')}, not the one marked riskiest: the riskiest unknown goes first"]
    return []


def stale_warnings(root: Path, team: dict) -> list[str]:
    """A plan the work has outgrown (D-100): product files no lane owns, and checkpoints that lie in the past. Warnings,
    because a finished phase is no fault. Answers: a builder's web project ran for days on a plan whose checkpoints had all
    passed, with new folders that no lane owned."""
    warnings: list[str] = []
    claims = [owned(str(path)) for lane in team.get("lanes") or [] if isinstance(lane, dict) for path in lane.get("paths") or []]
    claims = [claim for claim in claims if claim]
    git = lambda *args: subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True).stdout  # noqa: E731
    loose: dict[str, int] = {}
    for path in filter(None, git("ls-files", "-z").split("\0")):
        # Product code lives in a folder; the root's settings, documents and the loop's own files belong to the lead.
        if "/" not in path or path.startswith((".", "docs/", "scripts/studio/")) or path.lower().endswith((".md", ".mdx", ".txt")):
            continue
        if not any(overlap((path.lower(), False), claim) for claim in claims):
            folder = "/".join(path.split("/")[:-1][:2]) + "/"
            loose[folder] = loose.get(folder, 0) + 1
    if loose:
        most = sorted(loose, key=lambda name: (-loose[name], name))
        warnings.append(f"{sum(loose.values())} product file(s) have no owner: " + ", ".join(f"{name} ({loose[name]})" for name in most[:5])
                        + (" and more" if len(most) > 5 else "") + ". Give each folder to a lane")
    try:
        section = re.search(r"^## Checkpoints\n(.*?)(?=^## |\Z)", (root / TEAM_DOC).read_text(), re.MULTILINE | re.DOTALL)
    except OSError:
        section = None
    rows = [line.split("|")[1].strip() for line in section.group(1).splitlines() if line.startswith("|")][2:] if section else []
    days = [re.search(r"\b(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?", row) for row in rows if row and not row.startswith("<")]
    if days and all(days):  # a clock time with no date says nothing about the day
        last = max(f"{day[1]} {day[2] or '23:59'}" for day in days)
        if last < dt.datetime.now().strftime("%Y-%m-%d %H:%M"):
            warnings.append(f"every checkpoint has passed, the last at {last}: plan the next phase, or close the lanes")
    return warnings


def invariant_gaps(root: Path) -> list[str]:
    """Each invariant of CONTRACTS.md that no test checks, or whose test no planted bug has tried. Answers: a sentence such as
    "the total is never negative" that everybody read and nothing ran. A name in the text is not enough: a tracked file
    outside the documents must hold it."""
    try:
        text = re.sub(r"<!--.*?-->", "", (root / CONTRACTS).read_text(), flags=re.DOTALL)
    except OSError:
        return []
    try:
        data = json.loads((root / MUTANTS).read_text())
        planted = {item.get("invariant") for item in (data["mutants"] if isinstance(data, dict) else data) if str(item.get("test") or "").strip()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        planted = set()
    gaps, section, inside, seen = [], "", False, set()
    lines: list[str] = []
    for line in text.splitlines():  # a bullet that goes on in the next line is one bullet
        if lines and re.match(r"\s+[^\s*-]", line) and re.match(r"\s+[-*] |- Invariants:", lines[-1]):
            lines[-1] += " " + line.strip()
        else:
            lines.append(line)
    for line in lines:
        if line.startswith("## "):
            section, inside = line[3:].strip(), False
        head = re.match(r"- Invariants:(.*)", line)
        if head:
            inside, item = True, head[1].strip()
        elif inside and re.match(r"\s+[-*] ", line):
            item = line.strip()[2:].strip()
        else:
            inside = inside and (not line.strip() or line[:1].isspace())
            continue
        if not item or item.startswith("<") or re.match(r"INV-\d{3}: <", item) or item.lower().rstrip(".") == "none":
            continue
        found = re.match(r"(INV-\d{3})\b", item)
        if not found:
            gaps.append(f"{CONTRACTS}, {section}: \"{item[:80]}\" has no INV- id, so no test is named for it")
            continue
        name = re.search(r"Test: `([^`<>]+)`", item)
        if found[1] in seen:
            gaps.append(f"{found[1]} is used twice in {CONTRACTS}")
        elif not name:
            gaps.append(f"{found[1]} ({section}) names no test: add Test: `<its name>`")
        elif subprocess.run(["git", "-C", str(root), "grep", "-qF", "-e", name[1], "--", ".", ":!docs", ":!*.md"], capture_output=True).returncode:
            gaps.append(f"{found[1]} ({section}) names the test `{name[1]}`, and no tracked file outside the documents holds that name")
        elif found[1] not in planted:
            gaps.append(f"{found[1]} ({section}) has no planted bug: add one to {MUTANTS} with \"invariant\": \"{found[1]}\" and \"test\"")
        seen.add(found[1])
    return gaps


def check(root: Path, stacked: dict[str, int] | None = None) -> tuple[list[str], dict]:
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
    problems += check_slices(team, lanes, stacked or {})
    if read(root / PROJECT).get("state") == "production":
        problems += invariant_gaps(root)
    if read(root / PROJECT).get("state") != "event":  # an event project does not need the factory document
        try:
            problems += factory_problems((root / FACTORY_DOC).read_text())
        except OSError:
            pass
    return problems, team


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    fan_out = "--fan-out" in args
    production = read(Path.cwd() / PROJECT).get("state") == "production"
    if args == ["--invariants"]:
        gaps = invariant_gaps(Path.cwd())
        for gap in gaps:
            print(f"invariants: {'' if production else 'warning: '}{gap}", file=sys.stderr)
        return 1 if gaps and production else 0
    stacked: dict[str, int] = {}
    unknown = []
    index = 0
    while index < len(args):
        arg = args[index]
        value = args[index + 1] if arg == "--stacked" and index + 1 < len(args) else ""
        if arg == "--stacked" and re.fullmatch(r"[a-z0-9][a-z0-9-]*=\d+", value):
            stacked[value.split("=")[0]] = int(value.split("=")[1])
            index += 1
        elif arg != "--fan-out":
            unknown.append(arg)
        index += 1
    if unknown:
        print(__doc__)
        return 2
    problems, team = check(Path.cwd(), stacked)
    for warning in slice_warnings(team) + stale_warnings(Path.cwd(), team) + ([] if production else invariant_gaps(Path.cwd())):
        print(f"team plan: warning: {warning}", file=sys.stderr)
    for problem in problems:
        print(f"team plan: {problem}", file=sys.stderr)
    if problems:
        return 1
    status = team["spike"]["status"]
    if fan_out and status != "passed":
        print(f"team plan: the spike is {status}. Until it passes, only the spike lanes "
              f"({', '.join(team['spike']['lanes'])}) run.", file=sys.stderr)
        return 1
    print(f"team plan ok: {len(team['lanes'])} lanes, spike {status}"
          + ("" if status == "passed" else " (fan out only after it passes)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
