#!/usr/bin/env python3
"""The merge decision, as one pure function so that every rule has a test.

`decide(facts, profile)` returns `merge`, `stack`, `hold`, `wait` or `fix` with its reasons, and the class of the
change: `spine`, `taste` or `leaf`.
It never talks to GitHub: `land.py` gathers the facts and acts on the answer.

Two kinds of reason exist. A floor reason stops every merge, a person's approval
included: a failing check, a draft, tests that never ran on this commit. A doubt is
what the policy is unsure about: size, sensitive paths, a missing or failing lens.
A person can waive a doubt. Nothing waives the floor.

Spine, taste and leaf (spec P0-2, P0-5). `classify` computes the class from the file list and the diff, never from a
label: a change is spine when it touches an intent file (what the product must achieve), adds, edits, deletes or skips
a test tagged with a `BH-` id, or touches a path in `merge.spine_paths` (the classes git revert cannot undo: a schema,
a migration, a cache format, auth, payments, a permission prompt). Answers: an agent "fixes" a failure by editing the
test that pins the behaviour (spec §2.1). A spine change is a doubt under every policy, so it always waits for a
person, with one finding per message and the lens verdicts as advice. A leaf doubt, a failed lens or an open finding and nothing else, goes to the fixer when
`review.leaf_doubt` is `fixer`: the decision is `fix`, never `stack`. Every other doubt on a leaf (the policy
source, the gate files, the file list, the base, a sensitive path, the size, the confidence, a missing lens) still
stacks: those guard the decision itself. Answers: a leaf finding that reaches the human moves the review queue to them
(glendonize L.8, L.16; the v2 eval stacked 9 of 9 pull requests). A taste change (no spine rule fires, a UI file
changed) lands when the taste lens passes, with `report: before/after`; a taste fail or a new screen goes to the builder.
Under a live delegate grant `screen_gap` says when a new screen is cleared, and a taste finding goes to the fixer, then to a fix slice.
Under a live delegate grant the `tests` lens counts, and product code (`drill_files`) that no test pins (`facts["drill"]`)
does not land: it is a fix slice for the test agent.
Revert-and-rerun (spec P1-6): `facts["mutation"]` comes from mutation_check.py. An `unpinned` spine change is a doubt that
asks the builder in the stack message; when `review.mutation` is `required`, a spine change the drill could not test
(`no_drill`, `skipped`) says so in its reasons.

The waiting list (D-095): `docs/agent/waiting-tests.txt` names the `BH-` tests whose code is not written yet. Adding an id
is spine. Taking one off is not when `facts["waiting"]` says land.py proved it; `waiting_change` names every other case.

Weakened checks (D-083): `weakened` reads the diff for a skipped or deleted test, a suppression comment, a stub and an empty
catch. Each is a doubt, so a person can waive it; `auto_on_approve` leaves it to the review.

Constraints (spec P1-13): `facts["constraints"]` comes from `studio.py constraints check`, run by land.py when
`profile.constraints` is not `none` (never in the event state). A `block` and a numbered row with no check
command (`no_check`, Q-004) are floor reasons, a `warn` or an unchecked row (no number) is a note, and a run that did not happen on this commit is a doubt. Answers: a quality bar nobody checks is a wish.

`trunk_gate` is the policy of trunk mode: a leaf slice lands with `land.py commit` and no pull
request, so a pull request that exists carries a sensitive path, and it is decided as under
`stack_on_doubt`.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import shlex
import sys
import unicodedata
from collections import Counter
from typing import Any

POLICIES = ("never", "ask", "auto_on_approve", "auto_on_gates", "stack_on_doubt", "trunk_gate")
STACKING = ("stack_on_doubt", "trunk_gate")  # a doubt parks the pull request for a person and the session moves on
BLOCKING_SEVERITIES = ("medium", "high", "critical")
NEEDS_HUMAN, HUMAN_APPROVED = "needs-human", "human-approved"
# Revert-and-rerun (spec P1-6). An unpinned spine change asks the builder in its stack message.
UNPINNED = ("unpinned: with the change outside the tests reverted, or with a function it adds stubbed to throw, "
            "every test still passes, so nothing pins it")
UNPINNED_QUESTION = "Pin it with a BH- test first, or rule that it lands unpinned?"
NOT_DRILLED = {"no_drill": "revert-and-rerun did not run (no_drill): no test command is set, the change has no part outside the tests, or the drill could not tell",
               "skipped": "revert-and-rerun was skipped: the reverse patch did not apply on the head commit"}
CLASSES = ("spine", "taste", "leaf")
# Self-patch (spec P1-23). Answers: a recurring failure patched in place edits the files that gate every later change.
# A change to the project's own loop is always a sensitive path, under every policy, so it stacks for the builder.
SELF_PATCH = (".claude/**", "scripts/studio/**")
CI_AND_PROJECT = (".github/**", ".product-studio/project.json")  # also stacked under auto_on_approve, which skips the sensitive list
PROJECT_FILE = ".product-studio/project.json"
# D-029 (answer 2b, 2026-12-02): under auto_on_approve a change to the project file lands without the builder only when
# every changed key is one of these leaves and its new value has the shape the writer gives it: the routine state
# studio.py writes in the normal flow. A `*` is one key of any name. Any other change holds: a key added later, a key
# added under one of these sections, a value of another shape, a key removed. `decide` (D- entries) writes
# docs/agent/DECISIONS.md, never this file. The shapes: text, flag (true or false), texts (a list of text), stacking
# (chained or gh-stack), and known texts (a list of text that names no host the base's list does not).
STATE_KEYS = {
    "phase.current": "text",                            # studio.py phase <current> <next>
    "phase.next": "text",                               # studio.py phase <current> <next>
    "audit.due": "flag",                                # studio.py audit --done (set state writes it too, and holds on `state`)
    "audit.reason": "text",                             # studio.py audit --done
    "pin.offered": "flag",                              # studio.py pin, pin --remove, pin --decline
    "pin.accepted": "flag",                             # studio.py pin, pin --remove, pin --decline
    "project.updated_at": "text",                       # every studio.py command that saves, and recompile
    "capabilities.stacking": "stacking",                # studio.py discover --write (set stacking= writes the same key)
    "capabilities.discovered_at": "text",               # studio.py discover --write
    "capabilities.tools.clis.*": "flag",                # studio.py discover --write: one flag per CLI it looks for
    "capabilities.tools.gh_extensions": "texts",        # studio.py discover --write
    "capabilities.tools.project_mcp_servers": "texts",  # studio.py discover --write
    "capabilities.tools.stacking": "stacking",          # studio.py discover --write
    # studio.py discover --write. recompile adds these hosts to profile.isolation.allowed_domains, so a host the base's
    # list does not name is an isolation change and holds; a list that keeps or drops hosts lands.
    "capabilities.tools.registries": "known texts",
}
REGISTRIES = ("capabilities", "tools", "registries")
KNOWN_REGISTRY_HOSTS = 15  # len(KNOWN_REGISTRIES) in studio.py, the only hosts recompile lets reach the allowlist; a test keeps them equal
# The intent layer (spec §2.1): what the product must achieve. A change to one is spine, whatever else the diff holds.
PROOF_DIR = "docs/agent/proof"
NO_ID = "a UI change that names no behaviour: its proof cannot be checked; name the BH- id it serves"
INTENT_FILES = ("docs/agent/BEHAVIORS.md", "docs/agent/CONTRACTS.md", "CONSTRAINTS.md", "GLOSSARY.md",
                ".product-studio/ideation/lock.md")
# The delegate grant (3.10.0): what a live grant clears, per path and per reason (`delegated`). `facts["grant"]` is set by
# land.py only from the base branch's copy of the project file, only when the base is the integration branch. Every other
# doubt stands: findings, confidence, weakened checks, unpinned, taste and size.
TEAM_FILE, DECISIONS_FILE = ".product-studio/team.json", "docs/agent/DECISIONS.md"
CONTRACTS_FILE = "docs/agent/CONTRACTS.md"
# Never cleared, grant or not: the gate, the builder's intent files, agent instructions, secrets, auth and payments.
NEVER_DELEGATED = ("scripts/studio/**", "**/.claude/**", ".product-studio/**", ".github/**", ".mcp.json", "**/lock.md",
                   "**/CONSTRAINTS.md", "**/CLAUDE.md", "**/AGENTS.md", "**/team.json", "**/auth/**", "**/*auth*.*",
                   "**/payment*/**", "**/*payment*.*", "**/billing/**", "**/*billing*.*", "**/*purchase*.*", "**/*storekit*.*",
                   "**/.env*", "**/*.pem", "**/*.p8", "**/*.p12", "**/*.mobileprovision", "**/*secret*", "**/*credential*",
                   "**/.npmrc", "**/.yarnrc*", "**/npm-shrinkwrap.json", "**/.gitattributes")  # what npm or git reads first
# What the loop writes in .product-studio/ itself, and the one file of the builder's it fills in: not held under a grant.
LOOP_FILES = tuple(f".product-studio/{name}.jsonl" for name in ("fix-slices", "runs", "retro-log", "tickets", "questions"))
COMPLETION_BAR = ".product-studio/ideation/completion-bar.md"
BEHAVIORS_FILE = "docs/agent/BEHAVIORS.md"
DELEGATED_INTENT = ("docs/agent/CONTRACTS.md", BEHAVIORS_FILE)
SCHEMA_PATHS = ("**/schema/**", "**/schemas/**", "**/*schema*.*")  # cleared only while no real user data is stored
# What a new screen is judged against under a grant: the builder's taste board and reference design, read from the base
# branch. A change to either is held on every path, as they are what the clearance rests on.
TASTE_BOARD, REFERENCE_DIR = ".product-studio/taste-board.md", ".product-studio/reference"
TASTE_BASIS = (TASTE_BOARD, REFERENCE_DIR, f"{REFERENCE_DIR}/**")
SCREENSHOT = re.compile(r"(.+)-(phone|desktop)\.(?:png|jpe?g|webp)", re.IGNORECASE)
# Dependencies: npm only. Every other ecosystem stays held.
NPM_FILES = ("package.json", "package-lock.json")
NPM_REGISTRY = "https://registry.npmjs.org"
NPM_NAME = re.compile(r"(@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")  # as studio.py checks the grant's list
EXACT_VERSION = re.compile(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?")
DEPENDENCY_KEYS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")
LICENSES = ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "0BSD", "CC0-1.0", "Unlicense")
MIN_AGE_DAYS = 14
# A behaviour tag: `BH-012` in a comment above a test or in its description, `BH012` or `BH_012` in its name.
BH_TAG = re.compile(r"(?<![A-Z])BH[-_]?(\d{3})(?!\d)")
# The first line of a test, per stack: Swift Testing, JUnit and Kotlin; XCTest and Go; Python; Rust; JavaScript.
# The waiting list (D-095): the BH- ids of a phase whose tests are written and whose code is not. A listed test runs and
# must fail. The change that builds one takes its id off; that alone is not spine when land.py proved it (`waiting`).
WAITING_FILE = "docs/agent/waiting-tests.txt"
WAITING_NAME = "waiting-tests"
WAITING_ID = re.compile(r"BH-\d{3}")
# What decides how every test runs, outside or beside the test folders. With an id off the list, a change here is a person's:
# a fixture or a plugin can stand in for the code that is not there (the security review of 3.11.0).
TEST_SETUP = re.compile(r"(?:^|/)(?:conftest\.py|pytest\.ini|tox\.ini|setup\.cfg|pyproject\.toml|[^/]*\.(?:config|setup)\.[^/]+"
                        r"|[^/]*(?:set-?up[-_.]?tests?|tests?[-_.]?set-?up)[^/]*|(?:fixtures|testdata|__mocks__)/.+)$", re.IGNORECASE)
PROVED = "proved"
WAITING_UNPINNED = "{ids} left the waiting list, and revert-and-rerun does not say pinned ({status}): a test must fail without the code"
TEST_START = re.compile(r"\s*(?:@(?:Parameterized)?Test\b|(?:[\w@]+\s+)*func\s+[Tt]est\w*\s*\(|(?:async\s+)?def\s+test\w*\s*\("
                        r"|#\[(?:\w+::)?test\]|(?:it|test|specify|xit|xtest|fit)(?:\.\w+)*\s*\()")
HEADER = ("//", "#", "/*", "*", "@", "--")  # a comment or an attribute above a test belongs to that test
ATTRIBUTE = ("@", "#[")
CLOSERS = ("}", ")", "]")
SKIP = re.compile(r"XCTSkip|\.disabled\b|@Disabled|@Ignore|\.skip\b|\bx(?:it|test)\s*\(|mark\.skip|unittest\.skip|#\[ignore\]|\.Skip\(")

# A change that weakens the checks (D-083). Answers: an agent gets to green by skipping a test or silencing a checker.
# The same test paths as mutation_check.py TEST_PATH; a test keeps them equal.
TEST_PATH = re.compile(r"(?:^|/)(?:[Tt]ests?|__tests__|[Ss]pecs?|[^/]*Tests)/"
                       r"|(?:^|/)(?:test_[^/]*\.py|[^/]*_test\.\w+|[^/]*Tests?\.(?:swift|kt|java)|[^/]*\.(?:test|spec|cy)\.\w+)$")
LOCK_PATH = re.compile(r"(?:^|/)(?:package-lock\.json|[^/]*\.lock|[^/]*\.lockb|pnpm-lock\.yaml|Package\.resolved|go\.sum|npm-shrinkwrap\.json)$")
CODE_PATH = re.compile(r"\.(?:swift|m|mm|h|c|cc|cpp|py|js|jsx|mjs|cjs|ts|tsx|vue|svelte|go|rs|kt|kts|java|rb|php|cs|dart|sh)$")
# A focused test switches every other one off: in its file (Jest, Vitest) or in the whole run (Playwright, Jasmine).
FOCUSED = re.compile(r"\b(?:it|test|specify|describe|context|suite)(?:\.\w+)*\.only\b|(?<![\w.])(?:fit|fdescribe|fcontext)\s*\(")
# The name a test is known by: a function's name or a quoted title.
TITLE = re.compile(r"\b(?:def|func|fn)\s+(\w+)|\b(?:it|test|specify|xit|xtest|fit)(?:\.\w+)*\s*\(\s*([\"'`])((?:\\.|(?!\2).)*)\2", re.S)
SKIPPED = re.compile(FOCUSED.pattern + r"|XCTSkip|XCTExpectFailure|withKnownIssue|@(?:Test|Suite)\b.*\.disabled\b|^\s*\.disabled\(\s*(?:\"|if:|\))|\.enabled\(\s*if:\s*false"
                     r"|\b(?:it|test|describe)\.(?:todo|fixme)\b|\bthis\.skip\(|@Disabled\b|@Ignore\b|\b(?:it|test|describe|context|suite)\.skip\b|\bx(?:it|test|describe)\s*\("
                     r"|\bmark\.(?:skip|xfail)|\bunittest\.(?:skip|expectedFailure)|\bpytest\.skip|\.skipTest\s*\(|#\[ignore|\bt\.Skip")
SUPPRESSED = re.compile(r"swiftlint:disable|eslint-disable|@ts-(?:ignore|nocheck|expect-error)|biome-ignore|#\s*(?:(?:flake8|ruff):\s*)?noqa|#\s*pyright:\s*ignore|shellcheck disable=|#\s*type:\s*ignore"
                        r"|pylint:\s*disable|(?:istanbul|c8|v8) ignore|pragma:\s*no cover|nosemgrep|#\s*nosec|gitleaks:allow|//\s*nolint"
                        r"|@SuppressWarnings|@Suppress\(|#!?\[allow\(|rubocop:disable", re.IGNORECASE)
STUB = re.compile(r"raise NotImplementedError|new NotImplementedException|(?:fatalError|panic|new Error)\s*\(\s*[\"'`](?:not (?:yet )?implemented|todo)"
                  r"|^\s*(?:return\s+)?TODO\(|\b(?:todo|unimplemented)!\(", re.IGNORECASE)
# What the revert-and-rerun drill reverts under a delegate grant (3.10.0): code a test can pin. Every language a logic
# change would be written in, whatever its case; markup, data and style sheets are not drilled.
PRODUCT_CODE = re.compile(CODE_PATH.pattern + r"|\.(?:mts|cts|cxx|hpp|bash|ps1|astro|sql|scala|exs?|lua|clj|elm|zig|sol)$",
                          re.IGNORECASE)
# Looks only, in an interface file: the quoted value of a class or style attribute, or a whole styling modifier line with
# plain arguments. No call, closure or interpolation fits either.
STYLE_VALUE = re.compile(r"""(^\s*|<[A-Za-z][\w.:-]*(?:\s+[\w:-]+(?:=(?:"[^"<>]*"|'[^'<>]*'))?)*?\s+)(class|className|style)="""
                         r"""("[^"{}<>$\\]*"|'[^'{}<>$\\]*')""")  # in a tag or on its own line: a variable of that name is code
SWIFT_STYLE = re.compile(r"\s*\.(?:padding|font|fontWeight|foregroundStyle|foregroundColor|background|tint|opacity|cornerRadius|shadow"
                         r"|lineSpacing|multilineTextAlignment|frame)\([\w\s.:,-]*\)\s*")
# A whole-line comment. `//go:`, `//export`, a shebang and `#[` change what runs, and `*/` can close a block comment
# and run the rest of the line, so they count as code.
HASH_COMMENT, SLASH_COMMENT = re.compile(r"\s*#(?![!\[])"), re.compile(r"\s*//(?!go:|export\b)(?!.*\*/)")
# A comment or a string, whichever opens first, so a quote in a comment opens no string and `//` in a string no comment.
STRINGS = r'"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|`(?:\\.|[^\\`])*`'
HASH_STRING = re.compile(r"#[^\n]*|(" + STRINGS + r"""|"(?:\\.|[^\\"\n])*"|'(?:\\.|[^\\'\n])*')""")
SHELL_STRING = re.compile(r"(?<![$\w{])#[^\n]*|(" + STRINGS + r"""|"(?:\\.|[^\\"])*"|'[^']*')""")  # quotes may span lines
SLASH_STRING = re.compile(r"//[^\n]*|/\*.*?(?:\*/|\Z)|(" + STRINGS + r"""|"(?:\\.|[^\\"\n])*"|'(?:\\.|[^\\'\n])*')""", re.DOTALL)
DRILL = "no test pins the product code (revert-and-rerun under the delegate grant: {status}): the test agent writes one that fails without it"
EMPTY_CATCH = re.compile(r"\bcatch\b[^{}]*\{\s*\}|^\s*except\b.*:\s*pass\s*$")
CATCH_OPEN, EXCEPT_OPEN = re.compile(r"\bcatch\b[^{}]*\{\s*$"), re.compile(r"^\s*except\b.*:\s*$")


GRANT_SCOPES = ("integration", "release")
PRODUCTION_DAYS = 14  # the longest grant in production, from the day it was given (D-105)


def live_grant(state: str, profile: Any, now: dt.datetime) -> dict[str, Any] | None:
    """The delegate grant while it holds, else None. studio.py has the same function; a test keeps them equal."""
    grant = profile.get("delegate") if isinstance(profile, dict) else None
    if state not in ("event", "prototype", "production") or not isinstance(grant, dict):
        return None
    if grant.get("state", "" if state == "production" else state) != state:  # it ends with the state it was given in
        return None
    try:
        until, start = (dt.datetime.fromisoformat(str(grant.get(key, grant.get("until"))).replace("Z", "+00:00")) for key in ("until", "from"))
    except ValueError:
        return None
    if state == "production" and ("from" not in grant or grant.get("scope") != "integration" or start.tzinfo is None or until.tzinfo is None
                                  or start > now or until - start > dt.timedelta(days=PRODUCTION_DAYS)):
        return None
    cap = grant.get("paid_cap_usd")
    if until.tzinfo is None or until <= now or type(cap) not in (int, float) or not 0 <= cap < float("inf"):
        return None
    lists = (grant.get("packages"), grant.get("domains"))
    if grant.get("scope", "integration") not in GRANT_SCOPES:
        return None
    return grant if all(isinstance(items, list) and all(isinstance(item, str) for item in items) for items in lists) else None


def promotes(grant: dict[str, Any] | None) -> bool:
    """Whether the checkpoint may move the release branch under this grant: only when its scope says so (3.12.0)."""
    return bool(grant) and grant.get("scope", "integration") == "release"


def old_grant(grant: dict[str, Any], state: str, release: str) -> str:
    """What to say, once, of a grant that names no scope (given before 3.12.0): it promoted, and since 3.13.0 it does
    not (D-105). Empty for any other. studio.py has the same function; a test keeps them equal."""
    if "scope" in grant:
        return ""
    wide = shlex.join(["delegate", "on", "--until", str(grant["until"]), "--paid-cap", f"{grant['paid_cap_usd']:g}",
                       "--packages", ",".join(grant["packages"]), "--domains", ",".join(grant["domains"]), "--scope", "release"])
    return (f"This grant names no scope: before 3.13.0 it moved `{release}`, and now `{release}` waits for you, `land.py promote`. "
            f"To give that back: `python3 scripts/studio/studio.py {wide}`."
            + (f" Judges open `{release}`: promote before you submit." if state == "event" else ""))


def glob_match(path: str, pattern: str) -> bool:
    regex = re.escape(pattern).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    return re.fullmatch(regex, path, re.IGNORECASE) is not None


def matching(paths: list[str], patterns: list[str]) -> list[str]:
    return sorted(path for path in paths if any(glob_match(path, pattern) for pattern in patterns))


def finding_path(path: Any) -> str:
    """A finding's path as the file list writes it: a leading "./" and a trailing ":line" or ":line:column" removed,
    nothing else. Answers: a dot-file judged outside the diff would stop its lens failing (D-004 must never merge a change)."""
    return re.sub(r":\d+(?::\d+)?$", "", re.sub(r"^(?:\./)+", "", str(path)))


def current_verdicts(facts: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """One verdict per lens, and only those earned on this exact commit."""
    return {item["lens"]: item for item in facts.get("verdicts", []) if item.get("sha") == facts.get("head")}


def fixer_route(review: dict[str, Any]) -> bool:
    """A leaf doubt goes to the fixer. An older project file says `verifier_fixer` (studio.py LEAF_DOUBT_ALIASES)."""
    return review.get("leaf_doubt") in ("fixer", "verifier_fixer")


def round_limit(review: dict[str, Any]) -> int:
    """The fixer rounds a project allows: 2 by default, at most 3 (D-075; studio.py FIXER_ROUNDS_MAX). The project file is read
    here as it is, so a value studio.py would refuse is bounded here too, and so it is in verdict.py project_limit."""
    value = review.get("fixer_rounds")
    return min(value, 3) if type(value) is int and value >= 0 else 2


def product_lines(diff_text: str) -> int:
    """The changed lines a reviewer reads as product: no test, no document, no lock file. What the size stop before the first
    lens counts (D-105); `decide` still counts every line."""
    return sum(mark in "+-" for item in diff_files(diff_text)
               if not (TEST_PATH.search(item["path"]) or is_document(item["path"]) or LOCK_PATH.search(item["path"])) for mark, _ in item["lines"])


def split_first(diff_text: str, merge_rules: dict[str, Any]) -> str:
    """Why no lens reads this change yet, or empty."""
    size, limit = product_lines(diff_text), int(merge_rules.get("max_diff_lines", 400))
    return (f"{size} changed lines of product code, over the limit of {limit}: split it before the first lens. Each part is one "
            "behaviour with its test, and lands on its own") if size > limit else ""


def near(item: dict[str, Any], other: dict[str, Any]) -> bool:
    """The same place: the same file, and lines a fix can have moved. A finding with no line is the whole file."""
    lines = [found.get("line") for found in (item, other)]
    return bool(item.get("path")) and finding_path(item["path"]) == finding_path(other.get("path") or "") \
        and (not all(type(line) is int for line in lines) or abs(lines[0] - lines[1]) <= 10)


def in_the_fix(item: dict[str, Any], fix_lines: dict[str, Any]) -> bool:
    """Whether the finding points at what the fixes changed. One that names no file is taken as theirs: it may block."""
    if not item.get("path"):
        return True
    spans = fix_lines.get(finding_path(item["path"]))
    return spans is not None and (type(item.get("line")) is not int or any(start - 3 <= item["line"] <= end + 3 for start, end in spans))


def after_round_one(facts: dict[str, Any], blocking: list[Any]) -> tuple[list[Any], list[Any], list[dict[str, Any]], list[Any]]:
    """(what blocks, what of it no second reader has read, what becomes a fix slice, what failed twice in one place) (D-105).
    Answers: in a builder's web project about nine in ten findings after the first round were medium, and one pull request took
    twelve rounds. A high security finding blocks at once, always. land.py gives `earlier` (each lens's findings of the rounds
    before) and `fix_lines`; without them, or for a lens that had not read this change, everything blocks as in round 1."""
    earlier, lines = facts.get("earlier"), facts.get("fix_lines")
    if not isinstance(earlier, dict) or not isinstance(lines, dict):
        return blocking, [], [], []
    blocks, unread, later, twice = [], [], [], []
    for found in blocking:
        lens, _, item = found
        before = [other for other in earlier.get(lens, []) if near(item, other)]
        same = any(other["summary"] == item["summary"] for other in earlier.get(lens, []))  # said again, flag or no flag
        high, why = item.get("severity") in ("high", "critical"), ""
        if (lens == "security" and high) or lens not in earlier or same or (item.get("open") is True and (high or earlier[lens])):
            pass
        elif not str(item.get("steps") or "").strip():
            why = "found after round 1, with no input or steps that show it"
        elif not high and not in_the_fix(item, lines):
            why = "medium, found after round 1 in code round 1 had read"
        elif item.get("second") == "pass":
            why = "a second reader followed the steps and did not see it"
        elif item.get("second") != "fail":
            unread.append(found)
        if why:
            later.append({"lens": lens, **item, "why": why})
            continue
        blocks.append(found)
        if before:
            twice.append(found)
    return blocks, unread, later, twice


LIGHT = ("event", "prototype")  # one fixer round, then a medium finding is a fix slice (D-105)


def put_off(state: str, change: str, spent: bool, blocking: list[Any]) -> tuple[list[Any], list[dict[str, Any]], bool]:
    """(what still blocks, the medium findings that become fix slices, whether one of them was left after the last round).
    A missing test takes no round, unless it is about the hero flow, or in production the change is spine."""
    blocks, later, left = [], [], False
    for found in blocking:
        lens, _, item = found
        hero = item.get("hero") is True or re.search(r"\bBH-001\b|\bhero\b", str(item.get("summary")), re.IGNORECASE)
        absent = item.get("missing_test") is True and (not hero if state in LIGHT else state == "production" and change != "spine")
        if item.get("severity") != "medium" or not (absent or (state in LIGHT and spent)):
            blocks.append(found)
            continue
        left = left or not absent
        later.append({"lens": lens, **item, "why": "a missing test is a fix slice, never a round" if absent
                      else f"medium, open after the last fixer round: in this state ({state}) it lands and the report counts it"})
    return blocks, later, left


def required_lenses(profile: dict[str, Any], files: list[str], grant: Any = None) -> list[str]:
    """The profile's lenses, taste only when a file is UI. Under a live grant the tests lens counts too: nothing is
    rewritten, so the project's own list is back when the grant ends."""
    ui_files = matching(files, profile.get("merge", {}).get("ui_paths", []))
    listed = list(profile.get("review", {}).get("lenses", []))
    if grant and "tests" not in listed:
        listed.append("tests")
    return [lens for lens in listed if lens != "taste" or ui_files]


def shebang(item: dict[str, Any]) -> bool:
    """A file with no extension that is a script: its first line, at either side, is `#!`."""
    firsts = [next((text for mark, text in item["lines"] if mark in marks), "") for marks in (" -", " +")]
    return "." not in item["path"].rpartition("/")[2] and any(text.startswith("#!") for text in firsts)


def long_strings(lines: list[tuple[str, str]], marks: str, pattern: re.Pattern[str]) -> list[str]:
    """The strings that span lines on one side of a diff: a line of one that reads as a comment is still its text."""
    text = "\n".join(line for mark, line in lines if mark in marks)
    return [found for found in (match.group(1) for match in pattern.finditer(text)) if found and "\n" in found]


def looks_only(item: dict[str, Any], ui_paths: list[str]) -> bool:
    """True when one file of a diff changes nothing a test could pin: comments and blank lines, or, in an interface file,
    styling values. The old and the new file are compared whole and in order, so a moved line is a change."""
    path = item["path"].lower()
    ui = bool(matching([item["path"]], list(ui_paths)))
    shell = path.endswith((".sh", ".bash", ".ps1", ".rb")) or shebang(item)
    comment = HASH_COMMENT if shell or path.endswith(".py") else SLASH_COMMENT
    strings = SHELL_STRING if shell else HASH_STRING if path.endswith(".py") else SLASH_STRING
    if long_strings(item["lines"], " -", strings) != long_strings(item["lines"], " +", strings):
        return False

    def kept(marks: str) -> list[str]:
        found = []
        for mark, text in item["lines"]:
            if mark not in marks or not text.strip() or comment.match(text):
                continue
            if ui and path.endswith(".swift") and SWIFT_STYLE.fullmatch(text):
                continue
            if ui and path.endswith((".tsx", ".jsx", ".vue", ".svelte")):
                text = STYLE_VALUE.sub(r'\1\2=""', text)
            found.append(text.rstrip())
        return found
    return not item["binary"] and kept(" -") == kept(" +")


def is_document(path: str) -> bool:
    return path.endswith(".md") or (path.startswith("docs/") and not CODE_PATH.search(path))


def drill_files(files: list[str], diff_text: str, ui_paths: list[str]) -> list[str]:
    """The product code this change holds, which a test must pin while a delegate grant is live. A file the diff does not
    show counts."""
    parsed = diff_files(diff_text)

    def drilled(path: str) -> bool:
        shown = [item for item in parsed if item["path"] == path]  # a type change shows twice
        code = PRODUCT_CODE.search(path) or any(shebang(item) for item in shown)
        return bool(code) and (not shown or not all(looks_only(item, ui_paths) for item in shown))
    return sorted(path for path in files if not TEST_PATH.search(path) and drilled(path))


def named(label: str, items: list[str]) -> str:
    return f"{label}: {', '.join(items[:5])}" + (" and more" if len(items) > 5 else "")


def header_path(header: str) -> str:
    """The path of a `diff --git a/P b/P` line, the same on both sides with --no-renames: what names a file that has no
    `---` and `+++` lines (empty, mode only, binary)."""
    rest = header[len("diff --git "):]
    quoted = rest.startswith('"')
    size = (len(rest) - (9 if quoted else 5)) // 2
    return rest[3 if quoted else 2:][:size]


def diff_files(diff_text: str) -> list[dict[str, Any]]:
    """Each file of a unified git diff: its path, whether it was added or deleted, and its lines as (mark, text).
    A hunk starts with the mark `@`, so a test never runs across two hunks."""
    found: list[dict[str, Any]] = []
    in_hunk = False
    # Lines end at a line feed only: a file may hold a carriage return, a form feed or another line separator in front of
    # words that read as a diff's own header, which would hide every line after them.
    for line in diff_text.split("\n"):
        line = line.removesuffix("\r")
        if line.startswith("diff --git "):
            found.append({"path": header_path(line), "added": False, "deleted": False, "binary": False, "lines": []})
            in_hunk = False
        elif not found:
            continue
        elif not in_hunk and line.startswith(("Binary files ", "GIT binary patch")):
            found[-1]["binary"] = True
        elif line.startswith("@@"):
            found[-1]["lines"].append(("@", ""))
            in_hunk = True
        elif in_hunk and line[:1] in (" ", "+", "-"):
            # A lone carriage return ends a line for Python and JavaScript: what follows it is a line of the file too.
            found[-1]["lines"] += [(line[0], part) for part in line[1:].split("\r")]
        elif not in_hunk and line.startswith(("--- ", "+++ ")):
            path = line[4:].strip().strip('"')
            if path == "/dev/null":
                found[-1]["added" if line.startswith("---") else "deleted"] = True
            elif not found[-1]["path"] or line.startswith("+++"):
                found[-1]["path"] = path[2:] if path[:2] in ("a/", "b/") else path
    return [item for item in found if item["path"]]


def unread(files: list[str], diff_text: str) -> list[str]:
    """The changed files whose lines this diff does not show: a change the classifier would judge blind."""
    shown = {item["path"] for item in diff_files(diff_text) if not item["binary"]}
    return sorted(set(files) - shown)


def new_files(diff_text: str) -> list[str]:
    return sorted(item["path"] for item in diff_files(diff_text) if item["added"])


def indent(text: str) -> int:
    expanded = text.expandtabs(4)
    return len(expanded) - len(expanded.lstrip())


def tags(lines: list[tuple[str, str]]) -> list[str]:
    return sorted({f"BH-{number}" for _, text in lines for number in BH_TAG.findall(text)})


def decorator_start(lines: list[tuple[str, str]], last: int, floor: int) -> int | None:
    """The first line of a decorator that spans lines and ends at `last`, such as a multi-line
    `@pytest.mark.parametrize(...)`, or None when `last` does not close one."""
    depth = 0
    for index in range(last, floor - 1, -1):
        mark, text = lines[index]
        if mark == "@":
            return None
        depth += sum(text.count(c) for c in ")]}") - sum(text.count(c) for c in "([{")
        if depth <= 0:
            return index if depth == 0 and index < last and text.strip().startswith("@") else None
    return None


def test_blocks(lines: list[tuple[str, str]]) -> list[tuple[int, int]]:
    """The tests in one file's diff lines, as (first, end). A test starts at the comments and attributes above its
    first line, a decorator that spans lines included, and ends before the next line at its own indent that is not
    a closing bracket."""
    blocks: list[tuple[int, int]] = []
    for start, (mark, text) in enumerate(lines):
        if mark == "@" or not TEST_START.match(text) or (blocks and start < blocks[-1][1]):
            continue
        first, floor = start, (blocks[-1][1] if blocks else 0)
        while first > floor and lines[first - 1][0] != "@":
            above = lines[first - 1][1].strip()
            if not above or above.startswith(HEADER):
                first -= 1
                continue
            opened = decorator_start(lines, first - 1, floor)
            if opened is None:
                break
            first = opened
        while not lines[first][1].strip():
            first += 1
        base, body, end = indent(text), not text.strip().startswith(ATTRIBUTE), start + 1
        while end < len(lines) and lines[end][0] != "@":
            stripped = lines[end][1].strip()
            if stripped and indent(lines[end][1]) <= base:
                if not body:  # the attribute's own declaration line, such as `func` under `@Test`
                    body = not stripped.startswith(ATTRIBUTE)
                elif not stripped.startswith(CLOSERS):
                    break
            end += 1
        blocks.append((first, end))
    return blocks


def test_name(lines: list[tuple[str, str]], first: int, end: int) -> tuple[str, str]:
    """(the mark of the block's first test line, the name the test is known by)."""
    start = next((index for index in range(first, end) if TEST_START.match(lines[index][1])), first)
    found = TITLE.search("\n".join(text for _, text in lines[start:end]))
    return lines[start][0], (found.group(1) or found.group(3)) if found else lines[start][1].strip()


def adds_only(lines: list[tuple[str, str]], first: int, end: int) -> bool:
    """A test block that changes nothing that was there: blank lines aside, each line is added (git may keep a closing
    bracket in place), under a name that no test in the file already has, which would replace it in Python."""
    block = [(mark, text) for mark, text in lines[first:end] if text.strip()]
    if all(mark == " " for mark, _ in block):
        return True
    if not all(mark == "+" or (mark == " " and text.strip().startswith(CLOSERS)) for mark, text in block):
        return False
    there = {name for mark, name in (test_name(lines, *found) for found in test_blocks(lines)) if mark != "+"}
    mark, name = test_name(lines, first, end)
    return mark != "+" or name not in there


def tagged_changes(item: dict[str, Any]) -> list[tuple[bool, str]]:
    """Each way this file's diff changes a `BH-` tagged test, as (it only adds, why). A changed line inside a tagged test
    counts, and so does one outside every test (setup, helpers, a skip for the whole file) in a file that holds a
    tagged test. A tag that no recognised test owns (on a group such as `describe('BH-012 ...')` or `@Suite("BH-012")`,
    or above a test this check cannot parse) makes any changed line in the file count: the precision stops where it is
    unsure. In a new file everything is an addition."""
    if item["path"].endswith(".md") or item["path"] == WAITING_FILE:  # waiting_change judges the list
        return []
    lines = item["lines"]
    blocks = test_blocks(lines)
    owner = {index: tags(lines[first:end]) for first, end in blocks for index in range(first, end)}
    unowned = tags([line for index, line in enumerate(lines) if index not in owner])
    changed = any(mark in "+-" and text.strip() for mark, text in lines)
    if unowned and changed:
        return [(item["added"], f"edits {item['path']}, which holds {', '.join(unowned)} outside any test this check recognises")]
    if not any(owner.values()):
        return []
    found: list[tuple[bool, str]] = []
    if any(mark == "+" and FOCUSED.search(text) for mark, text in lines):
        found.append((False, f"focuses a test in {item['path']}, which switches the tagged ones off"))
    named_tests = [(test_name(lines, first, end), bool(tags(lines[first:end]))) for first, end in blocks]
    tagged_names = {name for (mark, name), tagged in named_tests if tagged and mark != "+"}
    if any(mark == "+" and not tagged and name in tagged_names for (mark, name), tagged in named_tests):
        found.append((False, f"redefines a tagged test in {item['path']} under the same name"))
    for first, end in blocks:
        block = lines[first:end]
        ids = tags(block)
        if not ids or all(mark == " " for mark, _ in block):
            continue
        marks = {mark for mark, _ in block}
        start = next(mark for mark, text in block if TEST_START.match(text))
        verb = ("deletes" if item["deleted"] or (start == "-" and "+" not in marks) else
                "adds" if start == "+" and "-" not in marks else
                "skips" if any(mark == "+" and SKIP.search(text) for mark, text in block) else "edits")
        found.append((item["added"] or adds_only(lines, first, end), f"{verb} a test tagged {', '.join(ids)} in {item['path']}"))
    shared = [index for index, (mark, text) in enumerate(lines) if mark in "+-" and text.strip() and index not in owner]
    if shared:
        ids = sorted({tag for found in owner.values() for tag in found})
        found.append((item["added"], f"edits code outside the tests in {item['path']}, which holds tests tagged {', '.join(ids)}"))
    return found


def tagged_test_change(item: dict[str, Any]) -> str:
    """Why this file's diff changes a `BH-` tagged test, or empty."""
    return next((why for _, why in tagged_changes(item)), "")


def left_waiting(diff_text: str) -> list[str]:
    """The ids this change takes off the waiting list."""
    return sorted({text for item in diff_files(diff_text) if item["path"] == WAITING_FILE
                   for mark, text in item["lines"] if mark == "-" and WAITING_ID.fullmatch(text)})


def waiting_change(files: list[str], diff_text: str, proof: dict[str, str]) -> list[str]:
    """Why a change around the waiting list is spine; empty when it touches none of it, or only takes ids off and each is
    proved. The list only gets shorter without a person: an added id, or a test that stops running, would hide a failure."""
    parsed = diff_files(diff_text)
    reasons = []
    readers = [item["path"] for item in parsed if item["path"] not in (WAITING_FILE, *LOOP_FILES) and not item["path"].endswith(".md")
               and any(WAITING_NAME in text for _, text in item["lines"])]
    if readers:
        reasons.append(named("a file that reads the waiting list changes", readers))
    folded = lambda path: unicodedata.normalize("NFD", path).casefold()  # noqa: E731
    twins = [path for path in sorted({*files, *(item["path"] for item in parsed)}) if path != WAITING_FILE and folded(path) == folded(WAITING_FILE)]
    if twins:  # on a disk that ignores case it is checked out over the list
        reasons.append(named("a file has the waiting list's name but for its case", twins))
    if WAITING_FILE not in files and all(item["path"] != WAITING_FILE for item in parsed):
        return reasons
    found = [item for item in parsed if item["path"] == WAITING_FILE]
    lines = [line for item in found for line in item["lines"] if line[0] != "@"]
    changed = [(mark, text) for mark, text in lines if mark in "+-"]
    if len(found) != 1 or found[0]["binary"] or found[0]["added"] or found[0]["deleted"] or not changed:
        return reasons + ["the waiting list is added, deleted or not readable in the diff"]
    if any(mark == "+" or not WAITING_ID.fullmatch(text) for mark, text in changed):
        return reasons + ["the waiting list changes in another way than losing whole ids"]
    gone, left = left_waiting(diff_text), "\n".join(text for mark, text in lines if mark == " ")
    reasons += [f"{item} is still on the waiting list" for item in gone if item in left]
    helpers = [item["path"] for item in parsed if TEST_SETUP.search(item["path"])
               or (TEST_PATH.search(item["path"]) and not test_blocks(item["lines"]))]
    if helpers:
        reasons.append(named("an id leaves the waiting list together with test setup or a test file that holds no test", helpers))
    reasons += [f"{item} left the waiting list and that is not proved: {proof.get(item) or 'nothing ran'}" for item in gone if proof.get(item) != PROVED]
    return reasons


def classify(files: list[str], diff_text: str, merge_rules: dict[str, Any],
             cleared: dict[str, set[str]] | None = None, proof: dict[str, str] | None = None) -> tuple[str, list[str]]:
    """`spine`, `taste` or `leaf`, with the reasons. Pure: from the file list, the diff and `profile.merge` (with the
    team's spine paths added). Nothing an agent labels changes it. `cleared` is what `delegated` took out, `proof` what
    land.py's put-back run says of each id that left the waiting list."""
    cleared = cleared or {}
    parsed = diff_files(diff_text)
    files = sorted(set(files) | {item["path"] for item in parsed})
    reasons: list[str] = []
    intent = [path for path in files if path in INTENT_FILES and path not in cleared.get("intent", ())]
    if intent:
        reasons.append(named("intent files touched", intent))
    reasons += [found for found in (tagged_test_change(item) for item in parsed if item["path"] not in cleared.get("tagged", ())) if found][:5]
    reasons += waiting_change(files, diff_text, proof or {})
    touched = [path for path in matching(files, list(merge_rules.get("spine_paths", []))) if path not in cleared.get("paths", ())]
    if touched:
        reasons.append(named("spine paths touched", touched))
    if reasons:
        return "spine", reasons
    ui = matching(files, list(merge_rules.get("ui_paths", [])))
    if ui:
        return "taste", [named("UI changed", ui)]
    return "leaf", []


def empty_catches(lines: list[tuple[str, str]]) -> int:
    """Catch blocks this change leaves with nothing in them. A comment that says why is something: it is not counted."""
    found = 0
    for start, (mark, text) in enumerate(lines):
        if mark not in " +":
            continue
        if EMPTY_CATCH.search(text):
            found += mark == "+"
            continue
        closes = "}" if CATCH_OPEN.search(text) else "pass" if EXCEPT_OPEN.match(text) else ""
        if not closes:
            continue
        for end in range(start + 1, len(lines)):
            if lines[end][0] == "@":
                break
            if lines[end][0] in "-m" or not lines[end][1].strip():
                continue
            body = lines[end][1].strip()
            if (body.startswith("}") if closes == "}" else body == "pass") and any(m in "+-m" for m, _ in lines[start:end + 1]):
                found += 1
            break
    return found


def settle(files: list[dict[str, Any]]) -> list[list[tuple[str, str]]]:
    """Each file's lines with the moved ones settled: an added line that was removed elsewhere reads as context (" "), and
    the line it came from as "m". Pairs are made inside a file first, then across files, each line once."""
    lines = [list(item["lines"]) for item in files]

    def pair(group: list[list[tuple[str, str]]]) -> None:
        count = lambda sign: Counter(text.strip() for own in group for mark, text in own if mark == sign)  # noqa: E731
        moved = count("+") & count("-")
        left = {"+": Counter(moved), "-": Counter(moved)}
        for own in group:
            for index, (mark, text) in enumerate(own):
                if mark in "+-" and left[mark][text.strip()]:
                    left[mark][text.strip()] -= 1
                    own[index] = (" " if mark == "+" else "m", text)

    for own in lines:
        pair([own])
    pair(lines)
    return lines


def weakened(diff_text: str) -> list[str]:
    """What this change does to the checks themselves: a test skipped or gone, a checker silenced, a stub, an empty catch.
    Only what the change adds counts. A line that only moved, inside a file or between files, is not a change."""
    parsed = [item for item in diff_files(diff_text) if CODE_PATH.search(item["path"])]
    reasons: dict[str, list[str]] = {}
    for item, lines in zip(parsed, settle(parsed)):
        path = item["path"]
        plus, minus = ([text for mark, text in lines if mark == sign] for sign in "+-")
        hits = lambda pattern, texts: sum(1 for text in texts if pattern.search(text))  # noqa: E731
        test = TEST_PATH.search(path)
        if test:
            if hits(SKIPPED, plus) > hits(SKIPPED, minus):
                reasons.setdefault("a test is skipped", []).append(path)
            if hits(TEST_START, minus) > hits(TEST_START, plus):
                reasons.setdefault("a test is deleted", []).append(path)
        else:
            abstract = lambda at: any("abstractmethod" in text for _, text in lines[max(0, at - 6):at])  # noqa: E731
            if any(mark == "+" and STUB.search(text) and not ("NotImplementedError" in text and abstract(at)) for at, (mark, text) in enumerate(lines)):
                reasons.setdefault("unfinished code (a stub)", []).append(path)
            if empty_catches(lines):
                reasons.setdefault("an error is caught and dropped (an empty catch)", []).append(path)
        # A test of a wrong type needs @ts-expect-error, and that one fails by itself once the error is gone.
        silent = [text for text in plus if not (test and "@ts-expect-error" in text)]
        if hits(SUPPRESSED, silent) > hits(SUPPRESSED, minus):
            reasons.setdefault("a checker is silenced (a suppression comment)", []).append(path)
    return [named(what, sorted(paths)) for what, paths in reasons.items()]


def hero_ids(behaviors: str) -> list[str]:
    """The BH- ids whose block in BEHAVIORS.md says `- Hero: yes`, and BH-001, value on first launch, always (D-007)."""
    found = []
    for block in re.split(r"(?m)^## (?=BH-\d)", behaviors)[1:]:
        if block.split()[0] == "BH-001" or re.search(r"(?mi)^- Hero:\s*yes\b", block):
            found.append(block.split()[0])
    return found


HERO_RULE = ("BEHAVIORS.md says `- Hero: no` for BH-001: BH-001 is value on first launch, hero by rule in prototype and "
             "production, so its block says `- Hero: yes` (D-013)")


def hero_rule(behaviors: str) -> str:
    """HERO_RULE when the BH-001 block of BEHAVIORS.md says `- Hero: no`, else "". A block with no Hero line is no problem."""
    for block in re.split(r"(?m)^## (?=BH-\d)", behaviors)[1:]:
        if block.split()[0] == "BH-001" and re.search(r"(?mi)^- Hero:\s*no\b", block):
            return HERO_RULE
    return ""


def ui_flows(files: list[str], diff_text: str, text: str, behaviors: str, mode: str, ui_paths: list[str]) -> dict[str, bool]:
    """UI proof (spec P1-21). Failure it answers: a taste lens that judges a described screen, not the screen.
    The BH- ids a UI change names (in the pull request body or commit message `text`, or in the diff), each with whether a
    proof file under docs/agent/proof/<id>/ changed in the same range. `hero` keeps only the hero flow's ids; `off` and a
    change with no UI file give nothing; a UI change naming no id gives one gap under the key ""."""
    if mode == "off" or not matching(files, ui_paths):
        return {}
    ids = set(re.findall(r"BH-\d+", text + "\n" + diff_text))
    if not ids:
        return {"": False}  # naming no behavior would skip the proof, so it is a gap of its own
    if mode == "hero":
        ids &= set(hero_ids(behaviors))
    return {item: any(path.startswith(f"{PROOF_DIR}/{item}/") for path in files) for item in sorted(ids)}


def proof_gaps(flows: dict[str, bool]) -> list[str]:
    return [f"no UI proof for {item}" if item else NO_ID for item, proved in flows.items() if not proved]


def spine_messages(facts: dict[str, Any]) -> list[str]:
    """One message per finding on this commit, any severity, each with its lens verdict as advice."""
    messages = []
    for lens, verdict in sorted(current_verdicts(facts).items()):
        for item in verdict.get("findings", []):
            where = f" at {item['path']}" + (f":{item['line']}" if item.get("line") else "") if item.get("path") else ""
            fix = f" Suggested fix: {item['fix']}." if item.get("fix") else ""
            messages.append(f"{lens} ({item.get('severity', 'unrated')}): {item.get('summary', '')}{where}.{fix} "
                            f"The {lens} lens says {verdict.get('verdict')} with {verdict.get('confidence')} confidence: "
                            "advice only, the ruling on a spine change is yours.")
    return messages


def new_decisions(parsed: list[dict[str, Any]]) -> list[str]:
    """The D- ids whose heading this diff adds to the decision log."""
    ids: dict[str, set[str]] = {"+": set(), "-": set(), " ": set()}
    for item in parsed:
        if item["path"] == DECISIONS_FILE:
            for mark, text in item["lines"]:
                found = re.match(r"## (D-\d+)\b", text)
                if found:
                    ids[mark].add(found.group(1))
    return sorted(ids["+"] - ids["-"] - ids[" "])


def semver(text: str) -> tuple[Any, ...]:
    """A full version as a sort key: a prerelease comes before its release, numbers in it before words."""
    main, _, pre = text.split("+")[0].partition("-")
    major, minor, patch = (int(part) for part in main.split("."))
    return major, minor, patch, not pre, tuple((0, int(part), "") if part.isdigit() else (1, 0, part) for part in pre.split(".") if pre)


PARTIAL = re.compile(r"(>=|<=|>|<|=|\^|~)?v?(\d+|[xX*])(?:\.(\d+|[xX*])(?:\.(\d+|[xX*])(-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)?)?")


def comparators(token: str) -> list[tuple[str, tuple[Any, ...], bool]] | None:
    """One word of a range as (operator, version, names a prerelease), or None when it is not one."""
    found = PARTIAL.fullmatch(token)
    if not found:
        return None
    op, pre = found.group(1) or "=", found.group(5) or ""
    given: list[int] = []
    for part in found.groups()[1:4]:
        if part is None or not part.isdigit():
            break
        given.append(int(part))
    if not given:
        return [("<", semver("0.0.0-0"), False)] if op in (">", "<") else []
    low = semver(".".join(str(number) for number in (given + [0, 0])[:3]) + (pre if len(given) == 3 else ""))

    def above(index: int) -> tuple[Any, ...]:
        """The first version past every one that shares the parts up to `index`."""
        return semver(".".join(str(number) for number in (given[:index] + [given[index] + 1] + [0, 0])[:3]) + "-0")

    last = len(given) - 1
    exact = len(given) == 3
    if op == "^":
        return [(">=", low, bool(pre)), ("<", above(next((i for i, number in enumerate(given) if number), last)), False)]
    if op == "~":
        return [(">=", low, bool(pre)), ("<", above(min(1, last)), False)]
    if op == "=":
        return [("=", low, bool(pre))] if exact else [(">=", low, False), ("<", above(last), False)]
    if op == ">":
        return [(">", low, bool(pre))] if exact else [(">=", above(last), False)]
    if op == "<=":
        return [("<=", low, bool(pre))] if exact else [("<", above(last), False)]
    return [(op, low, bool(pre))]


def satisfies(version: Any, spec: Any) -> bool | None:
    """Whether a lock's version is one the package.json spec asks for. None when the spec is not a plain semver version or
    range (a URL, a path, an alias, a dist-tag): npm would resolve that from somewhere the lock does not show."""
    if not isinstance(spec, str) or ":" in spec or "/" in spec:
        return None
    sets: list[list[tuple[str, tuple[Any, ...], bool]]] = []
    for alternative in spec.split("||"):
        words = re.sub(r"(>=|<=|>|<|=|\^|~)\s+", r"\1", alternative.strip())
        hyphen = re.fullmatch(r"(\S+)\s+-\s+(\S+)", words)
        tokens = [f">={hyphen.group(1)}", f"<={hyphen.group(2)}"] if hyphen else words.split()
        found = [comparators(token) for token in tokens]
        if any(item is None for item in found):
            return None
        sets.append([comparator for item in found for comparator in item])
    if not isinstance(version, str) or not EXACT_VERSION.fullmatch(version):
        return False
    have = semver(version)
    holds = {"=": have.__eq__, ">": have.__gt__, ">=": have.__ge__, "<": have.__lt__, "<=": have.__le__}
    # As npm: a prerelease counts only where the range names a prerelease of that same version.
    return any(all(holds[op](other) for op, other, _ in comparator_set)
               and (have[3] or any(named and other[:3] == have[:3] for _, other, named in comparator_set))
               for comparator_set in sets)


def dependency_specs(manifest: dict[str, Any]) -> dict[str, tuple[str, Any]]:
    """Every package a manifest or a lock entry depends on, as name -> (section, spec): an optional dependency overrides the
    plain one of the same name, and an optional peer is not asked for."""
    meta = manifest.get("peerDependenciesMeta") or {}
    found: dict[str, tuple[str, Any]] = {}
    for key in ("peerDependencies", "devDependencies", "dependencies", "optionalDependencies"):
        for name, spec in (manifest.get(key) or {}).items():
            if key != "peerDependencies" or not (meta.get(name) or {}).get("optional"):
                found[name] = (key, spec)
    return found


def unresolved(packages: dict[str, Any]) -> list[str]:
    """The dependencies of a lock's entries that no entry of the lock answers, as npm would look for them: inside the
    package's own node_modules, then in each folder above it."""
    missing = set()
    for key, entry in packages.items():
        if not key or entry.get("link"):
            continue
        for name, (section, _) in dependency_specs(entry).items():
            if section == "devDependencies" and "node_modules/" in key:
                continue  # npm does not install a dependency's own development tools
            folder = key
            while folder and f"{folder}/node_modules/{name}" not in packages:
                folder = folder.rpartition("/node_modules/")[0]
            if not folder and f"node_modules/{name}" not in packages:
                missing.add(f"{name}, which {key} needs, has no entry in package-lock.json")
    return sorted(missing)


def lock_added(base: str | None, head: str | None) -> list[tuple[str, dict[str, Any]]] | None:
    """The packages of a package-lock.json the base's does not hold, as (name, entry): a new one, another version, or
    another place it comes from. None when the head is not a lockfileVersion 3 file."""
    def packages(text: str | None) -> dict[str, Any] | None:
        try:
            doc = json.loads(text or "")
            found = doc["packages"] if doc["lockfileVersion"] == 3 else None
        except (ValueError, KeyError, TypeError):
            return None
        return found if isinstance(found, dict) and all(isinstance(entry, dict) for entry in found.values()) else None

    def entries(found: dict[str, Any]) -> list[tuple[tuple[str, ...], str, dict[str, Any]]]:
        listed = [(str(entry.get("name") or key.rsplit("node_modules/", 1)[-1]), entry) for key, entry in found.items() if key]
        return [((name, *(str(entry.get(field)) for field in ("version", "resolved", "integrity", "link", "inBundle"))), name, entry)
                for name, entry in listed]

    new = packages(head)
    if new is None:
        return None
    had = {identity for identity, _, _ in entries(packages(base) or {})}
    return [(name, entry) for identity, name, entry in entries(new) if identity not in had]


def package_gap(name: str, entry: dict[str, Any], listed: list[str], registry: dict[str, Any], now: str) -> str:
    """Why one added package stays held, or empty. A listed name still has to be that package from the npm registry."""
    version = entry.get("version")
    if entry.get("link") or not NPM_NAME.fullmatch(name) or not isinstance(version, str) or not EXACT_VERSION.fullmatch(version):
        return f"{name} is not a registry package at an exact version"
    if entry.get("resolved") != f"{NPM_REGISTRY}/{name}/-/{name.split('/')[-1]}-{version}.tgz":
        return f"{name}@{version} is not resolved from registry.npmjs.org"
    # Without it nothing ties the download to the package that was reviewed.
    if not str(entry.get("integrity") or "").startswith("sha512-"):
        return f"{name}@{version} has no sha512 integrity in package-lock.json"
    if name in listed:
        return ""
    info = registry.get(f"{name}@{version}")
    try:
        age = dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(info["published"].replace("Z", "+00:00"))
    except (ValueError, KeyError, TypeError, AttributeError):
        return f"{name}@{version}: the registry lookup failed"
    if info.get("integrity") != entry["integrity"]:
        return f"{name}@{version}: the integrity in package-lock.json is not the registry's"
    if age < dt.timedelta(days=MIN_AGE_DAYS):
        return f"{name}@{version} was published less than {MIN_AGE_DAYS} days ago"
    if info.get("license") not in LICENSES:
        return f"{name}@{version} has the licence {info.get('license') or 'none'}, which is not on the allowed list"
    if info.get("install_script") is not False or entry.get("hasInstallScript"):
        return f"{name}@{version} has an install script"
    return ""


def npm_gaps(pair: dict[str, Any], listed: list[str], registry: dict[str, Any], now: str) -> list[str]:
    """Why the grant does not clear one folder's package.json and package-lock.json, or nothing. `pair` holds each file
    as [before, after], and what would make npm install something else: an npm-shrinkwrap.json, a registry in .npmrc."""
    before, after = pair.get("package.json") or (None, None)
    lock_before, lock_after = pair.get("package-lock.json") or (None, None)
    added = lock_added(lock_before, lock_after)
    if added is None:
        return ["package-lock.json is missing or is not lockfileVersion 3"]
    if pair.get("shrinkwrap"):
        return ["npm-shrinkwrap.json is there, so npm does not install from package-lock.json"]
    if pair.get("npmrc"):
        return [".npmrc names a registry, so npm may fetch the packages from somewhere else"]
    try:
        old, new = json.loads(before or "{}"), json.loads(after or "")
        packages = json.loads(lock_after or "")["packages"]
        root = packages.get("", {})
        other = sorted(key for key in set(old) | set(new) if key not in DEPENDENCY_KEYS and old.get(key) != new.get(key))
        sections = [(key, old.get(key, {}), new.get(key, {})) for key in DEPENDENCY_KEYS]
        stale = any(root.get(key, {}) != head for key, _, head in sections)
        loose = sorted(name for _, base, head in sections for name, spec in head.items()
                       if base.get(name) != spec and name not in listed and not EXACT_VERSION.fullmatch(str(spec)))
        # The lock's root entry only repeats package.json: npm installs what the entry under node_modules/ says.
        unmet = []
        for name, (section, spec) in sorted(dependency_specs(new).items()):
            entry = packages.get(f"node_modules/{name}")
            plain = satisfies((entry or {}).get("version"), spec)
            if entry is None:
                unmet.append(f"{name} has no entry in package-lock.json")
            elif plain is None and (old.get(section) or {}).get(name) != spec:
                unmet.append(f"{name}: {spec!r} is not a plain version or range")
            elif plain is not None and (not plain or entry.get("name", name) != name):
                unmet.append(f"package-lock.json holds another version or package for {name} than {spec!r} asks")
        unmet += unresolved(packages)
    except (ValueError, KeyError, TypeError, AttributeError):
        return ["package.json or package-lock.json could not be read"]
    gaps = [f"package.json changes more than its dependencies: {', '.join(other)}"] if other else []
    if stale:
        gaps.append("package-lock.json does not match package.json")
    gaps += unmet + [f"{name} is not on the grant's list and not pinned to an exact version" for name in loose]
    return gaps + [gap for gap in (package_gap(name, entry, listed, registry, now) for name, entry in added) if gap]


def delegated(files: list[str], diff_text: str, merge_rules: dict[str, Any], facts: dict[str, Any],
              profile: dict[str, Any]) -> tuple[dict[str, set[str]], list[str]]:
    """What the live grant clears, path by path and reason by reason, and why it left something it covers held. `paths`
    leave the sensitive and spine lists, `intent` the intent files, `tagged` the files with a BH- test change. A path
    matched by any other pattern, the builder's own included, stays; a NEVER_DELEGATED path always does."""
    cleared: dict[str, set[str]] = {"paths": set(), "intent": set(), "tagged": set()}
    grant = facts.get("grant")
    if not grant or facts.get("base_kind", "integration") != "integration" or facts.get("diff_missing") or facts.get("files_missing"):
        return cleared, []
    held: list[str] = []
    parsed = diff_files(diff_text)
    every = set(files) | {item["path"] for item in parsed}
    never = set(matching(list(every), list(NEVER_DELEGATED)))
    verdicts = current_verdicts(facts)

    manifests: set[str] = set()
    for folder, pair in sorted((facts.get("npm") or {}).items()):
        gaps = npm_gaps(pair, grant["packages"], facts.get("registry") or {}, str(facts.get("now") or ""))
        if gaps:
            held.append(named(f"the dependencies in {folder or 'the root'} stay held", gaps))
        else:
            manifests |= {f"{folder}/{name}".lstrip("/") for name in NPM_FILES}
    production = grant.get("state") == "production"  # D-105: there only what can be taken back, so less than at an event
    unstored = profile.get("isolation", {}).get("real_user_data") is False and not production
    patterns = [*merge_rules.get("sensitive_paths", []), *merge_rules.get("spine_paths", [])]
    for path in every - never:
        covered = {f"**/{name}" for name in NPM_FILES} if path in manifests else set()
        covered |= set(SCHEMA_PATHS) if unstored else set()
        hits = {pattern for pattern in patterns if glob_match(path, pattern)}
        if hits and hits <= covered:
            cleared["paths"].add(path)

    intent = every & set(DELEGATED_INTENT)
    if intent:
        judged = verdicts.get("correctness", {})
        cited = any(re.search(rf"\b{item}\b", str(facts.get("messages") or "")) for item in new_decisions(parsed))
        if judged.get("verdict") == "pass" and judged.get("confidence") == "high" and cited:
            cleared["intent"] = intent
        else:
            held.append(f"{', '.join(sorted(intent))} stays held: it needs a high-confidence pass of the correctness lens on this "
                        f"commit and a new D- entry in {DECISIONS_FILE} that the message cites")

    changes = {item["path"]: found for item in parsed for found in [tagged_changes(item)] if found}
    if changes:
        code = [path for path in every if not (TEST_PATH.search(path) or is_document(path))]
        focused = any(TEST_PATH.search(item["path"]) and mark == "+" and FOCUSED.search(text)
                      for item in parsed for mark, text in item["lines"])
        only_added = not focused and all(adds for found in changes.values() for adds, _ in found)
        if only_added or (verdicts.get("tests", {}).get("verdict") == "pass" and not code and not production):
            cleared["tagged"] = set(changes) - never
        elif production:
            held.append("a BH- test that is not only added stays held: in production it waits for the builder")
        else:
            held.append("a BH- test that is not only added stays held: it needs a pass of the tests lens (lens-tests) on this "
                        "commit and no code outside the tests in the same change")
    return cleared, held


def adds_behaviours(item: dict[str, Any]) -> bool:
    """A change to BEHAVIORS.md that only adds whole new behaviours: nothing is removed, each added run starts at the heading of
    an id the file does not hold and ends before a heading or the end, so no old behaviour loses, gains or hides a line."""
    lines = [(mark, text) for mark, text in item["lines"] if text.strip()]
    heads = lambda marks: [text for mark, text in lines if mark in marks and text.startswith("#")]  # noqa: E731
    known, new = (set(re.findall(r"BH-\d+", " ".join(heads(marks)))) for marks in (" ", "+"))
    ids = [found[1] for text in heads("+") for found in [re.match(r"## (BH-\d+)", text)] if found]
    if item["added"] or item["deleted"] or item["binary"] or not new or new & known or len(ids) != len(set(ids)) \
            or any(mark == "-" or (mark == "+" and re.search(r"<!--|-->|```|~~~", text)) for mark, text in item["lines"]) \
            or not all(re.match(r"## BH-\d+\b", text) for text in heads("+")):
        return False
    return all(text.startswith("## ") for index, (mark, text) in enumerate(lines)
               if index and (mark == "+") != (lines[index - 1][0] == "+"))


def event_adds(state: str, files: list[str], diff_text: str) -> dict[str, set[str]]:
    """What an event lands like a leaf, with a grant or without (D-105): BH- tests and behaviours that are only added. One that is
    edited, skipped or deleted in the same change leaves all of it with the builder. Answers: in a builder's web project most pull
    requests waited for a ruling on a contract, a behaviour or a BH- test, and an added one takes nothing away."""
    adds: dict[str, set[str]] = {"paths": set(), "intent": set(), "tagged": set()}
    parsed = diff_files(diff_text)
    changes = {item["path"]: found for item in parsed for found in [tagged_changes(item)] if found}
    behaviours = [item for item in parsed if item["path"] == BEHAVIORS_FILE]
    if state != "event" or not all(kind for found in changes.values() for kind, _ in found) or not all(map(adds_behaviours, behaviours)) \
            or any(TEST_PATH.search(item["path"]) and mark == "+" and FOCUSED.search(text) for item in parsed for mark, text in item["lines"]):
        return adds
    adds["tagged"] = set(changes) - set(matching(list(changes), list(NEVER_DELEGATED)))
    adds["intent"] = {item["path"] for item in behaviours}
    return adds


def only_ticks(item: dict[str, Any]) -> bool:
    """A change to the completion bar that leaves every state as the builder wrote it: only the Status and Evidence cells
    of the same rows differ. "not applicable" would take a state out of the bar, so it is no status and no evidence."""
    def states(sign: str) -> list[list[str] | None]:
        found: list[list[str] | None] = []
        for mark, text in item["lines"]:
            if mark != sign:
                continue
            cells = [cell.strip() for cell in text.strip().strip("|").split("|")]
            filled = (len(cells) == 7 and re.fullmatch(r"BH-\d{3}", cells[0]) and cells[5] in ("planned", "built", "verified")
                      and "not applicable" not in cells[6].lower())
            found.append(cells[:5] if filled else None)
        return found
    before, after = states("-"), states("+")
    return not (item["added"] or item["deleted"] or item["binary"]) and None not in before + after and before == after


def never_covered(files: list[str], diff_text: str) -> list[str]:
    """The changed paths a grant never covers, whether or not anything else doubts them. The team file, the taste basis
    and the project file have their own rules."""
    bar = [item for item in diff_files(diff_text) if item["path"] == COMPLETION_BAR]
    own = {*LOOP_FILES, TEAM_FILE, PROJECT_FILE, *([COMPLETION_BAR] if bar and all(map(only_ticks, bar)) else [])}
    return [path for path in matching(files, list(NEVER_DELEGATED)) if path not in own and not matching([path], list(TASTE_BASIS))]


def basis_gap(basis: Any) -> str:
    """Why the base branch holds nothing a new screen can be judged against, or empty. `basis` is the board's text, the
    reference README's and the paths of its regular, non-empty files. A statement is a checkbox line a person filled."""
    basis = basis or {}
    board = re.sub(r"<!--.*?-->", "", basis.get("board") or "", flags=re.DOTALL)
    if not re.search(r"(?m)^\s*[-*] \[[ xX]\][ \t]+[^<\s]", board):
        return f"the base branch has no {TASTE_BOARD} with a statement"
    widths: dict[str, set[str]] = {}
    for path in basis.get("files", []):
        found = SCREENSHOT.fullmatch(path.rpartition("/")[2]) if path.startswith(f"{REFERENCE_DIR}/") else None
        if found:
            widths.setdefault(found.group(1), set()).add(found.group(2).lower())
    readme = basis.get("readme") or ""
    if not any(len(seen) == 2 and re.search(rf"(?<!\w){re.escape(screen)}(?!\w)", readme, re.IGNORECASE) for screen, seen in widths.items()):
        return (f"the base branch has no reference design: {REFERENCE_DIR}/README.md names no screen that has both "
                "<screen>-phone.png and <screen>-desktop.png")
    return ""


def screen_gap(verdicts: dict[str, dict[str, Any]], basis: Any, state: str = "") -> str:
    """Why a live grant leaves a new screen to the builder, or empty: it takes a taste pass with high confidence on this
    commit, against a board and a reference design the base branch holds. In production no grant clears one."""
    if state == "production":
        return "in production a new screen waits for the builder"
    taste = verdicts.get("taste", {})
    passed = (taste.get("verdict") == "pass" and taste.get("confidence") == "high"
              and not any(item.get("severity") in BLOCKING_SEVERITIES for item in taste.get("findings", [])))
    return basis_gap(basis) or ("" if passed else "the taste lens has no high-confidence pass on this commit")


def changed_keys(old: Any, new: Any, path: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """The key paths whose value differs between two parsed JSON values. A section added or removed is compared with {}
    so each key in it is judged on its own; any other key added or removed, an empty section and a list or a value are
    one path, a list or a value compared whole as JSON text, so 1 and true differ."""
    if isinstance(old, dict) and isinstance(new, dict):
        found: list[tuple[str, ...]] = []
        for key in sorted(set(old) | set(new)):
            if key in old and key in new:
                found += changed_keys(old[key], new[key], path + (key,))
            elif isinstance(old.get(key, new.get(key)), dict) and old.get(key, new.get(key)):
                found += changed_keys(old.get(key, {}), new.get(key, {}), path + (key,))
            else:
                found.append(path + (key,))
        return found
    return [] if json.dumps(old, sort_keys=True) == json.dumps(new, sort_keys=True) else [path]


_MISSING = object()


def value_at(doc: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        if not isinstance(doc, dict) or key not in doc:
            return _MISSING
        doc = doc[key]
    return doc


def routine(path: tuple[str, ...], base: Any, head: Any) -> bool:
    """True when the changed key path is a STATE_KEYS leaf and its value at the head has that leaf's shape."""
    kinds = [kind for name, kind in STATE_KEYS.items() if len(name.split(".")) == len(path)
             and all(part in ("*", key) for part, key in zip(name.split("."), path))]
    new = value_at(head, path)
    texts = isinstance(new, list) and all(isinstance(item, str) for item in new)
    if not kinds or new is _MISSING:
        return False
    if kinds[0] == "known texts":
        old = value_at(base, path)
        return texts and set(new) <= set(item for item in (old if isinstance(old, list) else []) if isinstance(item, str))
    return {"text": isinstance(new, str), "flag": isinstance(new, bool), "texts": texts,
            "stacking": isinstance(new, str) and new in ("chained", "gh-stack")}.get(kinds[0], False)


def project_change(base: Any, head: Any, filters_registries: bool = False) -> tuple[bool, str]:
    """D-029, the one classifier of a change to the project file (answer 2a): land.py (the gate files row) and `decide`
    both call it, so the two checks cannot drift. `base` and `head` are the file's text, None where git could not show
    it. (True, "") when every changed key is routine state of its shape (STATE_KEYS), else (False, why). Fails closed: a file added,
    deleted or not read, a side that does not parse, or a file nested too deep to compare holds. `filters_registries` (D-033)
    changes only the words: True when land.py saw KNOWN_REGISTRIES in the project's studio.py, else the reason warns
    that the project's copy is older and lets any host through."""
    if not isinstance(base, str) or not isinstance(head, str):
        where = "the base and the head" if base is None and head is None else "the base (a new file?)" if not isinstance(base, str) else "the head (deleted?)"
        return False, f"{PROJECT_FILE} could not be read at {where}"
    parsed = []
    for side, text in (("base", base), ("head", head)):
        try:
            parsed.append(json.loads(text))
        except (ValueError, RecursionError):
            return False, f"{PROJECT_FILE} at the {side} is not valid JSON"
    try:
        changed = changed_keys(*parsed)
    except RecursionError:
        return False, f"{PROJECT_FILE} is nested too deep to compare"
    other = [path for path in changed if not routine(path, *parsed)]
    reasons = []
    hosts, known = value_at(parsed[1], REGISTRIES), value_at(parsed[0], REGISTRIES)
    if REGISTRIES in other and isinstance(hosts, list) and all(isinstance(host, str) for host in hosts):
        # D-033: the builder asked to be told plainly why a discovery waits for them.
        other.remove(REGISTRIES)
        new = list(dict.fromkeys(host for host in hosts if host not in (known if isinstance(known, list) else [])))
        found = named("new package registry hosts in capabilities.tools.registries", new) + ". Registry hosts feed the sandbox's allowed web domains"
        if filters_registries:
            found += (f", and this project's scripts/studio/studio.py lets only the {KNOWN_REGISTRY_HOSTS} known registry hosts reach "
                      "them, so this waits for the builder to approve it; a host outside those "
                      f"{KNOWN_REGISTRY_HOSTS} needs a code change, or the builder adds it with studio.py set profile.isolation.allowed_domains")
        else:
            found += (". This project's scripts/studio/studio.py is older than 3.3.0 or could not be read, and an older copy adds "
                      "every host in this list to them at the next recompile, so approving this opens the sandbox to these hosts; "
                      "it waits for the builder to approve it. Copy the 3.3.0 studio.py first (README, Migrating from 3.2.0)")
        reasons.append(found)
    if other:
        reasons.append(named(f"keys outside routine state changed in {PROJECT_FILE}", [".".join(path) or "the whole file" for path in other])
                       + "; these keys are not routine state, so the change waits for the builder to approve it")
    return (False, "; ".join(reasons)) if reasons else (True, "")


def contract_change(diff_text: str) -> tuple[list[str], list[str], list[str]]:
    """The lines a change takes out of CONTRACTS.md, the lines it puts in, and the lanes the changed contracts name under
    `Consumers:` (D-105). A template's `<lanes>` names nobody."""
    old: list[str] = []
    new: list[str] = []
    consumers: dict[str, str] = {}
    touched: list[str] = []
    section = ""
    for mark, text in (line for item in diff_files(diff_text) if item["path"] == CONTRACTS_FILE for line in item["lines"]):
        if text.startswith("## "):
            section = text
        found = re.match(r"\s*- Consumers:(.*)", text)
        if found:
            consumers[section] = f"{consumers.get(section, '')},{found[1]}"
        if mark in "+-" and text.strip():
            (old if mark == "-" else new).append(text)
            touched.append(section)
    names = [name.strip(" .`") for part in dict.fromkeys(touched) for name in re.split(r",|\band\b", consumers.get(part, ""))]
    return old, new, [name for name in dict.fromkeys(names) if name and not name.startswith("<") and name.lower() != "none"]


def ends_grant(files: list[str], diff_text: str, facts: dict[str, Any]) -> bool:
    """D-105: the change only takes the delegate grant away. The project file loses the grant and changes nothing else but
    routine state, and the decision log only gains lines. It gives nobody anything, so it waits for CI and for no person."""
    if PROJECT_FILE not in files or not set(files) <= {PROJECT_FILE, DECISIONS_FILE} or facts.get("files_missing") or facts.get("diff_missing"):
        return False
    versions = facts.get("project_file") if isinstance(facts.get("project_file"), dict) else {}
    try:
        base, head = json.loads(versions.get("base")), json.loads(versions.get("head"))
    except (TypeError, ValueError, RecursionError):
        return False
    places = [("profile",), ("overrides", "profile")]
    if any(value_at(head, (*place, "delegate")) is not _MISSING for place in places):
        return False
    had = [value_at(base, place).pop("delegate") for place in places if value_at(base, (*place, "delegate")) is not _MISSING]
    return bool(had) and project_change(json.dumps(base), json.dumps(head))[0] and not any(
        mark == "-" for item in diff_files(diff_text) if item["path"] == DECISIONS_FILE for mark, _ in item["lines"])


def decide(facts: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    policy = profile.get("merge_policy", "never")
    merge = profile.get("merge", {})
    review = profile.get("review", {})
    files = list(facts.get("files", []))
    diff_text = str(facts.get("diff") or "")
    # The team plan's spine paths, read by land.py from the base branch, add to the profile's.
    rules = {**merge, "spine_paths": list(merge.get("spine_paths", [])) + list(facts.get("spine_paths", []))}
    proof = dict(facts.get("waiting") or {})
    known = facts.get("base_kind", "integration") == "integration" and not facts.get("diff_missing") and not facts.get("files_missing")
    adds = event_adds(str(facts.get("state") or "") if known else "", files, diff_text)
    change, why = classify(files, diff_text, rules, adds, proof)
    cleared, held = delegated(files, diff_text, rules, facts, profile)
    cleared = {name: cleared[name] - adds[name] for name in cleared}
    waived = sorted(set().union(*cleared.values()))
    held = [item for item in held if not (adds["intent"] and item.startswith(f"{BEHAVIORS_FILE} stays held"))]
    cleared = {name: cleared[name] | adds[name] for name in cleared}
    kind, open_why = classify(files, diff_text, rules, cleared, proof)  # the same, less what a live grant clears
    taste = "taste" in (change, kind)  # a spine change the grant cleared is still judged by its screens
    mutation = str(facts.get("mutation") or "no_drill")  # revert-and-rerun: pinned, unpinned, no_drill or skipped
    labels = set(facts.get("labels", []))
    verdicts = current_verdicts(facts)
    ui_files = matching(files, merge.get("ui_paths", []))
    required = required_lenses(profile, files, facts.get("grant") if facts.get("base_kind", "integration") == "integration" else None)

    floor: list[str] = []
    if facts.get("draft"):
        floor.append("the pull request is a draft")
    checks = facts.get("checks", "none")
    if checks == "failing":
        floor.append("a check is failing")
    elif checks == "none" and not facts.get("local_verify"):
        floor.append("no CI check exists and the tests did not pass on this exact commit")

    if facts.get("still_waiting"):  # a release skips no test, whoever approves it
        floor.append(str(facts["still_waiting"]))

    notes: list[str] = []
    constraints = facts.get("constraints") if profile.get("constraints", "none") != "none" else None
    if constraints:
        floor += [f"constraint {item}" for item in constraints.get("block", [])]
        floor += list(constraints.get("no_check", []))
        notes += [f"constraint {item}" for item in constraints.get("warn", [])]
    if waived:
        notes.append(named("the delegate grant clears", waived))
    notes += [f"delegate grant: {item}" for item in held]

    doubt: list[str] = []
    if constraints and constraints.get("status") == "not_run":
        doubt.append("CONSTRAINTS.md was not checked on this commit: check out the pull request head, then run land.py again")
    if not required:
        doubt.append("the profile requires no review lens, so nothing would review this change")
    if not facts.get("policy_from_base", True):
        doubt.append("the base branch has no .product-studio/project.json, so the policy comes from this checkout, which the agent can edit")
    if not facts.get("gates_intact", True):
        doubt.append("the gate files in this checkout differ from the base branch")
    if facts.get("files_missing", 0):
        doubt.append(f"the file list is incomplete: {facts['files_missing']} changed file(s) are not listed, so a sensitive path could hide")
    if facts.get("diff_missing"):
        doubt.append("the diff could not be read on this commit, so a change to a BH- tagged test could hide")
    missing = [lens for lens in required if lens not in verdicts]
    failed = [lens for lens in required if verdicts.get(lens, {}).get("verdict") == "fail"]
    every = [(lens, index, item) for lens, verdict in verdicts.items() for index, item in enumerate(verdict.get("findings", []))]
    # D-004 (Q-007, Q-008), off the spine: a low finding goes to the retro log and one outside the diff (a finding with no
    # path is inside) to a ticket; neither reaches the fixer, and an outside finding fails no lens. land.py writes both.
    # A taste finding is the builder's to judge wherever it points.
    # Narrowed by the builder: only where there is a fixer (production); elsewhere every finding counts.
    routed = change != "spine" and fixer_route(review)
    retro = [{"lens": lens, **item} for lens, _, item in every if routed and item.get("severity") not in BLOCKING_SEVERITIES]
    inside = lambda lens, item: not routed or lens == "taste" or not item.get("path") or finding_path(item["path"]) in files  # noqa: E731
    tickets = [{"lens": lens, **item} for lens, _, item in every if item.get("severity") in BLOCKING_SEVERITIES and not inside(lens, item)]
    blocking = [(lens, index, item) for lens, index, item in every if item.get("severity") in BLOCKING_SEVERITIES and inside(lens, item)]
    blocking, unread, later, twice = after_round_one(facts, blocking)
    state, spent = str(facts.get("state") or ""), int(facts.get("fix_rounds", 0)) >= round_limit(review)
    # A new screen a grant left with the taste lens keeps its own way: the fixer, then a fix slice, and it never lands failed.
    kept = [found for found in blocking if found[0] == "taste" and facts.get("grant") and matching(new_files(diff_text), merge.get("ui_paths", []))]
    blocking, put, left_open = put_off(state, change, spent, [found for found in blocking if found not in kept])
    blocking += kept
    later += put
    unread, twice = ([found for found in part if found in blocking] for part in (unread, twice))
    for lens in list(failed):  # a lens whose every finding of medium or higher lies outside the diff no longer fails
        if any(name == lens for name, _, item in every if item.get("severity") in BLOCKING_SEVERITIES) and lens not in {name for name, _, _ in blocking}:
            failed.remove(lens)
    findings = [(lens, item) for lens, _, item in blocking]
    if missing:
        doubt.append(f"no verdict on this commit from: {', '.join(missing)}")
    lens_doubt: list[str] = []  # what a fixer can answer; every other doubt guards the decision itself
    if failed:
        lens_doubt.append(f"lens did not pass: {', '.join(failed)}")
    if findings:
        lens_doubt.append(f"{len(findings)} open finding(s) of medium severity or higher")
    if twice:
        lens_doubt.append("failed twice in one place, so no third patch: " + ", ".join(sorted({str(item["path"]) for _, _, item in twice}))
                          + ". A fresh agent gets that finding alone, or the part comes out and becomes a fix slice")
    doubt += lens_doubt
    notes += [f"not blocking, a fix slice: {item['lens']}: {item['summary']} ({item['why']})" for item in later]
    # A high security finding, or any other that blocks already, does not wait for the second reader.
    second = "no second reader has looked at " + "; ".join(f"{lens} finding {index + 1} ({item['summary']})" for lens, index, item in unread) \
        + ": start another lens agent than the one that found it" if unread and len(unread) == len(blocking) else ""
    # A medium finding is left behind only where the hero flow works (D-105). land.py runs the smoke test and asks again.
    smoke = f"medium findings are left open and the hero smoke test {facts.get('smoke') or 'has not run'}: it is held" \
        if left_open and kind != "spine" and facts.get("smoke") != "passed" else ""
    if smoke:
        doubt.append(smoke)
    # 3.10.0: under a live grant the product code must be pinned by a test (facts["drill"], land.py's own run).
    granted = bool(facts.get("grant")) and facts.get("base_kind", "integration") == "integration" \
        and not facts.get("diff_missing") and not facts.get("files_missing")
    unpinned = DRILL.format(status=facts.get("drill") or "not run") \
        if granted and facts.get("drill") != "pinned" and drill_files(files, diff_text, merge.get("ui_paths", [])) else ""
    if unpinned:
        doubt.append(unpinned)
    asked = f"{unpinned}. {facts['drill_reason']}" if facts.get("drill_reason") else unpinned  # a slice names the function
    if facts.get("grant") and TEAM_FILE in files:
        doubt.append(f"{TEAM_FILE} changes, and the delegate grant never covers it")
    never = never_covered(files, diff_text) if facts.get("grant") else []
    if facts.get("slow_loop"):  # production (D-097): a slow loop makes every later change wait, so a person says it may
        doubt.append(str(facts["slow_loop"]))
    if never:
        doubt.append(named("never delegated, so the grant does not cover it", never))
    ruling = ""
    if change == "spine":
        if kind == "spine":
            ruling = f"a spine change, it changes what the product must do or cannot be undone ({'; '.join(open_why)}): a person rules on it"
            doubt.append(ruling)
        # A spine change the grant cleared is judged by facts["drill"] above: the store's record, written by that run,
        # would send it to the builder on the second look at the same commit.
        if not (granted and kind != "spine"):
            if mutation == "unpinned":
                doubt.append(UNPINNED)
            elif mutation in NOT_DRILLED and review.get("mutation", "off") == "required":
                doubt.append(NOT_DRILLED[mutation])
    waited = left_waiting(diff_text)
    if waited and change != "spine":  # a spine change asks a person already
        notes.append(named("built and off the waiting list, each proved by putting it back", waited))
        status = str(facts.get("drill") or "not run") if granted else mutation
        if (granted or review.get("mutation", "off") == "required") and status != "pinned" and not unpinned:
            doubt.append(WAITING_UNPINNED.format(ids=", ".join(waited), status=status))
    # A taste change the taste lens fails, or a new screen, is the builder's taste to judge: never the fixer's.
    taste_doubt = taste and ("taste" in failed or any(lens == "taste" for lens, _ in findings))
    screens = matching(new_files(diff_text), merge.get("ui_paths", [])) if taste else []
    # 3.10.0: under a live grant the taste lens judges a new screen, and its findings go to the fixer.
    production = granted and facts["grant"].get("state") == "production"
    uncovered = screen_gap(verdicts, facts.get("taste_basis"), "production" if production else "") if granted and screens else ""
    fixable = list(lens_doubt) + ([unpinned] if unpinned else [])  # what an agent can answer of a taste change under a grant
    # A taste change that needs a UI proof and has none never lands on its own.
    if taste and review.get("ui_proof", "off") != "off":
        doubt += proof_gaps(dict(facts.get("ui_proof") or {}))
    # BH-001 is hero by rule where a UI proof is asked (prototype and production): a `- Hero: no` on it is said, never overridden.
    if review.get("ui_proof", "off") != "off" and facts.get("hero_rule"):
        doubt.append(str(facts["hero_rule"]))
    if screens and granted and not uncovered:
        notes.append(named("the delegate grant clears a new screen the taste lens passed", screens))
        waived += [f"{path} (a new screen)" for path in screens]
    elif screens:
        doubt.append(named("a new screen, which the builder judges", screens))
        if uncovered:
            notes.append(f"delegate grant: {uncovered}")
            if taste_doubt and not production and not basis_gap(facts.get("taste_basis")):
                fixable.append(doubt[-1])
    based = matching(files, list(TASTE_BASIS)) if facts.get("grant") else []
    if based:
        doubt.append(named("the builder's taste board or reference design changes, and the delegate grant never covers it", based))
    # The release branch and the default branch move only with the builder (CV-7), under every policy: only the builder sets auto_to_default.
    if facts.get("base_kind", "integration") == "default" and not merge.get("auto_to_default", False):
        doubt.append("its base is the release or default branch, which moves only when a person approves")
    # auto_on_approve skips the sensitive list but stacks the workflow and the project file, which the CI defence of D-023 rests on (D-028).
    patched = matching(files, list(SELF_PATCH + CI_AND_PROJECT) if policy == "auto_on_approve" else list(merge.get("sensitive_paths", [])) + list(SELF_PATCH))
    # D-029, narrowing D-028: there the project file lands only when every changed key is routine state. The exact path only.
    refused_keys = ""
    if policy == "auto_on_approve" and PROJECT_FILE in patched:
        versions = facts.get("project_file") if isinstance(facts.get("project_file"), dict) else {}
        lands, refused_keys = project_change(versions.get("base"), versions.get("head"), versions.get("filters_registries") is True)
        if lands:
            patched.remove(PROJECT_FILE)
    patched = [path for path in patched if path not in cleared["paths"]]
    if patched:
        doubt.append(f"sensitive paths touched: {', '.join(patched[:5])}" + (" and more" if len(patched) > 5 else ""))
    if refused_keys:
        doubt.append(refused_keys)
    if policy != "auto_on_approve":
        # auto_on_approve trusts the review alone; the two gated policies add these limits.
        size = int(facts.get("additions", 0)) + int(facts.get("deletions", 0))
        # The lock lines of a dependency change the grant cleared are npm's, not anyone's to read.
        size -= sum(1 for item in diff_files(diff_text) if item["path"] in cleared["paths"] and item["path"].endswith("package-lock.json")
                    for mark, _ in item["lines"] if mark in "+-")
        limit = int(merge.get("max_diff_lines", 400))
        if size > limit:
            doubt.append(f"the diff is {size} lines, over the limit of {limit}")
        doubt += weakened(diff_text)
        settled = {item["lens"] for item in later} - set(failed)
        confident = [lens for lens, verdict in verdicts.items()
                     if (verdict.get("verdict") == "pass" or lens in settled) and verdict.get("confidence") == "high"]
        needed = int(merge.get("min_high_confidence", 2))
        if len(confident) < needed:
            doubt.append(f"{len(confident)} lens(es) report high confidence, {needed} needed")
        base = facts.get("base_kind", "integration")
        if base == "stacked":
            doubt.append("its base is another open pull request, so it lands with that one")
        elif base == "other":
            doubt.append("its base is neither the integration branch nor the default branch")

    def answer(decision: str, reasons: list[str]) -> dict[str, Any]:
        # Copies: a caller that adds a note to the reasons must not change the floor or the doubts.
        return {"decision": decision, "policy": policy, "reasons": list(reasons), "ui": bool(ui_files),
                "class": change, "messages": spine_messages(facts) if change == "spine" else [], "mutation": mutation,
                # A taste change that lands shows its before and after screenshots in the next report: proof, not review.
                "report": "before/after" if taste and decision == "merge" else "",
                "floor": list(floor), "doubt": list(doubt), "notes": list(notes), "retro": retro, "tickets": tickets, "cleared": list(waived),
                "added": sorted(adds["intent"] | adds["tagged"]),
                **({"slices": later} if later and decision in ("merge", "stack", "hold") else {})}

    if policy not in POLICIES:
        return answer("hold", [f"unknown merge_policy: {policy}"])
    if policy == "never":
        return answer("hold", ["merge_policy is never: merging is a person's call"])
    if checks == "pending" and not floor:
        # Review does not wait for CI (3.11.0): a finding goes to the fixer now. Everything else needs both.
        if second and not facts.get("approved_by_person"):
            return answer("wait", [second])
        early = decide({**facts, "checks": "green"}, profile) if lens_doubt and not unpinned else {}
        return early if early.get("decision") == "fix" else answer("wait", ["checks are still running"])
    # The label counts only on the commit that was stacked: a later push is a new change to look at.
    label_bound = HUMAN_APPROVED in labels and bool(facts.get("head")) and facts.get("stacked_head") == facts.get("head")
    if HUMAN_APPROVED in labels and not label_bound and not facts.get("approved_by_person"):
        return answer("hold", [f"labelled {HUMAN_APPROVED}, but the pull request changed after it was stacked (or was never stacked here): "
                               f"a person must look again, then run scripts/studio/land.py approved {facts.get('pr', '<pr>')}"] + floor)
    if floor:
        # stack_on_doubt keeps moving: the pull request is parked for a person, not abandoned.
        return answer("stack" if policy in STACKING and not facts.get("draft") else "hold", floor)
    if label_bound or facts.get("approved_by_person"):
        return answer("merge", ["a person approved it"] + [f"waived: {item}" for item in doubt])
    if NEEDS_HUMAN in labels:
        return answer("hold", ["labelled needs-human: it waits for a person"] + doubt)
    if not verdicts and not facts.get("fix_rounds") and policy != "auto_on_approve" and product_lines(diff_text) > int(merge.get("max_diff_lines", 400)):
        return answer("hold", [split_first(diff_text, merge)])
    if second:
        return answer("wait", [second])
    if policy == "ask":
        # Asking is this script's job, not a permission setting's: nothing lands without a person's go.
        return answer("hold", (doubt or ["every condition holds"]) + ["merge_policy is ask: it lands when a person says so"])
    if not doubt:
        return answer("merge", ["every condition holds"])
    if facts.get("base_kind", "integration") == "integration" and facts.get("policy_from_base", True) and facts.get("gates_intact", True) \
            and ends_grant(files, diff_text, facts):
        return answer("merge", ["it only ends the delegate grant, so it waits for CI and for no person"])
    # A taste finding is never cleared, and under a grant it waits for no person: the fixer, then a fix slice. A spine
    # change the grant did not clear, another kind of doubt, or a finding only a person rules on still stacks.
    only_taste = set(failed) <= {"taste"} and all(lens == "taste" for lens, _ in findings)
    if granted and not production and taste_doubt and kind != "spine" and (only_taste or fixer_route(review)) and set(doubt) <= set(fixable):
        used, limit = int(facts.get("fix_rounds", 0)), round_limit(review)
        if used < limit:
            return answer("fix", doubt + [f"a taste finding goes to the fixer under the delegate grant: fixer round {used + 1} of {limit}"])
        left = [item for lens, item in findings if lens == "taste"] or [{"severity": "medium", "summary": "the taste lens failed this change"}]
        left += [{"lens": "tests", "severity": "medium", "summary": asked}] if unpinned else []
        return {**answer("hold", doubt + [f"the fixer used {used} of {limit} round(s) and the taste finding remains: it becomes "
                                          "a fix slice and the run goes on, with nothing to wait for"]), "slices": left + later}
    # An unpinned change goes back to the test agent as a fix slice, never to the builder, with the tests lens's findings.
    absent = [f"no verdict on this commit from: {', '.join(missing)}"] if missing == ["tests"] else []
    if unpinned and kind != "spine" and set(failed) <= {"tests"} and all(lens == "tests" for lens, _ in findings) \
            and set(doubt) <= {unpinned, *lens_doubt, *absent}:
        slices = [{"lens": "tests", "severity": "medium", "summary": asked}, *[{"lens": lens, **item} for lens, item in findings]]
        return {**answer("hold", doubt + ["it becomes a fix slice for the test agent and the run goes on"]), "slices": slices + later}
    # D-105: at an event and in a prototype a finding gets its fixer round, on a spine change before the person rules on it.
    if state in LIGHT and policy in STACKING and lens_doubt and set(doubt) <= {*lens_doubt, ruling, smoke}:
        if not spent:
            return answer("fix", doubt + [f"a finding goes to the fixer: fixer round {int(facts.get('fix_rounds', 0)) + 1} of {round_limit(review)}"])
        if not ruling:
            return answer("hold", doubt + ["held after the last fixer round: " + "; ".join(
                f"{item['severity']} {lens}: {item['summary']}" for lens, item in findings)])
    if smoke and doubt == [smoke]:
        return answer("hold", doubt)
    if policy in STACKING and change != "spine" and not taste_doubt and fixer_route(review) and set(doubt) <= set(lens_doubt):
        used, limit = int(facts.get("fix_rounds", 0)), round_limit(review)
        if used >= limit:
            return answer("hold", doubt + [f"the fixer used {used} of {limit} round(s) and the leaf doubt remains: "
                                           "park it as a Q- (an open question that blocks only this branch) or as a fix slice"])
        return answer("fix", doubt + [f"a leaf doubt goes to the fixer, never to the stack: "
                                      f"fixer round {used + 1} of {limit}"])
    return answer("stack" if policy in STACKING else "hold", doubt)


def main() -> int:
    """`merge_policy.py facts.json profile.json`: decide from files, for replays and tests."""
    if len(sys.argv) != 3:
        print("usage: merge_policy.py <facts.json> <profile.json>", file=sys.stderr)
        return 2
    with open(sys.argv[1]) as facts_file, open(sys.argv[2]) as profile_file:
        result = decide(json.load(facts_file), json.load(profile_file))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
