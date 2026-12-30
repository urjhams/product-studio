#!/usr/bin/env python3
"""Ideation artifacts for one project.

  ideation.py start [--personal]   create .product-studio/ideation/ and the files a person fills
  ideation.py seal --idea <text>.. | --none   write ideas/builder.md before any generator runs; --none says the builder has no idea yet
  ideation.py log <agent> ...      record one agent run before it starts; refuses a generator that is not blind or runs before the seal
  ideation.py expert ...           write .claude/agents/expert-<slug>.md, a field expert for this project
  ideation.py check [--lock]       verify the idea lists, the gate filter and, with --lock, the lock documents;
                                   a lock with "- Adopted from:" is checked for the builder's part only
  ideation.py attribution          write docs/ATTRIBUTION.md from the locked leverage map (P2-14)

The rules this script holds: a generator never sees another generator's ideas, the critic
adds no idea of its own, every idea carries its problem, its 10-second demo sentence and a
named visual layer, a lock has no empty field, and the builder's rough idea is sealed before the first generator runs
(it answers the generated lists anchoring the builder's own idea: spec P1-11). Standard library only. It reads
.product-studio/project.json and never writes it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
IDEATION = Path(".product-studio/ideation")
LOG = IDEATION / "run-log.jsonl"
PROJECT = Path(".product-studio/project.json")
STUDIO = ".product-studio"
GENERATOR_MAY_READ = (f"{STUDIO}/ideation/problem-bank.md", f"{STUDIO}/ideation/track-brief.md")  # an allowlist: a denylist leaks
LENS = re.compile(r"(user-pain|tech-leverage|cross-domain|visible-first)(-[2-9])?")  # -2 to -9 marks a rerun
LENS_NAMES = "user-pain, tech-leverage, cross-domain, visible-first"
EMPTY_WORDS = {"none", "n/a", "na", "tbd", "-", "?"}  # a field that says nothing
MAX_TEXT = 300  # expert text lands in an agent file: keep it short
BUILDER = "builder"  # ideas/builder.md holds the builder's own ideas: no generator wrote it
SEAL = "seal"  # the run-log agent name of the entry that sealed ideas/builder.md
REPAIRED = "repaired"  # ideas/repaired.md holds near misses a completer changed, for the critic to judge again
LOCK_FILES = ("lock.md", "live-demo.md", "completion-bar.md", "scorecard.md", "leverage-map.md")
PROTOTYPE = ("prototype", "mvp")  # the state ids that ask for a validation question; mvp is the old name
FIELD = re.compile(r"<(?!!--|[Hh][Tt][Tt][Pp][Ss]?://)[^<>\n]{1,120}>")  # a template field nobody filled, such as <one sentence>; not an <https://autolink>
# How judges see the demo (live-demo.md). A URL is the one answer that needs work before the first feature (D-077).
JUDGES_SEE = {"live on stage": "stage", "on stage": "stage", "stage": "stage", "by url": "url", "url": "url", "a url": "url",
              "from a video": "video", "video": "video", "from the repository": "repository", "repository": "repository"}
ADDRESS = re.compile(r"https?://[^\s/<>()\[\]]+\.[^\s<>()\[\]]+", re.IGNORECASE)  # also inside a Markdown link or <autolink>
# An adopted lock is the builder's own part of a plan a team already chose: no lists, no scorecard (D-077).
MY_PART = {"I deliver": "what this builder hands over", "I use from others": "what the part needs from teammates",
           "Contract": "where the shapes at the boundary are written, or \"none, I own both sides\"",
           "Contract owner": "who changes the contract"}
ADOPTED_FILES = ("lock.md", "live-demo.md", "completion-bar.md")
TOOL = re.compile(r"WebSearch|WebFetch|mcp__[A-Za-z0-9._-]+__\*")  # the wildcard form only: one named tool is not what the writer produces
MODEL = re.compile(r"[A-Za-z0-9._\[\]-]+")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
UNSAFE = re.compile(r"[:#\"'{}\[\]|>&*!%@`\\]")


def personal() -> Path:
    return Path(os.environ.get("STUDIO_HOME") or Path.home() / ".product-studio")


def project(root: Path) -> dict:
    try:
        loaded = json.loads((root / PROJECT).read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def bank(root: Path, name: str) -> Path | None:
    """A project copy wins over the personal one."""
    local = root / (".product-studio" if name == "taste-board.md" else IDEATION) / name
    for path in (local, personal() / name):
        if path.is_file():
            return path
    return None


def filled(path: Path | None) -> bool:
    """True when a person wrote something: the file exists and differs from its template."""
    if path is None:
        return False
    return path.read_text().strip() != (TEMPLATES / path.name).read_text().strip()


# --- start ------------------------------------------------------------------------

def start(root: Path, with_personal: bool) -> int:
    (root / IDEATION / "ideas").mkdir(parents=True, exist_ok=True)
    if with_personal:
        personal().mkdir(parents=True, exist_ok=True)
        for name in ("taste-board.md", "problem-bank.md"):
            if not (personal() / name).exists():
                shutil.copyfile(TEMPLATES / name, personal() / name)
                print(f"created {personal() / name}")
    wanted = ["track-brief.md"] + ([] if bank(root, "problem-bank.md") else ["problem-bank.md"])
    for name in wanted:
        target = root / IDEATION / name
        if not target.exists():
            shutil.copyfile(TEMPLATES / name, target)
            print(f"created {IDEATION / name}")
    for name, label in (("problem-bank.md", "problem bank"), ("taste-board.md", "taste board")):
        path = bank(root, name)
        state = "missing" if path is None else ("filled" if filled(path) else "EMPTY: ask the builder to fill it")
        print(f"{label}: {path or 'none'} ({state})")
    return 0


# --- run log ----------------------------------------------------------------------

def entries(root: Path) -> list[dict]:
    path = root / LOG
    found = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            found.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return found


def inside(root: Path, path: str) -> str:
    """The path as written from the project root, or the path itself when it lies outside."""
    target = Path(path) if Path(path).is_absolute() else root / path
    try:
        return target.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def blank(value: str) -> bool:
    return not value or bool(FIELD.fullmatch(value)) or value.strip().lower() in EMPTY_WORDS


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def sealed(root: Path) -> bool:
    """True when the seal is in the run log and its file exists."""
    return any(e.get("agent") == SEAL for e in entries(root)) and (root / IDEATION / "ideas" / f"{BUILDER}.md").is_file()


def seal(root: Path, args: argparse.Namespace) -> int:
    """Write the builder's rough idea, in their words, before any generator runs. An explicit empty seal is allowed, silence is not."""
    words = [item.strip() for item in args.idea]
    if bool(words) == args.none or not all(words):
        print("error: give the builder's rough idea with --idea <their words> (repeat for more), or --none if the builder has no idea yet", file=sys.stderr)
        return 2
    if any(e.get("agent") == SEAL for e in entries(root)):
        print("error: the rough idea is already sealed: it is not rewritten after a generator may have seen it", file=sys.stderr)
        return 2
    at = now()
    head = f"SEALED: {at}   written before any generator ran\n\n"
    body = "".join(f"{n}. {' '.join(w.split())}\n" for n, w in enumerate(words, 1))
    text = head + ("" if words else "The builder has no idea yet.\n\n") + "IDEAS\n" + body
    target = root / IDEATION / "ideas" / f"{BUILDER}.md"
    if target.exists():
        print(f"error: {target.relative_to(root)} exists but was never sealed: move it away, then seal", file=sys.stderr)
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    entry = {"at": at, "agent": SEAL, "lens": "", "model": "", "effort": "", "inputs": [], "output": inside(root, str(target)), "empty": not words}
    with (root / LOG).open("a") as handle:
        handle.write(json.dumps(entry) + "\n")
    print(f"sealed {inside(root, str(target))}: " + ("the builder has no idea yet" if not words else f"{len(words)} idea(s)"))
    return 0


def log(root: Path, args: argparse.Namespace) -> int:
    inputs = [inside(root, item.strip()) for item in args.inputs.split(",") if item.strip()]
    output = inside(root, args.output)
    ideas = (IDEATION / "ideas").as_posix() + "/"
    problem = ""
    if args.agent == "idea-diverger":
        # A case-insensitive filesystem makes .Product-Studio the same folder, so compare in lower case.
        allowed = [name.lower() for name in GENERATOR_MAY_READ]
        seen = [item for item in inputs if item.lower() not in allowed
                and (item.lower() == STUDIO or item.lower().startswith(f"{STUDIO}/") or (root / item).is_dir() or Path(item).is_dir())]
        if not args.lens:
            problem = "a generator runs through one lens: give --lens"
        elif not LENS.fullmatch(args.lens):
            problem = f"unknown lens {args.lens}: use one of {LENS_NAMES}, and -2 to -9 after it for a rerun"
        elif seen:
            problem = f"a generator is blind: take {', '.join(seen)} out of its inputs: inside .product-studio/ it may read only the problem bank and the track brief, and no folder"
        elif output != f"{ideas}{args.lens}.md":
            problem = f"a generator's list is saved as {ideas}{args.lens}.md"
        elif not sealed(root):
            problem = f"no generator runs before the builder's rough idea is sealed: ask for it, then run ideation.py seal ({ideas}{BUILDER}.md)"
    elif args.agent == "idea-critic":
        lists = sorted(path.relative_to(root).as_posix() for path in (root / IDEATION / "ideas").glob("*.md"))
        missing = [item for item in lists if item not in inputs]
        if not lists:
            problem = "the critic runs after the generators: no idea list exists yet"
        elif missing:
            problem = f"the critic reads every list: add {', '.join(missing)} to its inputs"
        elif output.startswith(ideas):
            problem = "the critic never writes an idea list"
    if problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    (root / IDEATION).mkdir(parents=True, exist_ok=True)
    entry = {"at": now(), "agent": args.agent,
             "lens": args.lens or "", "model": args.model, "effort": args.effort, "inputs": inputs, "output": output}
    with (root / LOG).open("a") as handle:
        handle.write(json.dumps(entry) + "\n")
    print(f"logged {args.agent}{' (' + args.lens + ')' if args.lens else ''}: {args.model}, {args.effort} effort")
    return 0


# --- expert forge -----------------------------------------------------------------

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-")


def expert(root: Path, args: argparse.Namespace) -> int:
    single = {"field": args.field, "role": args.role, "daily": args.daily, "measures": args.measures,
              "distrusts": args.distrusts, **{f"question {n}": q for n, q in enumerate(args.question, 1)},
              **{f"source {n}": s for n, s in enumerate(args.source, 1)}}
    problems = [f"--{name.split()[0]} must be one line of text" for name, value in single.items()
                if not value.strip() or "\n" in value]
    # These two land in the frontmatter, where a colon or a quote changes what the file means.
    problems += [f"--{name} uses a character that breaks the agent file: write it in plain words"
                 for name in ("field", "role") if UNSAFE.search(single[name])]
    if len(args.question) < 2:
        problems.append("give at least two --question: what this expert must find out")
    if not 1 <= args.years <= 50:
        problems.append("--years is between 1 and 50")
    problems += [f"--{name.split()[0]} is longer than {MAX_TEXT} characters: shorten it" for name, value in single.items()
                 if name not in ("field", "role") and len(value) > MAX_TEXT]
    slug = slugify(args.role)
    if not slug:
        problems.append("--role needs letters or digits")
    if problems:
        for item in dict.fromkeys(problems):
            print(f"error: {item}", file=sys.stderr)
        return 2
    caps = project(root).get("capabilities", {})
    role = caps.get("budget", {}).get("roles", {}).get("domain-expert", {})
    tools = caps.get("research", {}).get("tools", "WebSearch, WebFetch")
    # The project file is not trusted: a tool name written into the agent file grants that tool.
    if not isinstance(tools, str) or not tools.strip() or not all(TOOL.fullmatch(t.strip()) for t in tools.split(",")):
        print("note: the research tools in the project file are not WebSearch, WebFetch or mcp__<server>__* names: using WebSearch, WebFetch")
        tools = "WebSearch, WebFetch"
    model, effort = role.get("model", "sonnet"), role.get("effort", "medium")
    # Both land in the frontmatter: a line break in either would add a line to the agent file.
    if not (isinstance(model, str) and MODEL.fullmatch(model) and effort in EFFORTS):
        print("note: the model or effort for domain-expert in the project file is not valid: using sonnet, medium")
        model, effort = "sonnet", "medium"
    values = {
        "SLUG": slug, "FIELD": args.field.strip(), "ROLE_TITLE": args.role.strip(), "YEARS": str(args.years),
        "DAILY_WORK": args.daily.strip(), "MEASURES": args.measures.strip(), "DISTRUSTS": args.distrusts.strip(),
        "QUESTIONS": "\n".join(f"{n}. {q.strip()}" for n, q in enumerate(args.question, 1)),
        "SOURCES": "\n".join(f"- {s.strip()}" for s in args.source),
        # With no project file, the small defaults: never assume the large plan.
        "MODEL": model, "EFFORT": effort,
        "RESEARCH_TOOLS": tools,
    }
    text = re.sub(r"\{\{([A-Z_]+)\}\}", lambda match: values[match.group(1)], (TEMPLATES / "expert-agent.md").read_text())
    target = root / ".claude/agents" / f"expert-{slug}.md"
    if target.exists() and not args.force:
        print(f"error: {target.relative_to(root)} exists: reuse it, or pass --force to replace it", file=sys.stderr)
        return 2
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    print(f"wrote {target.relative_to(root)} (model {values['MODEL']}, effort {values['EFFORT']})")
    print(f"Spawn it as expert-{slug}. Claude Code picks a new agent file up within a few seconds. "
          "On a host without agent files, give the file's body to a fresh context as its brief.")
    return 0


# --- check ------------------------------------------------------------------------

def read_lists(root: Path) -> tuple[dict[str, dict], list[str]]:
    ideas: dict[str, dict] = {}
    problems: list[str] = []
    for path in sorted((root / IDEATION / "ideas").glob("*.md")):
        body = re.split(r"^IDEAS\b.*$", path.read_text(), maxsplit=1, flags=re.MULTILINE)
        rows = re.findall(r"^\s*(\d+)[.)]\s+(.+)$", body[1] if len(body) == 2 else "", re.MULTILINE)
        if not rows and path.stem != BUILDER:  # an empty seal has no rows
            problems.append(f"ideas/{path.name}: no numbered ideas under an IDEAS line")
        for number, line in rows:
            parts = [part.strip() for part in line.split(" | ")]
            fields = {key.strip().lower(): value.strip() for key, _, value in (part.partition(":") for part in parts[1:])}
            idea = {"text": parts[0], "problem": fields.get("problem", ""), "visual": fields.get("visual", ""),
                    "domain": fields.get("domain", "").lower(),
                    "demo": next((value for key, value in fields.items() if key.startswith("demo")), "")}
            name = f"{path.stem}-{number}"
            ideas[name] = idea
            if path.stem == BUILDER:
                continue  # the builder's own ideas are written as said; the critic's gates catch what is missing
            for key, rule in (("problem", "names no row of the problem bank (L1)"), ("demo", "has no 10-second demo sentence (L2)"),
                              ("visual", "names no library, asset or design tool for its visual layer (L3)")):
                if blank(idea[key]):
                    problems.append(f"{name} {rule}")
    return ideas, problems


def table(text: str, heading: str, keep_empty: bool = False) -> list[list[str]]:
    section = re.search(rf"^## {re.escape(heading)}.*?\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    rows = [line for line in (section.group(1).splitlines() if section else []) if line.lstrip().startswith("|")][2:]
    cells = [[cell.strip().strip("`") for cell in row.strip().strip("|").split("|")] for row in rows]
    return cells if keep_empty else [row for row in cells if row and row[0] and not row[0].startswith("<")]


def completion_problems(text: str, first_value: float | None = None, launch: bool = False) -> list[str]:
    """BH-012 (Win) is a row or a reasoned Not applicable entry; every not-applicable state has a reason. With `launch`
    (prototype and production), BH-001's Then names lock.md's `first_value` seconds, no account, no key and sample data (D-007)."""
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in text.partition("\n## Not applicable")[0].splitlines() if line.lstrip().startswith("|")]
    rows = [row for row in rows if re.fullmatch(r"BH-\d{3}", row[0])]
    reasons = {row[0]: row[1] if len(row) > 1 else "" for row in table(text, "Not applicable")}
    problems = []
    if "BH-012" not in {row[0] for row in rows} | set(reasons):
        problems.append("completion-bar.md has no BH-012, the Win state: given the user finishes the hero flow, when the result arrives, "
                        "then a visible success state with the next step; add the row, or list BH-012 under Not applicable with a reason")
    if "<!-- Bar 3.13.0:" in text:  # a bar locked before 3.13.0 has no such line and keeps its rows (D-105)
        for bid, state, when in (("BH-013", "Comes back", "the app is closed, killed or updated, then opened again"),
                                 ("BH-014", "Twice or interrupted", "an action is pressed twice, sent to the background or loses its connection"),
                                 ("BH-015", "Someone else's data", "one account asks for another's item by its id")):
            if bid not in {row[0] for row in rows} | set(reasons):
                problems.append(f"completion-bar.md has no {bid}, {state} ({when}): add the row, or list {bid} under Not applicable with a reason")
    marked = {row[0] for row in rows if any("not applicable" in cell.lower() for cell in row)}
    for bid in sorted(marked | set(reasons)):
        if blank(reasons.get(bid, "")):
            problems.append(f"completion-bar.md: {bid} is marked not applicable with no reason in the Not applicable table"
                            if bid not in reasons else f"completion-bar.md: {bid} has no reason in the Not applicable table")
    if launch and "BH-001" not in reasons:
        then = next((row[4] for row in rows if row[0] == "BH-001" and len(row) > 4), "")
        named = {float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)\b", then, re.IGNORECASE)}
        if first_value is None or first_value not in named:
            problems.append("completion-bar.md: BH-001's Then does not name the first-value time from lock.md: "
                            "write \"within N seconds\" with the N of \"- First value within:\"")
        for part, why in (("no account", "first value comes before any sign-up"), ("no key", "first value needs no API key"),
                          ("sample", "first launch shows sample data, labelled as sample")):
            if part not in then.lower():
                problems.append(f"completion-bar.md: BH-001's Then does not say \"{part}\": {why}")
    return problems


AI_TIERS = ("rules", "OS API", "OS model", "small own model", "cloud model")  # cheapest first (D-010)


def ai_tier_problems(text: str) -> list[str]:
    """Every AI component names its tier and why the tier below fails (D-010). A table with no row passes only with the line "No AI component." (D-015)."""
    if not re.search(r"^## AI tier\b", text, re.MULTILINE):
        return ['leverage-map.md has no AI tier section: add "## AI tier" with the table | Component | Chosen tier | Why the tier below fails |']
    problems = []
    rows = table(text, "AI tier", keep_empty=True)
    section = re.search(r"^## AI tier.*?\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL).group(1)
    none = re.search(r"^[ \t]*(?:-[ \t]+)?no ai component\.?[ \t]*$", section, re.MULTILINE | re.IGNORECASE)  # its own line: the template's instruction never counts
    if not rows and not none:
        problems.append("leverage-map.md AI tier has no row and no line No AI component.: write a row per AI component, or the line No AI component. on its own")
    if rows and none:
        problems.append("leverage-map.md AI tier has both rows and the line No AI component.: keep the rows, or delete them and keep the line")
    for number, row in enumerate(rows, 1):  # keep_empty: a row with no component must be reported
        row = row + [""] * (3 - len(row))
        who = f"row {row[0]}" if not blank(row[0]) else f"row {number}"
        for label, cell in zip(("component", "chosen tier", "why the tier below fails"), row):
            if blank(cell) or FIELD.search(cell):
                problems.append(f"leverage-map.md AI tier {who} has no {label}")
        tier = row[1]
        if not blank(tier) and not FIELD.search(tier) and tier.lower() not in {t.lower() for t in AI_TIERS}:
            problems.append(f"leverage-map.md AI tier {who}: {tier} is not a tier ({', '.join(AI_TIERS)})")
    return problems


DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
LICENCE_CLASSES = ("permissive", "attribution", "NC", "research-only", "copyleft")
ATTRIBUTION = Path("docs/ATTRIBUTION.md")
COMPONENT_COLUMNS = 11  # Component, Build or borrow, Library or tool, Licence, Licence class, Source, What was changed, Setup time, Works offline, Risk, Embeds


def attribution_rows(text: str) -> tuple[list[list[str]], list[str]]:
    """The borrowed rows of a leverage map as [asset, class, licence, source, changed, embeds], and what is wrong with them."""
    rows, problems = [], []
    for row in table(text, "Components"):
        if row[1].lower() != "borrow":
            continue  # a built component has no outside licence
        row = row + [""] * (COMPONENT_COLUMNS - len(row))
        asset, tool, licence, klass, source, changed, embeds = row[0], row[2], row[3], row[4], row[5], row[6], row[10]
        match = next((c for c in LICENCE_CLASSES if c.lower() == klass.lower()), "")
        if not match:
            problems.append(f"leverage map row {asset} has no licence class: write one of {', '.join(LICENCE_CLASSES)}")
        for label, value in (("source", source), ("what was changed", changed)):
            if not value or FIELD.fullmatch(value):
                problems.append(f"leverage map row {asset} has no {label}: write it, or \"not verified\" / \"unchanged\"")
        if not embeds or FIELD.fullmatch(embeds):  # "none" is an answer here, so not blank() (D-008)
            problems.append(f"leverage map row {asset} has no embeds: write what it embeds, each with its licence, or \"none\" "
                            "(a map written before D-008 needs the Embeds column added as its last column)")
        rows.append([asset if blank(tool) else f"{asset} ({tool})", match, licence, source, changed, embeds])
    return rows, problems


def attribution(root: Path) -> int:
    """Write docs/ATTRIBUTION.md from the locked leverage map. The same map gives the same file."""
    folder = root / IDEATION
    if not (folder / "lock.md").is_file() or not (folder / "leverage-map.md").is_file():
        print("error: no locked leverage map: lock the idea first, then run attribution", file=sys.stderr)
        return 2
    rows, problems = attribution_rows(re.sub(r"<!--.*?-->", "", (folder / "leverage-map.md").read_text(), flags=re.DOTALL))
    if problems:
        for problem in problems:
            print(f"ideation: {problem}", file=sys.stderr)
        return 1
    head = ("# Attribution\n\nEvery borrowed asset, with its licence class. Written by `ideation.py attribution` from the locked "
            "leverage map: change the map, then write this file again. `studio.py licences` reads it.\n\n## Assets\n\n"
            "| Asset | Licence class | Licence | Source | What was changed | Embeds |\n|---|---|---|---|---|---|\n")
    body = "".join("| " + " | ".join(cell.replace("|", "/") for cell in row) + " |\n" for row in rows)
    target = root / ATTRIBUTION
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(head + (body or "\nNo borrowed asset.\n"))
    print(f"wrote {ATTRIBUTION}: {len(rows)} borrowed asset(s)")
    return 0


def reference_problems(text: str) -> list[str]:
    """A reference row must say what we take, carry tokens or "not verified", and a date (P2-13)."""
    found = []
    for row in table(text, "References"):
        row = row + [""] * (4 - len(row))
        source, take, tokens, date = row[:4]
        if blank(take):
            found.append(f"taste board reference {source} has no \"what we take\"")
        if blank(tokens):
            found.append(f"taste board reference {source} has no tokens: copy them from the source or write \"not verified\"")
        if not DATE.search(date):
            found.append(f"taste board reference {source} has no date in \"verified on\"")
    return found


def genre_problems(text: str) -> list[str]:
    """A named genre carries two or three yes/no statements, the lines indented under it (D-011)."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        found = re.match(r"^- Genre:[ \t]*(.*)$", line)
        if not found:
            continue
        name = found.group(1).strip()
        if blank(name):
            return []
        count = 0
        for below in lines[i + 1:]:
            if not re.match(r"^[ \t]+- \S", below):
                break
            count += 1
        if 2 <= count <= 3:
            return []
        return [f"lock.md names the genre {name} with {count} statement{'' if count == 1 else 's'}: a genre needs two or three yes/no "
                "statements, each indented under it, as \"- Genre: <name>\" then \"  - Every screen offers one action.\""]
    return []


def line_value(text: str, label: str) -> str:
    """The value after `- <label>:` outside comments, or "" when it is missing, a placeholder or says nothing."""
    found = re.search(rf"^- {re.escape(label)}:[ \t]*(.*)$", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL), re.MULTILINE)
    value = found.group(1).strip() if found else ""
    return "" if not value or value.startswith("<") or value.lower() in EMPTY_WORDS else value


def judges_problems(text: str) -> list[str]:
    """live-demo.md says how judges see the demo; a URL is named at lock, so it can go live before the first feature."""
    seen = line_value(text, "Judges see it")
    kind = JUDGES_SEE.get(re.sub(r"\s*\(.*\)$", "", re.sub(r"[*_`]", "", seen).strip(" .")).lower().strip(" ."))
    if not seen:
        return ["live-demo.md does not say how judges see the demo: ask the builder now and write \"- Judges see it: "
                "live on stage\", \"by URL\" (with \"- URL:\" and the address), \"from a video\" or \"from the repository\""]
    if not kind:
        return [f"live-demo.md says judges see the demo \"{seen}\": use exactly one of live on stage, by URL, "
                "from a video or from the repository (a note in brackets after it is fine)"]
    url = re.search(r"^- URL:[ \t]*(.*)$", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL), re.MULTILINE)
    if kind == "url" and not (url and ADDRESS.search(url.group(1))):
        return ["live-demo.md says judges open a URL but names no address: reserve it at lock (\"- URL: https://...\"), "
                "so a placeholder page can go live before the first feature"]
    return []


def my_part(text: str) -> str:
    """The "## My part" section of lock.md, up to the next level-2 heading; "" when there is none."""
    found = re.search(r"^## My part[ \t]*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return found.group(1) if found else ""


def adopted(root: Path) -> bool:
    locked = root / IDEATION / "lock.md"
    return locked.is_file() and bool(line_value(locked.read_text(), "Adopted from"))


def demo_problems(text: str, state: str) -> list[str]:
    """The demo script's steps and reset; in the event state also how judges see it (D-077). A prototype has testers."""
    problems = []
    if len(set(re.findall(r"\bDS-(?!00)\d{2}\b", text))) < 3:
        problems.append("live-demo.md needs at least three steps (DS-01, DS-02, DS-03)")
    if "DS-00" not in text:
        problems.append("live-demo.md has no reset step (DS-00)")
    return problems + (judges_problems(text) if state == "event" else [])


def check_adopted(root: Path) -> int:
    """A lock adopted from a team's plan: the builder's part, the demo and its states. No idea lists are asked for."""
    folder = root / IDEATION
    problems: list[str] = []
    state = project(root).get("state")
    if state != "event":
        print(f"ideation: an adopted lock (\"- Adopted from:\") is for joining a team at an event, and this project's state "
              f"is {state or 'not recorded'}: remove the line and lock the idea this project chose", file=sys.stderr)
        return 1
    lock_text = re.sub(r"<!--.*?-->", "", (folder / "lock.md").read_text(), flags=re.DOTALL)
    part = my_part(lock_text)
    if not re.search(r"^## My part[ \t]*$", lock_text, re.MULTILINE):
        problems.append("an adopted lock.md has no \"## My part\" section: the builder's part of the team's plan")
    for label, ask in MY_PART.items():
        if not line_value(part, label):
            problems.append(f"lock.md has no {label.lower()} ({ask}): an adopted lock names the builder's part")
    for name in ADOPTED_FILES:
        path = folder / name
        if not path.is_file():
            problems.append(f"no {name}: an adopted lock needs it")
            continue
        text = re.sub(r"<!--.*?-->", "", path.read_text(), flags=re.DOTALL)
        empty = FIELD.findall(text)
        if empty:
            problems.append(f"{name} has {len(empty)} empty field(s), the first is {empty[0]}")
        if name == "live-demo.md":
            problems.extend(demo_problems(text, state))
        if name == "completion-bar.md" and len(set(re.findall(r"\bBH-\d{3}\b", text))) < 8:
            problems.append("completion-bar.md lists fewer than eight states of the hero flow")
    for problem in problems:
        print(f"ideation: {problem}", file=sys.stderr)
    if problems:
        return 1
    print("ideation ok: lock complete, adopted from the team's plan")
    return 0


def check(root: Path, lock: bool) -> int:
    folder = root / IDEATION
    if lock and adopted(root):
        return check_adopted(root)
    ideas, problems = read_lists(root)
    lenses = {name.rsplit("-", 1)[0] for name in ideas} - {BUILDER, REPAIRED}
    if len(lenses) < 2:
        problems.append("fewer than two generated idea lists: independent lists are the point of generating blind")
    logged = entries(root)
    for lens in sorted(lenses):
        if not any(e["agent"] == "idea-diverger" and e["output"].endswith(f"ideas/{lens}.md") for e in logged):
            problems.append(f"ideas/{lens}.md has no entry in the run log: log each generator before it runs")
    first = next((i for i, e in enumerate(logged) if e.get("agent") == "idea-diverger"), None)
    seals = [i for i, e in enumerate(logged) if e.get("agent") == SEAL]
    if not seals or not (folder / "ideas" / f"{BUILDER}.md").is_file():
        problems.append("the builder's rough idea was never sealed: run ideation.py seal before the first generator")
    elif first is not None and (seals[0] > first or logged[seals[0]].get("at", "") > logged[first].get("at", "")):
        problems.append("the rough idea was sealed after the first generator was logged: the generated lists may have anchored it")
    finalists: list[str] = []
    gate = folder / "gate-filter.md"
    if not gate.is_file():
        problems.append("no gate-filter.md: the critic has not judged the lists")
    else:
        if not any(e["agent"] == "idea-critic" for e in logged):
            problems.append("gate-filter.md has no critic entry in the run log")
        rows = table(gate.read_text(), "Hard gates")
        judged = {row[0] for row in rows}
        for name in sorted(judged - set(ideas)):
            problems.append(f"gate-filter.md judges {name}, which no generator wrote: the critic adds no idea")
        for name in sorted(set(ideas) - judged):
            problems.append(f"{name} was never judged: every idea gets a row in the gate filter")
        for row in rows:
            gates, passed = [cell.lower() for cell in row[2:6]], row[-1].lower().startswith(("pass", "yes"))
            if not passed and len(gates) == 4 and all(cell.startswith("yes") for cell in gates):
                problems.append(f"gate-filter.md marks {row[0]} with four yeses as not a pass: the row contradicts itself")
            if passed and not (len(gates) == 4 and all(cell.startswith("yes") for cell in gates)):
                problems.append(f"gate-filter.md marks {row[0]} as a pass with a gate that is not a yes")
            if passed:
                finalists.append(row[0])
        argued = {row[0] for row in table(gate.read_text(), "Finalists") if len(row) > 1 and not blank(row[1])}
        for name in finalists:
            if name not in argued:
                problems.append(f"finalist {name} has no strongest reason to rank it low (L5)")
    if lock:
        locked = folder / "lock.md"
        text = locked.read_text() if locked.is_file() else ""
        chosen = re.search(r"^- Idea ID:\s*`?([a-z][a-z0-9-]*-\d+)`?\s*$", text, re.MULTILINE)
        overruled = re.search(r"^- Overruled gate:\s*(.+)$", text, re.MULTILINE)
        waived = bool(overruled) and not overruled.group(1).strip().lower().startswith(("none", "<"))
        if text and not chosen:
            problems.append("lock.md names no idea ID from the gate filter")
        elif chosen and chosen.group(1) not in ideas:
            problems.append(f"lock.md locks {chosen.group(1)}, which is in no idea list")
        elif chosen and chosen.group(1) not in finalists and not waived:
            problems.append(f"lock.md locks {chosen.group(1)}, which did not pass the gates: only the builder can overrule a gate, "
                            "and the lock then names it under Overruled gate")
        launch = project(root).get("state") in PROTOTYPE + ("production",)  # BH-001 is value on first launch (D-007)
        found = re.search(r"^- First value within:[ \t]*(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?)?[ \t]*$",
                          re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL), re.MULTILINE | re.IGNORECASE)
        first_value = float(found.group(1)) if found and float(found.group(1)) > 0 else None
        if text and launch and first_value is None:
            problems.append("lock.md has no first value within: prototype and production lock the seconds from first launch "
                            "to visible value, as \"- First value within: 5 seconds\", which BH-001's Then repeats")
        problems.extend(genre_problems(re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)))
        if text and project(root).get("state") in PROTOTYPE:
            asks = {"Validation question": "the one question testers answer", "Kill metric": "the number that ends the prototype",
                    "Measured by": "what is recorded for the kill metric, where it is written and who reads it: ask the builder now",
                    "Return reason": "why a tester comes back a second time", "Deletion test": "what stops working if it is removed"}
            for label, ask in asks.items():
                found = re.search(rf"^- {label}:[ \t]*(.*)$", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL), re.MULTILINE)
                value = found.group(1).strip() if found else ""
                if not value or value.startswith("<") or value.lower() in EMPTY_WORDS:
                    problems.append(f"lock.md has no {label.lower()} ({ask}): a prototype is locked with one")
        for name in LOCK_FILES:
            path = folder / name
            if not path.is_file():
                problems.append(f"no {name}: a lock needs it")
                continue
            text = re.sub(r"<!--.*?-->", "", path.read_text(), flags=re.DOTALL)
            empty = FIELD.findall(text)
            if empty:
                problems.append(f"{name} has {len(empty)} empty field(s), the first is {empty[0]}")
            if name == "live-demo.md":
                problems.extend(demo_problems(text, project(root).get("state")))
            if name == "completion-bar.md" and len(set(re.findall(r"\bBH-\d{3}\b", text))) < 8:
                problems.append("completion-bar.md lists fewer than eight states of the hero flow")
            if name == "completion-bar.md":
                problems.extend(completion_problems(text, first_value, launch))
            if name == "leverage-map.md":
                problems.extend(ai_tier_problems(text))
        board = bank(root, "taste-board.md")
        if not filled(board):
            problems.append("the taste board is empty: the builder fills it before any visual work is scored")
        else:
            problems.extend(reference_problems(board.read_text()))
    for problem in problems:
        print(f"ideation: {problem}", file=sys.stderr)
    if problems:
        return 1
    domains = {idea["domain"] for idea in ideas.values() if idea["domain"]}
    print(f"ideation ok: {len({name.rsplit('-', 1)[0] for name in ideas})} lists, {len(ideas)} ideas, "
          f"{len(domains)} distinct domains, {len(finalists)} finalist(s)" + (", lock complete" if lock else ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", type=Path, default=Path.cwd(), help="project root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("start")
    p.add_argument("--personal", action="store_true", help="also create the personal taste board and problem bank if missing")
    p = sub.add_parser("seal")
    p.add_argument("--idea", action="append", default=[], help="repeat: one rough idea in the builder's own words")
    p.add_argument("--none", action="store_true", help="the builder has no idea yet (an explicit empty seal)")
    p = sub.add_parser("log")
    p.add_argument("agent", help="idea-diverger, idea-critic, idea-completer or expert-<slug>")
    p.add_argument("--lens", default="")
    p.add_argument("--inputs", required=True, help="the files named in the agent's brief, separated by commas")
    p.add_argument("--output", required=True, help="where its answer is saved")
    p.add_argument("--model", required=True)
    p.add_argument("--effort", required=True)
    p = sub.add_parser("expert")
    p.add_argument("--field", required=True)
    p.add_argument("--role", required=True, help="a job title, never a real person's name")
    p.add_argument("--years", type=int, default=12)
    p.add_argument("--daily", required=True, help="what this person does all day")
    p.add_argument("--measures", required=True, help="what they count as success")
    p.add_argument("--distrusts", required=True, help="what they have learned not to believe")
    p.add_argument("--question", action="append", default=[], help="repeat: what the expert must find out")
    p.add_argument("--source", action="append", default=[], help="repeat: a kind of source this field trusts")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("--lock", action="store_true")
    sub.add_parser("attribution", help="write docs/ATTRIBUTION.md from the locked leverage map")
    args = parser.parse_args(argv)
    root = args.dir.resolve()
    if args.command == "start":
        return start(root, args.personal)
    if args.command == "seal":
        return seal(root, args)
    if args.command == "log":
        return log(root, args)
    if args.command == "expert":
        if not args.source:
            args.source = ["primary sources first: standards, official guidance, published data"]
        return expert(root, args)
    if args.command == "attribution":
        return attribution(root)
    return check(root, args.lock)


if __name__ == "__main__":
    raise SystemExit(main())
