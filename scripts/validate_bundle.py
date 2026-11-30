#!/usr/bin/env python3
"""Validate this bundle: the checks that keep five skills portable, small and honest.

  validate_bundle.py            exit 1 and list every problem
  validate_bundle.py --report   also print the size report: lines and description length per skill

Checked: skill frontmatter and size limits; every path a SKILL.md names exists; every skill
draws its boundary against the other four; every agent definition names a model and an
effort, has no temperature, and gives a judge no write tools; every module lists files that
exist and wires hooks it installs; the manifests agree; no local path or address leaked in.
Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("product-studio", "ideation-lab", "team-forge", "review-loop", "graduate")
PORTABLE_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
MODELS = {"haiku", "sonnet", "opus", "fable", "inherit"}
EFFORTS = {"low", "medium", "high", "xhigh", "max"}
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit", "Agent"}
MAX_LINES, MAX_DESCRIPTION, MAX_LISTING = 500, 1024, 1536
PLACEHOLDER = re.compile(r"\{\{[A-Z][A-Z0-9_:a-z-]*\}\}")
PATH = re.compile(r"`((?:\.\./[a-z-]+/|references/|templates/|scripts/(?!studio/)|agents/)[^`\s<>*{}]*)`")


def frontmatter(path: Path, problems: list[str]) -> dict[str, str]:
    """One key and one plain value per line: the only form every host reads the same way."""
    text = path.read_text()
    label = path.relative_to(ROOT)
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        problems.append(f"{label}: no frontmatter")
        return {}
    found: dict[str, str] = {}
    for line in text[4:].split("\n---\n", 1)[0].splitlines():
        key, separator, value = line.partition(": ")
        if not separator or not re.fullmatch(r"[A-Za-z][A-Za-z-]*", key):
            problems.append(f"{label}: frontmatter line is not `key: value`: {line[:60]}")
            continue
        value = value.strip()
        unfilled = PLACEHOLDER.sub("x", value)
        if not value:
            problems.append(f"{label}: the value of {key} is empty")
        elif ": " in unfilled or " #" in unfilled or unfilled[:1] in "\"'[{>|*&!%@`":
            problems.append(f"{label}: the value of {key} would be read differently by a YAML parser: {value[:60]}")
        found[key] = value
    return found


def check_skill(name: str, problems: list[str], report: list[str]) -> None:
    path = ROOT / "skills" / name / "SKILL.md"
    if not path.is_file():
        problems.append(f"skills/{name}/SKILL.md is missing")
        return
    head = frontmatter(path, problems)
    text = path.read_text()
    lines = len(text.splitlines())
    description = head.get("description", "")
    listing = len(description) + len(head.get("when_to_use", ""))
    report.append(f"| {name} | {lines} | {len(description)} | {listing} |")
    if head.get("name") != name:
        problems.append(f"skills/{name}: frontmatter name is {head.get('name')!r}, the directory is {name}")
    for key in sorted(set(head) - PORTABLE_KEYS):
        problems.append(f"skills/{name}: frontmatter key {key} is not in the portable set; other hosts ignore or reject it")
    if lines >= MAX_LINES:
        problems.append(f"skills/{name}/SKILL.md has {lines} lines, the limit is under {MAX_LINES}")
    if not description or len(description) > MAX_DESCRIPTION:
        problems.append(f"skills/{name}: the description has {len(description)} characters, it needs 1 to {MAX_DESCRIPTION}")
    if listing > MAX_LISTING:
        problems.append(f"skills/{name}: description plus when_to_use is {listing} characters, over {MAX_LISTING}")
    for other in SKILLS:
        if other != name and other not in description:
            problems.append(f"skills/{name}: the description draws no boundary against {other}")
    for target in sorted(set(PATH.findall(text))):
        if target.startswith("scripts/") and not (path.parent / "scripts").is_dir():
            continue  # this skill ships no scripts: the path is the project's own
        if not (path.parent / target).exists():
            problems.append(f"skills/{name}/SKILL.md names {target}, which does not exist")
    for reference in sorted((path.parent / "references").glob("*.md")) if (path.parent / "references").is_dir() else []:
        if f"references/{reference.name}" not in text and reference.stem not in text:
            problems.append(f"skills/{name}/references/{reference.name} is never named in SKILL.md, so nothing loads it")


def check_agent(path: Path, problems: list[str]) -> None:
    label = path.relative_to(ROOT)
    head = frontmatter(path, problems)
    for key in ("name", "description", "model", "effort"):
        if not head.get(key):
            problems.append(f"{label}: no {key}. Every agent names its model tier and its effort")
    if "temperature" in head:
        problems.append(f"{label}: temperature is not a frontmatter field and is silently ignored")
    if "tools" not in head and "disallowedTools" not in head:
        problems.append(f"{label}: no tools line, so the agent inherits every tool")
    for key, allowed in (("model", MODELS), ("effort", EFFORTS)):
        value = head.get(key, "")
        if value and not PLACEHOLDER.fullmatch(value) and value not in allowed:
            problems.append(f"{label}: {key} is {value}, expected one of {', '.join(sorted(allowed))}")
    name = head.get("name", "")
    judge = name.startswith(("lens-", "expert-")) or name in ("idea-critic", "eval", "researcher")
    if judge and WRITE_TOOLS & set(re.split(r",\s*", head.get("tools", ""))):
        problems.append(f"{label}: a judge or a reviewer gets no Edit, Write or Agent tool")
    if name == "idea-diverger" and set(re.split(r",\s*", head.get("tools", ""))) != {"Read"}:
        problems.append(f"{label}: a blind generator reads its brief's files and nothing else")


def check_module(path: Path, problems: list[str], known: dict[str, set[str]]) -> None:
    label = path.relative_to(ROOT)
    try:
        spec = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        problems.append(f"{label}: not valid JSON: {error}")
        return
    written = set()
    for entry in spec.get("files", []):
        if not (path.parent / entry["src"]).is_file():
            problems.append(f"{label}: lists {entry['src']}, which does not exist")
        written.add(entry["dst"])
    known[spec["name"]] = written
    reachable = set(written)
    for needed in spec.get("needs", []):
        reachable |= known.get(needed, set())
    for part in spec.get("settings", []):
        for groups in part["add"].get("hooks", {}).values():
            for group in groups:
                for hook in group["hooks"]:
                    script = hook["command"].split('"$CLAUDE_PROJECT_DIR"/', 1)[-1]
                    if script not in reachable:
                        problems.append(f"{label}: wires {script}, which neither it nor a module it builds on installs")
        for rule in part["add"].get("permissions", {}).get("allow", []):
            if re.search(r"land\.py(:|\s*\*|\s+approved)", rule) or rule in ("Bash(*)", "Bash"):
                problems.append(f"{label}: allow rule {rule} would pre-approve a merge a person must approve")


def check_manifests(problems: list[str]) -> None:
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    codex = json.loads((ROOT / ".codex-plugin/plugin.json").read_text())
    for agent in plugin.get("agents", []):
        if not (ROOT / agent).is_file():
            problems.append(f"plugin.json lists the agent {agent}, which does not exist")
    bundled = {path.resolve() for path in (ROOT / "skills").glob("*/agents/*.md")}
    listed = {(ROOT / agent).resolve() for agent in plugin.get("agents", [])}
    for path in sorted(bundled - listed):
        problems.append(f"{path.relative_to(ROOT)} is a bundled agent that plugin.json does not list")
    entry = next((item for item in market.get("plugins", []) if item.get("name") == plugin["name"]), None)
    if entry is None:
        problems.append("marketplace.json has no entry with the plugin's name")
    versions = {plugin.get("version"), codex.get("version"), (entry or {}).get("version")}
    if len(versions) != 1:
        problems.append(f"the manifests disagree on the version: {sorted(str(v) for v in versions)}")
    hooks = json.loads((ROOT / "hooks/hooks.json").read_text())
    for groups in hooks.get("hooks", {}).values():
        for group in groups:
            for hook in group["hooks"]:
                for script in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\s]+)", hook["command"]):
                    if not (ROOT / script).is_file():
                        problems.append(f"hooks/hooks.json runs {script}, which does not exist")


def check_commands(problems: list[str]) -> None:
    """A plugin command is a markdown file with a description line; the bundle ships wait-what (P1-16)."""
    found = sorted((ROOT / "commands").glob("*.md"))
    if not any(path.name == "wait-what.md" for path in found):
        problems.append("commands/wait-what.md is missing")
    for path in found:
        if not frontmatter(path, problems).get("description"):
            problems.append(f"{path.relative_to(ROOT)}: a command needs a description line")


def check_leaks(problems: list[str]) -> None:
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT).as_posix()
        if not path.is_file() or relative.startswith((".git/", ".claude/worktrees/", "evals/results/")) or path.suffix not in (".md", ".py", ".json", ".sh", ".yml"):
            continue
        text = path.read_text(errors="replace")
        if re.search(r"/Users/[A-Za-z]|/home/[a-z]+/|[A-Za-z0-9._-]+@(gmail|icloud|outlook|yahoo)\.com", text):
            problems.append(f"{relative}: holds a local path or a personal address")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    problems: list[str] = []
    report = ["| Skill | SKILL.md lines | Description characters | Description plus when_to_use |", "|---|---|---|---|"]
    for name in SKILLS:
        check_skill(name, problems, report)
    extra = sorted(path.name for path in (ROOT / "skills").iterdir() if path.is_dir() and path.name not in SKILLS)
    if extra:
        problems.append(f"skills/ holds directories that are not in the bundle: {', '.join(extra)}")
    agents = sorted(ROOT.glob("skills/*/agents/*.md")) + sorted(ROOT.glob("skills/*/templates/agents/*.md"))
    for path in agents + [ROOT / "skills/ideation-lab/templates/expert-agent.md"]:
        check_agent(path, problems)
    known: dict[str, set[str]] = {}
    for path in sorted(ROOT.glob("skills/**/module.json"), key=lambda item: len(item.parts)):
        check_module(path, problems, known)
    check_manifests(problems)
    check_commands(problems)
    check_leaks(problems)
    if "--report" in args:
        print("\n".join(report))
        print(f"\nLimits: SKILL.md under {MAX_LINES} lines; description at most {MAX_DESCRIPTION} characters "
              f"(Agent Skills specification); description plus when_to_use at most {MAX_LISTING} (Claude Code listing).")
        print(f"Agent definitions checked: {len(agents) + 1}. Modules checked: {len(known)}.")
    for problem in problems:
        print(f"bundle: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"bundle ok: {len(SKILLS)} skills, {len(agents) + 1} agent definitions, {len(known)} modules")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
