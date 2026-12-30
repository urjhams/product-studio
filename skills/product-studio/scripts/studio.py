#!/usr/bin/env python3
"""Product Studio project state: the one writer of .product-studio/project.json.

A project state (event, prototype, production) is a label until something reads it. This
script compiles the state into a profile and the plan into a budget, and every skill, agent brief and hook reads
those values instead of re-deciding them. `init` copies this file into the project
as scripts/studio/studio.py, so a project keeps working without the plugin.

No third-party imports.
"""
from __future__ import annotations

import argparse
import collections
import copy
import datetime as dt
import difflib
import fnmatch
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

VERSION = "product-studio/v2"
STATE = Path(".product-studio/project.json")
DECISIONS = Path("docs/agent/DECISIONS.md")
OPEN_QUESTIONS = Path("docs/agent/OPEN_QUESTIONS.md")
FRICTION = Path(".product-studio/friction.jsonl")
RULINGS = Path(".product-studio/rulings.jsonl")
LEDGER = Path("docs/agent/budget_ledger.md")  # paid calls the builder allowed, one row each (spec P2-15)
RUNS = Path(".product-studio/runs.jsonl")  # the run trace (spec 4.12): one line per run, the session log outside any context window
RUN_OUTCOMES = ("landed", "stacked", "parked", "failed")
IGNORED = ("friction.jsonl", "runs.jsonl", "retro.json", "learning/")  # machine-local files; learning/ holds the builder's own answers

MERGE_POLICIES = ("never", "ask", "auto_on_approve", "auto_on_gates", "stack_on_doubt", "trunk_gate")
# trunk: a leaf slice lands on the integration branch with `land.py commit`, and the lenses review the range at a
# checkpoint. pr: every slice is a pull request, reviewed on its own (spec P0-1).
INTEGRATION_MODES = ("trunk", "pr")
# What a leaf doubt (a lens finding on a change no spine path touches) becomes. next_slice: a fix slice for the
# next slice, at the checkpoint. fixer: the `fix` decision of merge_policy.py, never the stack (spec P0-2).
LEAF_DOUBTS = ("next_slice", "fixer")
# review.mutation: revert-and-rerun on a spine change (spec P1-6). Answers: a spine change no test pins can be undone
# later without a failure (glendonize L.13).
MUTATIONS = ("off", "required")
# gates.citations: `all` fails the gate on an id in a tracked file that no register holds (spec P1-7). Answers: code
# that cites a decision never logged reads as a reason and is not one (Diaphana: boundary_check.py).
CITATIONS = ("off", "all")
# review.doubt: a fresh read-only agent tries to disprove the plan of a spine slice before it is built (spec P1-18).
# Answers: a plan for a change git revert cannot undo is built on its author's own reasoning (addy doubt-driven-development).
# Kind: safety (D-064 and D-065 addenda, 2026-12-08).
DOUBTS = ("off", "spine")
# review.sources: `required` makes the correctness lens check framework code against a cited official doc (spec P1-18).
# Answers: a framework pattern written from memory and wrong for the deployment target's version (addy source-driven-development).
SOURCES = ("off", "required")
# review.fixer_rounds: 0 to 3 rounds, then a person looks (D-075). Answers: a fixer that goes on loses most of what it can
# still fix within 2 to 3 attempts (arXiv 2506.18403). merge_policy.py round_limit holds the same ceiling for a file read as it is.
FIXER_ROUNDS_MAX = 3
# review.ui_proof: a screenshot or recording under docs/agent/proof/<BH-id>/ for a UI flow (spec P1-21). `hero` asks it
# only for behaviours marked hero in BEHAVIORS.md. Answers: a taste lens that judges a description, not the screen.
UI_PROOFS = ("off", "hero", "on")
LEARNING_MODES = ("on", "off")  # the growth loop (spec 3.6): off during an event, on after it
REVIEW_TIMINGS = ("checkpoint", "per_pr")
LENSES = ("correctness", "tests", "security", "scope", "taste", "demo-impact")
# Old names of a state, read everywhere and written nowhere: `mvp` became `prototype` in version 3.
STATE_ALIASES = {"mvp": "prototype"}
# Read in an older project file and written nowhere (3.6.0): the review setting and the lens that were removed.
OLD_REVIEW_KEYS, OLD_LENSES, LEAF_DOUBT_ALIASES = ("verifier",), ("validation-impact",), {"verifier_fixer": "fixer"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
LEAD_MODELS = ("fable", "opus")  # profile.lead: the session a delegate run starts as; preflight prints it
# Lint, hazard bans and a debt ratchet. A hackathon carries none of it; a product does.
GUARDRAILS = ("off", "standard")
GUARDRAIL_ALIASES = {"strict": "standard"}
CONSTRAINT_MODES = ("none", "floor", "interview")
LICENCES = ("silent", "flag", "block")  # what `studio.py licences` does with an NC, research-only or copyleft asset (spec P2-14)
ATTRIBUTION = Path("docs/ATTRIBUTION.md")

# Held in every state. An override may add to these lists; nothing removes an entry.
SAFETY_FLOOR = (
    "secrets-out-of-repo", "no-install-without-asking", "no-force-push-to-shared-branches",
    "no-merge-with-failing-checks", "needs-human-never-auto-merged", "demo-data-labelled-as-fake", "no-admin-bypass",
)
PROTECTED_BRANCHES = ("main", "master", "dev", "develop")
# Dependency manifests and lock files: a sensitive path in every state, and spine in production, where a new package
# is an irreversible-class change (spec P0-6). Each maps to the registries its packages come from: `discover` adds
# those of the manifests it finds to the sandbox allowlist. The public default hosts; a mirror is the builder's to add.
DEPENDENCY_REGISTRIES = {
    "**/Package.swift": ("github.com",), "**/Package.resolved": ("github.com",),
    "**/Podfile*": ("cdn.cocoapods.org", "github.com"),
    "**/package.json": ("registry.npmjs.org",), "**/package-lock.json": ("registry.npmjs.org",),
    "**/pnpm-lock.yaml": ("registry.npmjs.org",), "**/yarn.lock": ("registry.yarnpkg.com", "registry.npmjs.org"),
    "**/requirements*.txt": ("pypi.org", "files.pythonhosted.org"), "**/pyproject.toml": ("pypi.org", "files.pythonhosted.org"),
    "**/Cargo.toml": ("crates.io", "index.crates.io", "static.crates.io"), "**/Cargo.lock": ("crates.io", "index.crates.io", "static.crates.io"),
    "**/go.mod": ("proxy.golang.org", "sum.golang.org"), "**/go.sum": ("proxy.golang.org", "sum.golang.org"),
    "**/Gemfile*": ("rubygems.org",),
    "**/build.gradle*": ("repo.maven.apache.org", "dl.google.com", "plugins.gradle.org"),
}
DEPENDENCY_MANIFESTS = tuple(DEPENDENCY_REGISTRIES)
# The hosts `recompile` will add from capabilities.tools.registries: only these, so a host written there by hand never
# reaches the sandbox allowlist (D-029). A mirror is the builder's to add to profile.isolation.allowed_domains.
KNOWN_REGISTRIES = tuple(dict.fromkeys(host for hosts in DEPENDENCY_REGISTRIES.values() for host in hosts))
# A change under one of these never merges without a person: auth, payments, migrations,
# CI, secrets, dependency manifests, infrastructure, and the gates themselves.
SENSITIVE_PATHS = (
    "**/auth/**", "**/*auth*.*", "**/payment*/**", "**/*payment*.*", "**/billing/**", "**/*billing*.*",
    "**/*purchase*.*", "**/*storekit*.*",
    "**/migrations/**", "**/*migration*.*", "**/*.xcdatamodeld/**",
    ".github/**", ".gitlab-ci.yml", ".circleci/**", "**/ci_scripts/**", "**/fastlane/**",
    "**/.env*", "**/*.pem", "**/*.p8", "**/*.p12", "**/*.mobileprovision", "**/*secret*", "**/*credential*",
    *DEPENDENCY_MANIFESTS, "**/project.pbxproj",
    # A test plan can skip a BH- tagged test without touching its file (Q-013).
    "**/*.xctestplan",
    "**/Dockerfile*", "**/docker-compose*", "**/*.tf", "**/infra/**", "**/*.entitlements", "**/Info.plist",
    "**/PrivacyInfo.xcprivacy",
    "**/.claude/**", ".mcp.json", "scripts/studio/**", ".product-studio/project.json", "**/AGENTS.md", "**/CLAUDE.md",
    # What npm and git read before anything is judged: another registry, or a diff that shows no lines.
    "**/.npmrc", "**/.yarnrc*", "**/npm-shrinkwrap.json", "**/.gitattributes",
)
# Spine paths: the irreversible classes, the how that git revert cannot undo (spec §2.1): schema and data migrations,
# persistence and cache formats, auth and permissions, payments, a public API or an app-store-visible permission
# prompt. merge_policy.py adds the rest of the spine from the diff: the intent files and the BH- tagged tests.
# Answers: a leaf finding that reaches the human moves the review queue to them (glendonize L.8, L.16; the v2 eval
# stacked 9 of 9 pull requests). Only spine reaches the human. Deletion of user data has no path of its own: a project
# adds its paths. An override and .product-studio/team.json may add to these; nothing removes an entry.
SPINE_PATHS = (
    "**/schema/**", "**/schemas/**", "**/*schema*.*", "**/*.prisma", "**/*.xcdatamodeld/**",
    "**/migrations/**", "**/*migration*.*",
    "**/*cache*key*.*", "**/persistence/**", "**/*persistence*.*",
    "**/auth/**", "**/*auth*model*.*", "**/*permission*.*", "**/*.entitlements", "**/Info.plist",
    "**/PrivacyInfo.xcprivacy", "**/AndroidManifest.xml",
    "**/payment*/**", "**/*payment*.*", "**/billing/**", "**/*billing*.*", "**/*purchase*.*", "**/*storekit*.*",
    "**/openapi*.*", "**/swagger*.*", "**/*.proto",
)
# The sandbox network allowlist every project starts with: GitHub and the Apple developer endpoints. The registries
# of the dependency manifests `discover` finds are added to it.
ALLOWED_DOMAINS = ("github.com", "api.github.com", "developer.apple.com", "appstoreconnect.apple.com")
# on: the sandbox is on, and the scaffold warns and goes on when it cannot start. required: on with failIfUnavailable,
# and the scaffold stops. A project file written before layer 41 says recommended or on_real_user_data: both load as on.
SANDBOX_MODES = ("on", "required")
OLD_SANDBOX_MODES = ("recommended", "on_real_user_data")
PRIVATE_GUARDS = ("prose", "on_real_user_data", "always")
DOMAIN = re.compile(r"(\*\.)?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
UI_PATHS = (
    "**/*View.swift", "**/*Screen.swift", "**/Views/**", "**/UI/**", "**/Components/**", "**/DesignSystem/**",
    "**/*.storyboard", "**/*.xib", "**/*.xcassets/**",
    "**/*.tsx", "**/*.jsx", "**/*.vue", "**/*.svelte", "**/*.css", "**/*.scss", "**/*.html",
)


def _preset(*, merge_policy: str, lenses: tuple[str, ...], ci_required: bool, guardrails: str, video: str,
            rubric: str, done_bar: tuple[str, ...], revisit_when: str, licences: str = "silent",
            mode: str = "pr", timing: str = "per_pr", leaf_doubt: str = "next_slice", mutation: str = "off", doubt: str = "off", sources: str = "off", ui_proof: str = "off", citations: str = "off", sandbox: str = "on",
            spine_paths: tuple[str, ...] = (), constraints: str = "none", learning: str = "off", retro: str = "graduate") -> dict[str, Any]:
    return {
        # Retro (spec P1-20): `graduate` is one retro, at graduate; `sampled` is about 1 session in 5, friction first.
        "retro": retro,
        # The growth loop (spec P1-15): lesson offers and explain-back prompts in the report. One setting switches it off.
        "learning": learning,
        # CONSTRAINTS.md (spec P1-13): none (no file), floor (the defaults, no question), interview (four questions).
        "constraints": constraints,
        "merge_policy": merge_policy,
        "licences": licences,
        "rubric": rubric,
        "guardrails": guardrails,
        "integration": {"mode": mode},
        "review": {"lenses": list(lenses), "fixer_rounds": 2, "timing": timing, "leaf_doubt": leaf_doubt,
                   "mutation": mutation, "doubt": doubt, "sources": sources, "ui_proof": ui_proof},
        # The two test loops (D-070): fast_cmd is the everyday loop, headless, under about a minute; empty means
        # gates.test_cmd. The full suite (gates.test_cmd, UI tests included) also runs when the diff matches
        # e2e_trigger (empty means merge.ui_paths) and before a release. Seen in Miseo: 46 minutes to 14 seconds.
        # areas (D-096): [{"name", "paths", "cmd"}]. With a list, a change runs the suites of the areas it touches in place of
        # the full suite; a file no area covers runs the full suite, and so do a checkpoint and a promotion. Empty: as before.
        # fast_budget_s and ci_budget_min (D-097): what the fast loop and a pull request's CI may take before the loop says so.
        "testing": {"fast_cmd": "", "e2e_trigger": [], "areas": [], "fast_budget_s": 60, "ci_budget_min": 10},
        # The lead session of a delegate run (3.10.0): its model, fable or opus, its effort, and whether Ultracode is on.
        "lead": {"model": "fable", "effort": "medium", "ultracode": True},
        # smoke_cmd: the demo-path smoke test (event) or the hero-flow smoke test (prototype). live_cmd: checks the public
        # address after a promotion under a delegate grant (land.py checkpoint); it waits for the deploy itself.
        # setup_cmd: what a fresh worktree needs before the tests run (land.py land and the drill); empty: npm ci.
        "gates": {"format": True, "secrets_guard": True, "git_guard": True,
                  "merge_guard": True, "branch_first": True, "friction_log": True, "ci_required": ci_required,
                  "build_cmd": "", "test_cmd": "", "format_cmd": "", "smoke_cmd": "", "live_cmd": "", "setup_cmd": "",
                  "citations": citations},
        # Work lands on the integration branch. The release branch, the one testers get, moves only when a person says so.
        # Empty release_branch: the GitHub default branch (D-072).
        "merge": {"max_diff_lines": 400, "min_high_confidence": 2, "method": "merge",
                  "integration_branch": "dev", "release_branch": "", "auto_to_default": False,
                  "sensitive_paths": [], "private_paths": [], "spine_paths": list(spine_paths), "ui_paths": list(UI_PATHS), "protected_branches": []},
        # The isolation floor (spec P0-6). The secret deny rules hold in every state; this decides the Bash sandbox.
        # real_user_data is the builder's to set; a new domain in the allowlist is the builder's to add.
        # private_guard: prose (a rule in the references), on_real_user_data (the hook, once real_user_data is true), always.
        "isolation": {"sandbox": sandbox, "real_user_data": False, "allowed_domains": list(ALLOWED_DOMAINS), "private_guard": "prose"},
        # Paid calls (spec P2-15). paid_cap_usd 0 means every spend is asked. paid_guard: the production hook that
        # denies a script labelled `# studio:paid <usd>` without the marker the builder wrote.
        "budget": {"paid_cap_usd": 0, "paid_guard": False},
        "time_allocation": {"build": 60, "eval": 15, "demo": 25},
        "pitch": {"default": "live-demo", "slides": "no", "video": video},
        "research": "required",
        "done_bar": list(done_bar),
        "safety_floor": [],
        "revisit_when": revisit_when,
    }


PRESETS: dict[str, dict[str, Any]] = {
    "event": _preset(
        # Trunk mode: 880 commits in 25 hours won Diaphana its prize; review per commit cost glendonize 4.81 rounds each.
        merge_policy="trunk_gate", lenses=("demo-impact", "correctness", "security", "taste"), ci_required=False,
        guardrails="off", video="only-if-required", mode="trunk", timing="checkpoint",
        rubric="the event rubric, plus partner technology",
        done_bar=(
            "the hero flow passes the completion bar in every state",
            "the live demo was rehearsed end to end by the evening of day 1 and passes the stranger test",
            "the taste gate passed on the hero flow",
            "fixtures are seeded, the demo runs with no network, and reset to demo state is one step",
            "the fallback for the live part exists and was rehearsed",
            "tracks were re-read on the morning and the evening of day 1",
            "the default branch has the final work: the integration branch was promoted before submitting",
            "the submission checklist is complete",
        ),
        revisit_when="the event is over",
    ),
    "production": _preset(
        # stack_on_doubt with spine: a leaf doubt goes to the fixer, a spine change is stacked, one finding per message.
        merge_policy="stack_on_doubt", lenses=LENSES[:5], ci_required=True, guardrails="standard", video="none", licences="block",
        leaf_doubt="fixer", mutation="required", doubt="spine", sources="required", ui_proof="on", citations="all", sandbox="required",
        spine_paths=(*DEPENDENCY_MANIFESTS, str(ATTRIBUTION)),  # D-018: the licence table is the builder's in production
        constraints="interview", learning="on", retro="sampled",
        rubric="users who came back",
        done_bar=(
            "every change lands through review-loop",
            "CI is green on the default branch",
            "a fresh checkout builds and starts with the commands of the README",
            "each architectural decision has an ADR",
            "scripts/check.sh passes: lint, hazard bans, and a debt ratchet that only falls",
            "a change to the test setup carries before and after timings; a UI test is deleted only after a planted bug proves its journey test catches it",
        ),
        revisit_when="never: this is where graduation ends",
    ),
}

PRESETS["event"]["review"]["fixer_rounds"] = 1  # D-105: one round, then it lands with the medium findings as fix slices

# A prototype starts as an event: one question, a short timebox, no CI. It differs only where its goal does.
PRESETS["prototype"] = {
    **copy.deepcopy(PRESETS["event"]),
    "rubric": "the validation question and its kill metric",
    "done_bar": [
        "the hero flow passes the completion bar in every state",
        "the validation evidence is written down: the kill metric, measured with the testers, against its target",
        "the live demo passes the stranger test",
        "the taste gate passed on the hero flow",
        "the default branch has the version testers get: the integration branch was promoted",
    ],
    "timebox_days": 14,
    "revisit_when": "the validation question is answered",
}
PRESETS["prototype"]["review"] = {"lenses": ["correctness", "security", "taste"], "fixer_rounds": 1,
                                  "timing": "checkpoint", "leaf_doubt": "next_slice",
                                  "mutation": "off", "doubt": "off", "sources": "off", "ui_proof": "hero"}
# A prototype has no submission, so no video: the one preset field that follows the goal and not the event.
PRESETS["prototype"]["pitch"]["video"] = "none"
PRESETS["prototype"]["licences"] = "flag"
PRESETS["prototype"]["constraints"] = "floor"
# An event has no time to learn; a prototype is where the builder starts to own the decisions.
PRESETS["prototype"]["learning"] = "on"
# The sandbox is on in event and prototype; a prototype that holds real user data requires it (compile_profile).
PRESETS["prototype"]["isolation"]["private_guard"] = "on_real_user_data"
PRESETS["production"]["isolation"]["private_guard"] = "always"
PRESETS["production"]["budget"]["paid_guard"] = True

MODELS = {"strong": "opus", "mid": "sonnet", "small": "haiku"}
# Tier and effort per role. Strong only where judgment decides the result.
_ROLES_MAX = {
    "idea-diverger": ("strong", "medium"), "idea-critic": ("strong", "high"), "idea-completer": ("mid", "high"),
    "domain-expert": ("mid", "high"), "lead": ("strong", "high"), "builder": ("mid", "medium"),
    "researcher": ("mid", "low"),
    "lens-correctness": ("mid", "medium"), "lens-tests": ("mid", "medium"), "lens-security": ("mid", "high"),
    "lens-taste": ("strong", "medium"), "lens-demo-impact": ("mid", "low"), "lens-doubt": ("mid", "high"),
    "fixer": ("mid", "medium"),
}
_ROLES_PRO = {
    **_ROLES_MAX,
    "idea-diverger": ("mid", "medium"), "idea-completer": ("mid", "medium"), "domain-expert": ("mid", "medium"),
    "lead": ("mid", "high"), "researcher": ("small", "low"),
    "lens-security": ("mid", "medium"), "fixer": ("mid", "low"),
}
PLANS: dict[str, dict[str, Any]] = {
    "max": {
        "workflows": "allowed", "concurrency": 4,
        "divergers": 4, "diverger_run": "parallel",
        "lens_groups": [["correctness"], ["tests"], ["security", "scope"]], "lens_run": "parallel",
        "guard_pct": 80, "roles": _ROLES_MAX,
    },
    "pro": {
        "workflows": "ask-first", "concurrency": 2,
        "divergers": 2, "diverger_run": "sequential",
        "lens_groups": [["correctness", "tests"], ["security", "scope"]], "lens_run": "sequential",
        "guard_pct": 60, "roles": _ROLES_PRO,
    },
}

# Commands a repeated block may be answered with an allow rule for. No option of a listed command
# runs another program or writes a file (rg --pre, git fetch --upload-pack and git log --output do, so they are not here).
SAFE_PREFIXES = (
    "git status", "git rev-parse", "git ls-files", "git worktree list",
    "git branch --show-current", "gh pr view", "gh pr diff", "gh pr list", "gh pr checks",
    "gh repo view", "gh label list", "gh extension list", "gh issue view", "gh issue list",
    "ls", "wc", "head", "tail", "claude --version", "claude mcp list", "claude plugin validate",
    "python3 scripts/studio/studio.py show", "python3 scripts/studio/studio.py friction",
)

PIN_START = "<!-- product-studio:pin:start -->"
PIN_END = "<!-- product-studio:pin:end -->"


def one_line(value: Any, limit: int = 120) -> str:
    """Text from the project file goes into prompts: one line, cut short, so it cannot add structure."""
    return " ".join(str(value).split())[:limit]


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _union(floor: tuple[str, ...], extra: list[str]) -> list[str]:
    return list(floor) + [item for item in extra if item not in floor]


def _merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Nested dicts merge per key; scalars and lists replace."""
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def check_areas(areas: Any) -> None:
    """Refuse a list of test areas a landing or a CI job could not run: a bad one would test nothing and say so nowhere."""
    text = lambda value: isinstance(value, str) and value.strip()  # noqa: E731
    if not isinstance(areas, list) or not all(
            isinstance(item, dict) and set(item) - {"shards", "slow"} == {"name", "paths", "cmd"} and text(item["cmd"])
            and ("slow" not in item or isinstance(item["slow"], dict) and set(item["slow"]) == {"files", "cmd"} and isinstance(item["slow"]["files"], list)
                 and item["slow"]["files"] and all(map(text, item["slow"]["files"])) and text(item["slow"]["cmd"]) and "{file}" in item["slow"]["cmd"])
            and type(item.get("shards", 1)) is int and 1 <= item.get("shards", 1) <= 20 and item["name"] != "full"
            and re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(item["name"])) and isinstance(item["paths"], list) and item["paths"]
            and all(text(path) for path in item["paths"]) for item in areas):
        raise ValueError('invalid testing.areas (expected a list of {"name": "web", "paths": ["web/**"], "cmd": "npm test -w web"}; '
                         "a name is lower-case letters, digits and hyphens, and not full; an optional \"shards\", 1 to 20, splits it over that many CI jobs; an optional "
                         "\"slow\": {\"files\": [\"web/e2e/**\"], \"cmd\": \"node {file}\"} names browser or simulator files CI does not run)")
    names = [item["name"] for item in areas]
    if len(set(names)) != len(names):
        raise ValueError("invalid testing.areas: two areas have the same name")


def compile_profile(name: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    name = STATE_ALIASES.get(name, name)
    if name not in PRESETS:
        raise ValueError(f"unknown state: {name} (expected one of {', '.join(PRESETS)})")
    profile = _merge(copy.deepcopy(PRESETS[name]), copy.deepcopy(overrides or {}))
    given = profile.get("delegate")
    if name == "production" and not (isinstance(given, dict) and given.get("state") == "production"):
        profile.pop("delegate", None)  # a grant given at an event or in a prototype ends there (D-105)
    merge = profile["merge"]
    isolation = profile["isolation"]
    if isolation.get("sandbox") in OLD_SANDBOX_MODES:
        isolation["sandbox"] = "on"
    # Reading of Q-015 (D-002): spec P0-6 requires the sandbox once a prototype holds real user data.
    if name == "prototype" and isolation.get("real_user_data") is True and isolation.get("sandbox") == "on":
        isolation["sandbox"] = "required"
    # Floors go back in after the override, so an override can add and never remove.
    profile["safety_floor"] = sorted(set(profile["safety_floor"]) | set(SAFETY_FLOOR))
    merge["sensitive_paths"] = _union(SENSITIVE_PATHS, merge["sensitive_paths"])
    # The state's own spine paths (production: the dependency manifests) are part of its floor too.
    merge["spine_paths"] = _union(SPINE_PATHS + tuple(PRESETS[name]["merge"]["spine_paths"]), merge["spine_paths"])
    merge["protected_branches"] = _union(PROTECTED_BRANCHES, merge["protected_branches"])
    release = merge["release_branch"]
    if release != "":
        if not isinstance(release, str) or not re.fullmatch(r"[A-Za-z0-9][\w./-]*", release):
            raise ValueError(f"merge.release_branch {release!r} is not a plain branch name (empty: the GitHub default branch)")
        if release == merge["integration_branch"]:
            raise ValueError(f"merge.release_branch is {release}, the integration branch: promote moves one to the other, so they differ")
        merge["protected_branches"] = _union(tuple(merge["protected_branches"]), [release])
    profile["guardrails"] = GUARDRAIL_ALIASES.get(profile["guardrails"], profile["guardrails"])
    review = profile["review"]
    for key in OLD_REVIEW_KEYS:
        review.pop(key, None)
    review["leaf_doubt"] = LEAF_DOUBT_ALIASES.get(review["leaf_doubt"], review["leaf_doubt"])
    if isinstance(review["lenses"], list):
        review["lenses"] = [lens for lens in review["lenses"] if lens not in OLD_LENSES]
    if profile["integration"]["mode"] not in INTEGRATION_MODES:
        raise ValueError(f"invalid integration.mode: {profile['integration']['mode']} (expected one of {', '.join(INTEGRATION_MODES)})")
    if profile["review"]["timing"] not in REVIEW_TIMINGS:
        raise ValueError(f"invalid review.timing: {profile['review']['timing']} (expected one of {', '.join(REVIEW_TIMINGS)})")
    if profile["review"]["leaf_doubt"] not in LEAF_DOUBTS:
        raise ValueError(f"invalid review.leaf_doubt: {profile['review']['leaf_doubt']} (expected one of {', '.join(LEAF_DOUBTS)})")
    check_fixer_rounds(review["fixer_rounds"])
    if profile["review"]["mutation"] not in MUTATIONS:
        raise ValueError(f"invalid review.mutation: {profile['review']['mutation']} (expected one of {', '.join(MUTATIONS)})")
    if profile["review"]["doubt"] not in DOUBTS:
        raise ValueError(f"invalid review.doubt: {profile['review']['doubt']} (expected one of {', '.join(DOUBTS)})")
    if profile["review"]["sources"] not in SOURCES:
        raise ValueError(f"invalid review.sources: {profile['review']['sources']} (expected one of {', '.join(SOURCES)})")
    if profile["review"]["ui_proof"] not in UI_PROOFS:
        raise ValueError(f"invalid review.ui_proof: {profile['review']['ui_proof']} (expected one of {', '.join(UI_PROOFS)})")
    if profile["gates"]["citations"] not in CITATIONS:
        raise ValueError(f"invalid gates.citations: {profile['gates']['citations']} (expected one of {', '.join(CITATIONS)})")
    check_lead(profile["lead"])
    testing = profile["testing"]
    if not isinstance(testing.get("fast_cmd"), str):
        raise ValueError(f"invalid testing.fast_cmd: {testing.get('fast_cmd')!r} (expected text)")
    trigger = testing.get("e2e_trigger")
    if not isinstance(trigger, list) or not all(isinstance(p, str) and p for p in trigger):
        raise ValueError(f"invalid testing.e2e_trigger: {trigger!r} (expected a list of path globs)")
    check_areas(testing.get("areas"))
    for key in ("fast_budget_s", "ci_budget_min"):
        value = testing.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 100_000:
            raise ValueError(f"invalid testing.{key}: {value!r} (expected a number above 0)")
    if profile["merge_policy"] not in MERGE_POLICIES:
        raise ValueError(f"invalid merge_policy: {profile['merge_policy']} (expected one of {', '.join(MERGE_POLICIES)})")
    lenses = profile["review"]["lenses"]
    if not isinstance(lenses, list) or not lenses:
        raise ValueError(f"profile.review.lenses must be a list with at least one of: {', '.join(LENSES)}")
    unknown = [lens for lens in lenses if lens not in LENSES]
    if unknown:
        raise ValueError(f"unknown review lens: {', '.join(unknown)}")
    for key in ("max_diff_lines", "min_high_confidence"):
        if not isinstance(merge[key], int) or isinstance(merge[key], bool) or merge[key] < 1:
            raise ValueError(f"merge.{key} must be a positive integer")
    if merge["method"] not in ("merge", "squash", "rebase"):
        raise ValueError("merge.method must be merge, squash or rebase")
    if profile["guardrails"] not in GUARDRAILS:
        raise ValueError(f"invalid guardrails: {profile['guardrails']} (expected one of {', '.join(GUARDRAILS)})")
    check_isolation(profile["isolation"])
    paid = profile["budget"]
    if not isinstance(paid["paid_cap_usd"], (int, float)) or isinstance(paid["paid_cap_usd"], bool) or paid["paid_cap_usd"] < 0:
        raise ValueError("budget.paid_cap_usd must be a number of US dollars, 0 or more")
    if not isinstance(paid["paid_guard"], bool):
        raise ValueError("budget.paid_guard must be true or false")
    private = merge["private_paths"]
    if not isinstance(private, list) or not all(isinstance(p, str) and p.strip() for p in private):
        raise ValueError("merge.private_paths must be a list of path patterns such as data/users/**")
    if profile["constraints"] not in CONSTRAINT_MODES:
        raise ValueError(f"invalid constraints: {profile['constraints']} (expected one of {', '.join(CONSTRAINT_MODES)})")
    if profile["learning"] not in LEARNING_MODES:
        raise ValueError(f"invalid learning: {profile['learning']} (expected on or off)")
    if profile["licences"] not in LICENCES:
        raise ValueError(f"invalid licences: {profile['licences']} (expected one of {', '.join(LICENCES)})")
    if sum(profile["time_allocation"].values()) != 100:
        raise ValueError("time_allocation must add up to 100")
    # Stamped last so no override can forge either.
    return {**profile, "version": VERSION, "state": name}


def check_lead(lead: Any) -> None:
    if not (isinstance(lead, dict) and lead.get("model") in LEAD_MODELS and lead.get("effort") in EFFORTS
            and isinstance(lead.get("ultracode"), bool)):
        raise ValueError(f"invalid lead: {lead!r} (model is {' or '.join(LEAD_MODELS)}, effort one of {', '.join(EFFORTS)}, "
                         "ultracode true or false)")


def check_fixer_rounds(value: Any) -> None:
    if type(value) is not int or not 0 <= value <= FIXER_ROUNDS_MAX:
        raise ValueError(f"invalid review.fixer_rounds: {value!r} (expected a whole number from 0 to {FIXER_ROUNDS_MAX}: "
                         "a fixer rarely repairs later what it missed by then, so a person looks next)")


def check_isolation(isolation: dict[str, Any]) -> None:
    if isolation.get("sandbox") not in SANDBOX_MODES:
        raise ValueError(f"invalid isolation.sandbox: {isolation.get('sandbox')} (expected one of {', '.join(SANDBOX_MODES)})")
    if not isinstance(isolation.get("real_user_data"), bool):
        raise ValueError("isolation.real_user_data must be true or false")
    if isolation.get("private_guard") not in PRIVATE_GUARDS:
        raise ValueError(f"invalid isolation.private_guard: {isolation.get('private_guard')} (expected one of {', '.join(PRIVATE_GUARDS)})")
    domains = isolation.get("allowed_domains")
    # A bare * would open the network to every host: the allowlist names hosts, with *. for subdomains at most.
    bad = [d for d in domains if not (isinstance(d, str) and DOMAIN.fullmatch(d))] if isinstance(domains, list) else [domains]
    if bad:
        raise ValueError(f"isolation.allowed_domains must be a list of host names such as github.com or *.example.com, got: {bad}")


def compile_budget(plan: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    if plan not in PLANS:
        raise ValueError(f"unknown plan profile: {plan} (expected max or pro)")
    over = copy.deepcopy(overrides or {})
    models = {**MODELS, **over.pop("models", {})}
    budget = _merge(copy.deepcopy(PLANS[plan]), over)
    roles = {}
    for role, (tier, effort) in budget["roles"].items():
        if tier not in models or effort not in EFFORTS:
            raise ValueError(f"invalid tier or effort for role {role}: {tier}, {effort}")
        roles[role] = {"tier": tier, "model": models[tier], "effort": effort}
    if not 1 <= int(budget["guard_pct"]) <= 100:
        raise ValueError("guard_pct must be between 1 and 100")
    return {"plan": plan, **budget, "models": models, "roles": roles}


def research_block(provider: str) -> dict[str, str]:
    """The built-in tool is the fallback whenever the project provider is not in the session."""
    if provider in ("", "builtin", "default"):
        return {"provider": "builtin", "tools": "WebSearch, WebFetch", "fallback": "builtin"}
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", provider):
        raise ValueError(f"invalid research provider name: {provider}")
    # The built-in tools stay on the list: an agent whose server is missing must still be able to search.
    return {"provider": provider, "tools": f"mcp__{provider}__*, WebSearch, WebFetch", "fallback": "builtin"}


def recompile(doc: dict[str, Any]) -> dict[str, Any]:
    over = doc.setdefault("overrides", {})
    doc["profile"] = compile_profile(doc["state"], over.get("profile"))
    caps = doc["capabilities"]
    # The registries of the manifests `discover` found join the allowlist; the builder's own list stays first. Only
    # known registry hosts: the list sits in capabilities, which a pull request may change without the builder (D-029).
    isolation = doc["profile"]["isolation"]
    tools = caps.get("tools")
    found = tools.get("registries") if isinstance(tools, dict) else None
    found = [host for host in found if host in KNOWN_REGISTRIES] if isinstance(found, list) else []
    isolation["allowed_domains"] = _union(tuple(isolation["allowed_domains"]), found)
    caps["budget"] = compile_budget(caps["plan_profile"], over.get("budget"))
    doc["project"]["updated_at"] = now()
    return doc


def defaults_path() -> Path:
    return Path(os.environ.get("STUDIO_HOME") or Path.home() / ".product-studio") / "defaults.json"  # STUDIO_HOME: tests only


def stored_plan() -> str | None:
    """The builder's last answer on this machine. None when there is none: nothing guesses it."""
    try:
        plan = json.loads(defaults_path().read_text()).get("plan")
    except (OSError, RuntimeError, ValueError, AttributeError):
        return None
    return plan if plan in PLANS else None


def remember_plan(plan: str) -> None:
    """Keep the answer as the next default. A home that cannot be written warns and the command goes on."""
    try:
        path = defaults_path()
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            data = {}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**(data if isinstance(data, dict) else {}), "plan": plan}, indent=2) + "\n")
    except (OSError, RuntimeError) as error:
        print(f"warning: the plan was not stored as this machine's default: {error}", file=sys.stderr)


def new_project(name: str, state_name: str, plan: str, *, research: str = "builtin", design: str = "none") -> dict[str, Any]:
    state_name = STATE_ALIASES.get(state_name, state_name)
    stamp = now()
    doc = {
        "version": VERSION,
        "project": {"name": name, "created_at": stamp, "updated_at": stamp},
        "state": state_name,
        "audit": {"due": False, "reason": ""},
        "overrides": {},
        "profile": {},
        "capabilities": {
            "plan_profile": plan, "budget": {}, "research": research_block(research),
            "design": {"tool": design}, "stacking": "chained", "tools": {}, "discovered_at": None,
        },
        "phase": {"current": "setup", "next": "ideation-lab"},
        "pin": {"offered": False, "accepted": False},
    }
    return recompile(doc)


def load(root: Path) -> dict[str, Any]:
    path = root / STATE
    if not path.is_file():
        raise ValueError(f"no {STATE}: run `studio.py init` first")
    doc = json.loads(path.read_text())
    if doc.get("version") != VERSION:
        raise ValueError(f"unsupported project file version: {doc.get('version')} (this script writes {VERSION})")
    # D-075: no release before it checked this field. Above the ceiling it loads as the ceiling and says so; the rest is an error.
    high, overrides = None, doc.get("overrides")
    for profile in (doc.get("profile"), overrides.get("profile") if isinstance(overrides, dict) else None):
        review = profile.get("review") if isinstance(profile, dict) else None
        if isinstance(review, dict) and "fixer_rounds" in review:
            if type(review["fixer_rounds"]) is int and review["fixer_rounds"] > FIXER_ROUNDS_MAX:
                high, review["fixer_rounds"] = review["fixer_rounds"], FIXER_ROUNDS_MAX
            try:
                check_fixer_rounds(review["fixer_rounds"])
            except ValueError as error:
                raise ValueError(f"{error}. Correct it by hand in {STATE}") from error
    if high is not None:
        print(f"warning: review.fixer_rounds is {high} in {STATE}: read as {FIXER_ROUNDS_MAX}, the most allowed", file=sys.stderr)
    if doc.get("state") in STATE_ALIASES:
        # A version 2 file says `mvp`. It is read as `prototype`, and the next save writes the new name.
        doc["state"] = STATE_ALIASES[doc["state"]]
        recompile(doc)
    elif ("integration" not in doc.get("profile", {}) or "spine_paths" not in doc["profile"].get("merge", {})
          or "isolation" not in doc["profile"] or "constraints" not in doc["profile"] or "learning" not in doc["profile"]
          or "retro" not in doc["profile"] or "budget" not in doc["profile"] or "private_paths" not in doc["profile"]["merge"]
          or "private_guard" not in doc["profile"]["isolation"] or set(OLD_REVIEW_KEYS) & set(doc["profile"].get("review", {}))
          or "doubt" not in doc["profile"].get("review", {})  # review.doubt was removed in 3.6.0 PR 3 and restored as safety
          or {"areas", "fast_budget_s", "ci_budget_min"} - set(doc["profile"].get("testing", {}))  # D-070, D-096, D-097: an older file gets the defaults
          or {"live_cmd", "setup_cmd"} - set(doc["profile"].get("gates", {}))  # a 3.9.0 file gets them empty
          or "lead" not in doc["profile"]  # a 3.9.0 file gets the defaults
          or "release_branch" not in doc["profile"]["merge"]  # D-072: a 3.7.0 file gets it empty
          or doc["profile"]["isolation"].get("sandbox") in OLD_SANDBOX_MODES or doc["profile"].get("guardrails") in GUARDRAIL_ALIASES
          or (doc.get("state") == "production" and str(ATTRIBUTION) not in doc["profile"]["merge"]["spine_paths"])):
        # An older profile predates trunk mode or spine and leaf: compiling it again fills the new fields with the
        # state's defaults. Production's default moved from `ask` to `stack_on_doubt`; a project that ran on `ask`
        # keeps it until the builder changes it, so an upgrade never lands what used to wait.
        if doc.get("state") == "production" and doc["profile"].get("merge_policy") == "ask":
            doc.setdefault("overrides", {}).setdefault("profile", {}).setdefault("merge_policy", "ask")
        recompile(doc)
    return doc


def save(root: Path, doc: dict[str, Any]) -> None:
    path = root / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n")
    ignore = path.parent / ".gitignore"
    # The project file is shared; the friction log and the run trace belong to one machine.
    have = ignore.read_text() if ignore.exists() else ""
    missing = [name for name in IGNORED if name not in have.splitlines()]
    if missing:
        ignore.write_text(have + ("" if not have or have.endswith("\n") else "\n") + "".join(f"{name}\n" for name in missing))


# The "- Judges see it:" line of live-demo.md (D-077). ideation.py checks its value; the card only asks when it says nothing.
JUDGES_LINE = re.compile(r"^- Judges see it:[ \t]*(.*)$", re.MULTILINE)
SAYS_NOTHING = {"", "none", "n/a", "na", "tbd", "-", "?"}  # as ideation.py's EMPTY_WORDS


def measure_missing(root: Path) -> bool:
    """A prototype lock that names a kill metric and not how it is measured (D-080). An unreadable file is left to check --lock."""
    try:
        text = re.sub(r"<!--.*?-->", "", (root / ".product-studio/ideation/lock.md").read_text(), flags=re.DOTALL)
    except (OSError, UnicodeDecodeError):
        return False
    if not re.search(r"^- Kill metric:", text, re.MULTILINE):
        return False
    found = re.search(r"^- Measured by:[ \t]*(.*)$", text, re.MULTILINE)
    value = found.group(1).strip() if found else ""
    return value.lower() in SAYS_NOTHING or value.startswith("<")


def judges_missing(root: Path) -> bool:
    """An event lock whose live-demo.md does not say how judges see the demo. Unreadable files are left to check --lock."""
    ideation = root / ".product-studio/ideation"
    try:
        if not (ideation / "lock.md").is_file():
            return False
        text = re.sub(r"<!--.*?-->", "", (ideation / "live-demo.md").read_text(), flags=re.DOTALL)
    except (OSError, UnicodeDecodeError):
        return False
    found = JUDGES_LINE.search(text)
    value = found.group(1).strip() if found else ""
    return value.lower() in SAYS_NOTHING or value.startswith("<")


# --- delegate mode --------------------------------------------------------------
NPM_NAME = re.compile(r"(@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")


GRANT_SCOPES = ("integration", "release")  # what a grant may move by itself: the integration branch, or the release branch too
PRODUCTION_DAYS = 14  # the longest grant in production, from the day it was given (D-105). merge_policy.py has the same


def live_grant(state: str, profile: Any, now: dt.datetime) -> dict[str, Any] | None:
    """The delegate grant while it holds, else None. merge_policy.py has the same function; a test keeps them equal."""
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
    """Whether the checkpoint may move the release branch under this grant: only when its scope says so. merge_policy.py has the same."""
    return bool(grant) and grant.get("scope", "integration") == "release"


def old_grant(grant: dict[str, Any], state: str, release: str) -> str:
    """What to say, once, of a grant that names no scope (given before 3.12.0): it promoted, and since 3.13.0 it does
    not (D-105). Empty for any other. merge_policy.py has the same function; a test keeps them equal."""
    if "scope" in grant:
        return ""
    wide = shlex.join(["delegate", "on", "--until", str(grant["until"]), "--paid-cap", f"{grant['paid_cap_usd']:g}",
                       "--packages", ",".join(grant["packages"]), "--domains", ",".join(grant["domains"]), "--scope", "release"])
    return (f"This grant names no scope: before 3.13.0 it moved `{release}`, and now `{release}` waits for you, `land.py promote`. "
            f"To give that back: `python3 scripts/studio/studio.py {wide}`."
            + (f" Judges open `{release}`: promote before you submit." if state == "event" else ""))


def _call(root: Path, *command: str) -> tuple[bool, str]:
    """One command in the project: whether it passed, and its output, or its error when it did not."""
    try:
        done = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                              env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"})
    except (OSError, subprocess.SubprocessError) as error:
        return False, str(error)
    return done.returncode == 0, (done.stdout if done.returncode == 0 else done.stderr or done.stdout).strip()


def _git(root: Path, *args: str) -> tuple[bool, str]:
    return _call(root, "git", *args)


def _tip(root: Path, branch: str) -> str:
    """The commit origin's branch holds now, as land.py fetched() reads it: a forced refspec, then ls-remote of where a
    push goes. The tracking ref as it stands is whatever the last command wrote there."""
    ref = f"refs/remotes/origin/{branch}"
    pushes = _git(root, "remote", "get-url", "--push", "--all", "origin")[1].splitlines()
    places = ["origin"] if pushes == _git(root, "remote", "get-url", "--all", "origin")[1].splitlines()[:1] else pushes
    fetched, note = _git(root, "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:{ref}")
    if not fetched:
        raise ValueError(f"cannot fetch {branch} from origin: {one_line(note)}")
    sha = _git(root, "rev-parse", "--verify", "-q", ref)[1]
    if not all(f"{sha}\trefs/heads/{branch}" in _git(root, "ls-remote", place, f"refs/heads/{branch}")[1].splitlines() for place in places):
        raise ValueError(f"{ref} is not what origin holds for {branch}: check remote.origin in this clone's git config")
    return sha


def granted(root: Path, doc: dict[str, Any]) -> dict[str, Any] | None:
    """The live grant as origin/<integration> records it: one that only this checkout holds is off. Origin is asked only
    when the tracking ref claims a grant, so a project with none needs no network."""
    integration = doc["profile"]["merge"]["integration_branch"]

    def read(ref: str) -> dict[str, Any] | None:
        ok, text = _git(root, "show", f"{ref}:{STATE.as_posix()}")
        try:
            base = json.loads(text) if ok else {}
            return live_grant(base.get("state"), base.get("profile"), dt.datetime.now(dt.timezone.utc))
        except (ValueError, AttributeError, TypeError):
            return None

    if not read(f"refs/remotes/origin/{integration}"):
        return None
    try:
        return read(_tip(root, integration))
    except ValueError:
        return None


def grant_from(until: str, paid_cap: float, packages: str, domains: str, scope: str, state: str) -> dict[str, Any]:
    try:
        end = dt.datetime.fromisoformat(until.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"--until {until!r} is not ISO 8601, such as 2027-01-31T18:00+07:00") from None
    if end.tzinfo is None:
        raise ValueError("--until needs a time zone: an offset such as +07:00, or Z")
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    if end <= now:
        raise ValueError(f"--until {until} is in the past")
    if state == "production" and scope != "integration":
        raise ValueError("--scope release is refused in production: the release branch moves only with the builder")
    if state == "production" and end - now > dt.timedelta(days=PRODUCTION_DAYS):
        raise ValueError(f"--until {until} is more than {PRODUCTION_DAYS} days away, the longest grant in production")
    if not 0 <= paid_cap < float("inf"):
        raise ValueError("--paid-cap is a number of US dollars, 0 or more")
    lists = {"packages": (packages, NPM_NAME), "domains": (domains, DOMAIN)}
    grant: dict[str, Any] = {"until": end.isoformat(), "paid_cap_usd": paid_cap, "scope": scope, "state": state, "from": now.isoformat()}
    for key, (raw, shape) in lists.items():
        grant[key] = [item.strip() for item in raw.split(",") if item.strip()]
        bad = [item for item in grant[key] if not shape.fullmatch(item)]
        if bad:
            raise ValueError(f"--{key}: not a name: {', '.join(bad)}")
    return grant


def differences(old: Any, new: Any, path: tuple[str, ...] = ()) -> list[str]:
    """The dotted keys whose values differ between two project files."""
    if (isinstance(old, dict) or isinstance(new, dict)) and all(value is None or isinstance(value, dict) for value in (old, new)):
        return [found for key in sorted(set(old or {}) | set(new or {}))
                for found in differences((old or {}).get(key), (new or {}).get(key), path + (key,))]
    return [] if json.dumps(old, sort_keys=True) == json.dumps(new, sort_keys=True) else [".".join(path)]


# What a grant's proofs run (land.py): revert-and-rerun on every change, planted bugs at each checkpoint.
PROOF_SCRIPTS = ("scripts/studio/mutation_check.py", "scripts/studio/planted_bugs.py")
LAND_SCRIPT = "scripts/studio/land.py"
POLICY_SCRIPT = "scripts/studio/merge_policy.py"
READS_SCOPE = "merge_policy.promotes("  # a land.py without this call promotes under every live grant (before 3.12.0)
NO_SCOPE_WAITS = 'grant.get("scope", "integration") == "release"'  # a merge_policy.py without it promotes when no scope is named (before 3.13.0)


def still_moves(root: Path, doc: dict[str, Any], grant: dict[str, Any] | None) -> str:
    """The warning when the scripts on origin would promote under a grant that says the release branch waits, or empty.
    They decide, not this file: a project's scripts are as old as its last review-loop install (D-105)."""
    if not grant or promotes(grant) or doc["profile"].get("integration", {}).get("mode") != "trunk":
        return ""
    integration = doc["profile"]["merge"]["integration_branch"]
    there, land = _git(root, "show", f"refs/remotes/origin/{integration}:{LAND_SCRIPT}")
    policy = _git(root, "show", f"refs/remotes/origin/{integration}:{POLICY_SCRIPT}")[1]
    if not there or READS_SCOPE in land and ("scope" in grant or NO_SCOPE_WAITS in policy):
        return ""
    return (f"`{one_line(unpromoted(root, doc)[1])}` can still move by itself: a delegate grant is live and the scripts on "
            f"origin/{one_line(integration)} are older than its rule that it waits for you. Start no delegate run. Either end the grant "
            "now (`python3 scripts/studio/studio.py delegate off`), or land the new scripts (run the review-loop install again).")


def typed_confirmation(text: str) -> None:
    """The builder's own hand: `delegate on` reads a word from the terminal, which an agent's shell does not have."""
    try:
        with open("/dev/tty", "w") as out, open("/dev/tty") as answers:
            out.write(f"{text}\nType delegate to turn this grant on: ")
            out.flush()
            typed = answers.readline().strip()
    except OSError:
        raise ValueError("delegate on reads a typed confirmation and there is no terminal here: the builder runs it in "
                         "their own terminal") from None
    if typed != "delegate":
        raise ValueError("not confirmed: the grant is unchanged")


def _grant_pull_request(root: Path, integration: str, title: str, reason: str, held: bool, no_hooks: tuple[str, ...]) -> str:
    """The commit in `root` as a pull request: what an agent may do instead of giving a grant, and the way in when the
    integration branch refuses a push. One that gives a grant is labelled for the builder; one that ends it waits for CI."""
    branch = f"delegate/{'grant' if held else 'off'}-{dt.datetime.now(dt.timezone.utc):%Y%m%d%H%M%S}"
    ok, note = _git(root, *no_hooks, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
    if not ok:
        raise ValueError(f"git push of {branch} failed, the grant is unchanged: {note}")
    label = ()
    if held:
        _call(root, "gh", "label", "create", "needs-human", "--color", "B60205", "--force",
              "--description", "Waits for a person: the merge policy would not land it")
        label = ("--label", "needs-human")
    body = f"{reason}.\n\n" + ("This pull request changes only the delegate grant. It waits for the builder, whatever grant is live: "
                               "their approval of it is the approval of the grant." if held else
                               "This pull request only ends the delegate grant, so it lands once CI is green, with nobody asked.")
    ok, note = _call(root, "gh", "pr", "create", "--base", integration, "--head", branch, "--title", title, "--body", body, *label)
    if not ok:
        raise ValueError(f"{branch} is pushed and has no pull request, so the grant is unchanged: {note}")
    link = note.splitlines()[-1] if note else branch
    number = link.rsplit("/", 1)[-1]
    return (f"{title}.\nOpened {link}. It waits for the builder: they read it, then `scripts/studio/land.py approved {number}`"
            if held else f"{title}.\nOpened {link}: {integration} takes no direct push. **The grant holds until it lands**: run "
                         f"`scripts/studio/land.py auto {number}` when CI is green")


def delegate(root: Path, doc: dict[str, Any], grant: dict[str, Any] | None,
             confirm: Callable[[str], None] | None = None, *, asks: bool = False, why: str = "") -> str:
    """Turn the grant on (or off, with None), as one commit of the project file and the decision log, pushed to the
    integration branch. Running `on` is the builder's approval: the settings and guard_merge.py ask for it, and the
    command line passes `confirm`. `off` takes authority away, so anyone may run it, from any branch. With `asks` (an
    agent's `delegate request`) nothing lands: the same commit goes to a pull request that waits for the builder (D-105). Both files are built from origin's copy, never from the checkout: `git status` does
    not show a file marked assume-unchanged, so an edit the builder never saw would go out with the grant."""
    integration = doc["profile"]["merge"]["integration_branch"]
    turns_on = bool(grant) and not asks
    here = _git(root, "symbolic-ref", "--short", "HEAD")[1] == integration
    if turns_on and not here:
        raise ValueError(f"delegate runs only on the integration branch {integration}, never on the default branch")
    clean = _git(root, "status", "--porcelain", "--untracked-files=no") == (True, "")
    if turns_on and not clean:
        raise ValueError("delegate needs a clean tree: commit or set aside the tracked changes first")
    tip = _tip(root, integration)
    level = _git(root, "rev-parse", "HEAD")[1] == tip
    if turns_on and not level:
        raise ValueError(f"delegate needs HEAD at origin/{integration}: pull or push first")
    ok, text = _git(root, "show", f"{tip}:{STATE.as_posix()}")
    if not ok:
        raise ValueError(f"origin/{integration} has no {STATE.as_posix()}: land it there first")
    base = json.loads(text)
    merge = base["profile"]["merge"]
    known, head = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")  # a clone made by hand has none
    release = merge.get("release_branch") or (head.removeprefix("origin/") if known else "main")
    if integration != merge.get("integration_branch") or integration == release:
        raise ValueError("delegate runs only on the integration branch of origin's project file, never on the default branch")
    if grant and base["state"] != grant["state"]:
        raise ValueError(f"origin/{integration} says {base['state']} and this checkout {grant['state']}: land the state first, a grant belongs to one")
    missing = [name for name in PROOF_SCRIPTS if grant and not _git(root, "cat-file", "-e", f"{tip}:{name}")[0]]
    if grant and not promotes(grant) and READS_SCOPE not in _git(root, "show", f"{tip}:{LAND_SCRIPT}")[1]:
        missing.append(f"a {LAND_SCRIPT} that reads the grant's scope (an older one promotes under any grant)")
    if grant and base["state"] == "production" and "PRODUCTION_DAYS" not in _git(root, "show", f"{tip}:{POLICY_SCRIPT}")[1]:
        missing.append(f"a {POLICY_SCRIPT} that knows a grant in production (3.13.0)")
    if missing:  # land.py reads them from origin, and this file alone cannot reach the bundle's copies
        raise ValueError(f"delegate on needs {' and '.join(missing)} on origin/{integration}: run the review-loop install "
                         "again (python3 <the product-studio skill>/scripts/scaffold.py --dest . --module "
                         "<the review-loop skill>/templates), land that, then run this again")
    new = copy.deepcopy(base)
    over = new.setdefault("overrides", {}).setdefault("profile", {})
    notice = ""
    if grant:
        over["delegate"] = grant
        moves = (f"`land.py checkpoint` promotes to `{release}`" if promotes(grant) else f"`{release}` waits for you, `land.py promote`")
        if base["state"] == "event" and not promotes(grant):
            notice = f"\nAt the event judges open `{release}`: promote before you submit."
        text = (f"Delegate grant until {grant['until']}, scope {grant['scope']} ({moves}): paid cap {grant['paid_cap_usd']:g} USD, "
                f"packages {', '.join(grant['packages']) or 'none'}, domains {', '.join(grant['domains']) or 'none'}")
    elif over.pop("delegate", None) is not None:
        text = "Delegate grant off"
    else:
        raise ValueError("there is no grant to turn off")
    recompile(new)
    if not grant:  # whatever else a newer script would compile differently, ending a grant is never refused (D-105)
        off = new["profile"].get("delegate")
        new = copy.deepcopy(base)
        new["overrides"]["profile"].pop("delegate")
        new["profile"].pop("delegate", None)
        if off is not None:
            new["profile"]["delegate"] = off
    own = ("overrides.profile.delegate", "profile.delegate", "project.updated_at")
    other = [key for key in differences(base, new) if not any(key == name or key.startswith(name + ".") for name in own)]
    if other:
        raise ValueError(f"delegate changes only the grant, and compiling origin's project file changes more: "
                         f"{', '.join(other[:8])}. Compile it with any studio.py set (such as the value you mean to keep), "
                         "land that, then run this again")
    if turns_on and confirm:
        confirm(text + notice)
    reason = why or "the builder ran studio.py delegate"
    if asks:
        text = text.replace("Delegate grant", "Delegate grant asked for", 1)
        reason = (f"An agent asks: {one_line(why).rstrip('.') or 'it gave no reason'}.{grant_note(base['profile'], grant)} "
                  f"It ends {grant['until']}, or earlier with `studio.py delegate off`")
    no_hooks = ("-c", "core.hooksPath=/dev/null")  # a hook could add to the commit what nobody approved
    folder, checkout = None, root
    if asks or not (here and clean and level):  # from another branch or an unclean tree: a worktree of origin's commit
        folder = tempfile.TemporaryDirectory(prefix="studio-grant-")
        root = Path(folder.name) / "tree"
        ok, note = _git(checkout, *no_hooks, "worktree", "add", "--quiet", "--detach", str(root), tip)
        if not ok:
            folder.cleanup()
            raise ValueError(f"git worktree add failed, the grant is unchanged: {note}")
    paths = [STATE.as_posix(), DECISIONS.as_posix()]
    before = {path: (root / path).read_bytes() if (root / path).is_file() else None for path in paths}
    log = subprocess.run(["git", "show", f"{tip}:{DECISIONS.as_posix()}"], cwd=root, capture_output=True,
                         env={**os.environ, "GIT_NO_REPLACE_OBJECTS": "1"})

    def restore() -> None:
        if _git(root, "rev-parse", "HEAD")[1] != tip:
            _git(root, "reset", "--quiet", "--soft", tip)
        _git(root, "reset", "--quiet", "--", *paths)
        for path, data in before.items():
            if data is None:
                (root / path).unlink(missing_ok=True)
            else:
                (root / path).write_bytes(data)

    try:
        for path in paths:
            _git(root, "update-index", "--no-assume-unchanged", "--no-skip-worktree", "--", path)
        if log.returncode == 0:
            (root / DECISIONS).parent.mkdir(parents=True, exist_ok=True)
            (root / DECISIONS).write_bytes(log.stdout)
        else:
            (root / DECISIONS).unlink(missing_ok=True)
        save(root, new)
        new_id = decide(root, text, reason)
        for args in (("add", "--", *paths), (*no_hooks, "commit", "--no-verify", "--quiet", "-m", f"{new_id}: {text}", "--", *paths)):
            ok, note = _git(root, *args)
            if not ok:
                raise ValueError(f"git {'add' if args[0] == 'add' else 'commit'} failed, the grant is unchanged: {note}")
        landed = _git(root, "diff", "--name-only", "--no-renames", tip, "HEAD")[1].splitlines()
        if sorted(landed) != sorted(paths) or json.loads(_git(root, "show", f"HEAD:{STATE.as_posix()}")[1]) != new:
            raise ValueError("the commit does not hold exactly the grant: nothing was pushed")
        ok, note = (False, "") if asks else _git(root, *no_hooks, "push", "--quiet", "origin", f"HEAD:refs/heads/{integration}")
        done = f"{new_id}: {text}. Committed and pushed to {integration}"
        if asks or (not ok and re.search(r"GH006|GH013|protected branch", note, re.IGNORECASE)):
            done = _grant_pull_request(root, integration, f"{new_id}: {text}", reason, bool(grant), no_hooks)
            restore()  # the integration branch of this checkout stays where origin has it
        elif not ok:
            raise ValueError(f"git push failed, the grant is unchanged: {note}")
    except ValueError:
        restore()
        raise
    finally:
        if folder:
            _git(checkout, "worktree", "remove", "--force", str(root))
            folder.cleanup()
    if turns_on:  # a new grant starts land.py's count of failed live checks again
        Path(_git(checkout, "rev-parse", "--path-format=absolute", "--git-common-dir")[1], "studio/live-failures").unlink(missing_ok=True)
    return done


def grant_note(profile: dict[str, Any], grant: dict[str, Any]) -> str:
    """What a live grant says of the release branch in trunk mode: the pinned rule stays true, the grant is the approval."""
    if profile.get("state") == "production":
        return (" It clears contracts and behaviours, added BH- tests and npm packages into the integration branch, each under its "
                "conditions. Everything else waits for the builder, the release branch too.")
    if profile.get("integration", {}).get("mode") != "trunk":
        return ""
    release = one_line(profile["merge"]["release_branch"])
    branch = f"release branch `{release}`" if release else "default branch"
    return (f" The grant is the builder's approval for the {branch}: `land.py checkpoint` promotes." if promotes(grant) else
            f" It covers the integration branch only: `land.py checkpoint` never moves the {branch}.")


def _leftovers() -> list[str]:
    """What a heavy run that was killed left behind, ended now (D-101). The wrapper beside this script or the bundle's own,
    never one from the folder the session opens in: this runs at the start of every session."""
    import importlib.util

    here = Path(__file__).resolve().parent
    for path in (here / "heavy.py", here.parents[1] / "review-loop/templates/scripts/heavy.py"):
        if path.is_file():
            try:
                spec = importlib.util.spec_from_file_location("studio_heavy", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return module.leftovers()
            except Exception:  # noqa: BLE001  the card is said whatever this finds
                return []
    return []


def _long_chain(root: Path, repeats: list[dict[str, Any]]) -> list[str]:
    """The longest chain of one block that ended since the last session said one, when it went on for over ten minutes."""
    found = _retro_state(root)
    new = [item for item in repeats if item["minutes"] > CHAIN_LONG and item["ended"] > str(found.get("chain_said", ""))]
    if not new:
        return []
    try:
        _retro_write(root, {**found, "chain_said": max(item["ended"] for item in new)})
    except OSError:
        pass
    worst = max(new, key=lambda item: item["minutes"])
    return [f"An agent asked for the same thing {worst['count']} times, for {worst['minutes']:.0f} minutes: {one_line(worst['tool'], 20)} "
            f"`{one_line(worst['key'], 80)}`. Say how to wait in its brief (`docs/agent/TEAM.md`, How to wait)."]


def _old_grant_once(root: Path, doc: dict[str, Any], grant: dict[str, Any]) -> list[str]:
    said, found = old_grant(grant, doc["state"], unpromoted(root, doc)[1]), _retro_state(root)
    if not said or found.get("old_grant_said") == grant["until"]:
        return []
    try:
        _retro_write(root, {**found, "old_grant_said": grant["until"]})
    except OSError:
        pass
    return [one_line(said, 600)]


def card(root: Path) -> str:
    """A few lines for the start of a session. Empty when this is not a studio project."""
    try:
        doc = load(root)
    except (ValueError, OSError):
        return ""
    phase = doc.get("phase", {})
    lines = [f"Product Studio project. State {one_line(doc['state'])}, plan profile {one_line(doc['capabilities']['plan_profile'])}, "
             f"merge policy {one_line(doc['profile']['merge_policy'])}. Phase: {one_line(phase.get('current')) or 'not recorded'}"
             + (f", next: {one_line(phase['next'])}" if phase.get("next") else "") + "."]
    if doc.get("audit", {}).get("due"):
        lines.append(f"An audit round is due ({one_line(doc['audit']['reason'])}). Before other work, load `product-studio` and follow `graduate/references/audit-round.md`.")
    if phase.get("next") == "graduate":
        lines.append("The next phase, graduate, is started by the builder: ask them to type `/product-studio:graduate`.")
    grant = granted(root, doc)
    if grant:
        warning = still_moves(root, doc, grant)
        lines.append(f"A delegate grant is on until {one_line(grant['until'])}." + ("" if warning else grant_note(doc["profile"], grant)))
        if warning:
            lines.insert(0, warning)
        else:
            lines += _old_grant_once(root, doc, grant)
    lines += [one_line(item, 300) + "." for item in _leftovers()]
    repeats = friction(root)
    if repeats:
        lines.append(f"{len(repeats)} block(s) happened more than once. Run `python3 scripts/studio/studio.py friction` and fix the cause.")
        lines += _long_chain(root, repeats)
    if doc["state"] == "event" and judges_missing(root):
        # D-077: a lock written before the judges line existed. The builder is asked once, now, not at submission.
        lines.append("The lock predates D-077: `live-demo.md` does not say how judges see the demo. Before other work, ask the "
                     "builder (live on stage, by URL with its address, from a video, or from the repository), write the answer "
                     "under \"How judges see it\", then run `ideation.py check --lock`.")
    if doc["state"] == "prototype" and measure_missing(root):
        # D-080: asked once, now, while the recording can still be built, not at graduate.
        lines.append("The lock does not say how its kill metric is measured. Before other work, ask the builder what is recorded, "
                     "where it is written and who reads it, give them the line \"- Measured by: ...\" for `lock.md`, then run "
                     "`ideation.py check --lock`.")
    behind, release, integration = unpromoted(root, doc)
    late = late_checkpoint(root, doc, release, integration)
    if late:
        lines.append(late)
    if behind and doc["state"] == "event":
        # Judges open the release branch. Work that only reached the integration branch is invisible to them.
        lines.append(f"{one_line(release)} is {behind} commit(s) behind {one_line(integration)}. Before submitting, promote it: "
                     "`scripts/studio/land.py promote`, then the builder approves.")
    return "\n".join(lines)


def late_checkpoint(root: Path, doc: dict[str, Any], release: str, integration: str) -> str:
    """The card's line when the oldest landed work waited too long for its review; land.py says the same at each landing (D-105)."""
    every = {"event": 3, "prototype": 24}.get(doc["state"])
    if not every or doc["profile"]["integration"]["mode"] != "trunk":
        return ""
    try:
        git = lambda *args: subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10).stdout.split()  # noqa: E731
        numbers = [int(name[11:]) for name in git("tag", "--list", "checkpoint-*") if re.fullmatch(r"checkpoint-[1-9][0-9]*", name)]
        base = f"checkpoint-{max(numbers)}" if numbers else f"origin/{release}"
        times = [int(at) for at in git("log", "--format=%ct", f"{base}..origin/{integration}", "--") if at.isdigit()]
    except (OSError, subprocess.SubprocessError):
        return ""
    waited = (dt.datetime.now(dt.timezone.utc).timestamp() - min(times)) / 3600 if times else 0
    return (f"The checkpoint is late: the oldest landed work has waited {waited:.0f} hours for its review, and this state asks for one "
            f"every {every}. Run `scripts/studio/land.py checkpoint` before new work.") if waited > every else ""


def unpromoted(root: Path, doc: dict[str, Any]) -> tuple[int, str, str]:
    """How many commits the integration branch holds that the release branch does not. Local refs only."""
    import subprocess

    def git(*args: str) -> str:
        try:
            done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return ""
        return done.stdout.strip() if done.returncode == 0 else ""

    integration = doc["profile"]["merge"]["integration_branch"]
    release = (doc["profile"]["merge"]["release_branch"]
               or git("symbolic-ref", "--short", "refs/remotes/origin/HEAD").removeprefix("origin/") or "main")
    count = git("rev-list", "--count", f"origin/{release}..origin/{integration}")
    return (int(count) if count.isdigit() else 0), release, integration


def set_value(doc: dict[str, Any], key: str, raw: str) -> dict[str, Any]:
    if key.startswith("profile.delegate") or (key == "profile" and '"delegate"' in raw):
        raise ValueError(f"cannot set {key}: only studio.py delegate writes the grant")
    # A command is text even when it parses as JSON: `true` is a shell command, not a boolean.
    last = key.rsplit(".", 1)[-1]
    text_keys = last.endswith(("_cmd", "_branch")) or last == "method" or key in ("state", "plan", "research", "design", "stacking")
    try:
        value = raw if text_keys else json.loads(raw)
    except json.JSONDecodeError:
        value = raw
    caps = doc["capabilities"]
    # An alias is written into agent frontmatter later: one plain token only.
    if key.startswith("budget.models.") and not (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._\[\]-]+", value)):
        raise ValueError(f"cannot set {key}: a model alias is letters, digits and . _ [ ] - only, on one line")
    if key == "state":
        value = STATE_ALIASES.get(value, value)
        if value != doc["state"]:
            # A project changes state on purpose. One audit round follows, so the new
            # bar is applied to what already exists and not only to what comes next.
            doc["audit"] = {"due": True, "reason": f"state changed from {doc['state']} to {value} on {dt.date.today().isoformat()}"}
            doc.get("overrides", {}).get("profile", {}).pop("delegate", None)  # a grant belongs to the state it was given in
        doc["state"] = value
    elif key == "plan":
        caps["plan_profile"] = value
    elif key == "research":
        caps["research"] = research_block(str(value))
    elif key == "design":
        caps["design"] = {"tool": str(value)}
    elif key == "stacking":
        if value not in ("chained", "gh-stack"):
            raise ValueError("stacking must be chained or gh-stack")
        caps["stacking"] = value
    elif key.split(".")[0] in ("profile", "budget"):
        parts = key.split(".")
        check_shape(doc["profile"] if parts[0] == "profile" else caps["budget"], parts[1:], value, key)
        node = doc.setdefault("overrides", {})
        for part in parts[:-1]:
            if not isinstance(node.get(part, {}), dict):
                raise ValueError(f"cannot set {key}: {part} is not a section")
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    else:
        raise ValueError(f"cannot set {key}: use state, plan, research, design, stacking, profile.* or budget.*")
    return recompile(doc)


def check_shape(compiled: dict[str, Any], parts: list[str], value: Any, key: str) -> None:
    """An override may not turn a section into a value, or dig below a value."""
    node: Any = compiled
    for part in parts:
        if node is None:
            return
        if not isinstance(node, dict):
            raise ValueError(f"cannot set {key}: {part} is under a value, not a section")
        node = node.get(part)
    if isinstance(node, dict) and not isinstance(value, dict):
        raise ValueError(f"cannot set {key}: it is a section, set one of its keys instead")


def lookup(doc: dict[str, Any], dotted: str) -> Any:
    node: Any = doc
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            raise ValueError(f"no such field: {dotted}")
        node = node[part]
    return node


# --- decision log -----------------------------------------------------------------

COPYLEFT = re.compile(r"(?<![a-z])(?:a?gpl|eupl|osl|sspl)(?:v\d)?(?![a-z])|\b(?:gnu (?:affero )?general|european union|server[\s-]side) public licen[cs]e"
                     r"|\bopen software licen[cs]e", re.IGNORECASE)  # GPL, AGPL, EUPL, OSL, SSPL by name (D-021); not LGPL
EXCEPTION = re.compile(r"with[\s-]+(?:the\s+)?(?:(?:gpl-[\d.]+-)?linking|classpath|gcc[\s-]+runtime[\s-]+library|gcc)[\s-]+exception[\w.-]*",
                       re.IGNORECASE)  # the three exceptions of the order, in prose and as SPDX ids (D-021)
LIFTED = re.compile(rf"[\s\d.+v(-]*(?:only|or[- ]later)?[\s-]*(?:compatible|{EXCEPTION.pattern})",
                    re.IGNORECASE)  # what may follow the name and lift it: "-compatible", "with linking exception" (D-021)
LICENCE_ID = re.compile(r"(?<![a-z])(?:mit|bsd|isc|apache|zlib|unlicense|mpl)(?![a-z])|[a-z]{2,}[\w.+-]*\d", re.IGNORECASE)  # an option that names a licence
LGPL = re.compile(r"(?<![a-z])lgpl(?:v\d)?(?![a-z])|\bgnu (?:lesser|library) general public licen[cs]e", re.IGNORECASE)  # D-014


def names_copyleft(cell: str) -> bool:
    """D-021. Answers: a Licence or Embeds cell that names a licence which forces publishing the app's source. A name does not
    count after "not" or "non", before "compatible", or before "with" and the linking, Classpath or GCC Runtime Library
    exception. A part (split at commas, semicolons, "/", "&", " + " and a line break) blocks when one of its options names
    copyleft and no option is clean: an option of its "OR" is clean when it names a licence (MIT, BSD, an id with a digit)
    and no copyleft. "AND" does not split, so it never lifts. No SPDX parser: a part with an AND is one option."""
    def named(option: str) -> bool:
        bare = EXCEPTION.sub(lambda e: " " * len(e.group()), option)  # a GPL id inside the exception's own name is not a name
        return any(not (LIFTED.match(option, m.end()) or re.search(r"\b(?:not|non)[\s-]*$", option[:m.start()], re.IGNORECASE))
                   for m in COPYLEFT.finditer(bare))

    def blocks(part: str) -> bool:
        options = [part] if re.search(r"\sand\s", part, re.IGNORECASE) else re.split(r"\s+or\s+(?!(?:any\s+)?(?:later|newer)\b)", part, flags=re.IGNORECASE)
        return any(named(option) for option in options) and not any(LICENCE_ID.search(option) and not named(option) for option in options)

    return any(blocks(part) for part in re.split(r"<br\s*/?>|[,;&/]|\s\+\s", cell, flags=re.IGNORECASE))


def split_asset(asset: str) -> tuple[str, str]:
    """A table asset "component (library)" as its component and library; the library is empty for a row with none."""
    component, _, library = asset.rpartition("(")  # the last bracket is the library: "Map tiles (offline) (Tilemaker)"
    return component.strip(), library.rstrip().rstrip(")").strip()


def copyleft_allowed(lock: str, asset: str) -> bool:
    """D-008. Answers: shipping a component whose licence forces publishing the app's source. A copyleft asset may ship when
    lock.md says the app is open source or not distributed (absent means closed and distributed), or when one of its
    "- Licence exception: <asset>: <reason>" lines names the asset and gives a reason: the library when the row names one,
    the component when it names none (D-021). "Licence" and "License", "open source" and "open-source" read alike. "Overruled
    gate" waives idea gates only and is not read here (D-012)."""
    lock = re.sub(r"<!--.*?-->", "", lock, flags=re.DOTALL)
    found = re.search(r"^- Distribution:\s*(.+)$", lock, re.MULTILINE)
    if found and re.match(r"open[ -]source|not distributed", found.group(1).strip(), re.IGNORECASE):
        return True
    name = split_asset(asset)[1] or split_asset(asset)[0]  # "Voice (Piper)": the library; "Atlas": the component
    for named, _, reason in (line.partition(":") for line in re.findall(r"^- Licen[cs]e exception:[ \t]*(.*)$", lock, re.MULTILINE)):
        reason = reason.strip()
        if not reason or re.fullmatch(r"<[^<>]*>", reason) or reason.lower() in ("none", "n/a", "na", "tbd", "-", "?"):
            continue  # no answer, no exception
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", named, re.IGNORECASE):
            return True
    return False


def attribution_cells(root: Path) -> tuple[list[list[str]], str]:
    """The rows of docs/ATTRIBUTION.md as cells, and the text of lock.md. No file, no rows; no lock, no text."""
    path, lock = root / ATTRIBUTION, root / ".product-studio/ideation/lock.md"
    return table_cells(path.read_text() if path.is_file() else ""), lock.read_text() if lock.is_file() else ""


def table_cells(text: str) -> list[list[str]]:
    """The rows of the Markdown table in a text as cells, without its header and rule lines."""
    return [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines() if line.lstrip().startswith("|")][2:]


def landed_file(root: Path, ref: str, path: str | Path) -> str:
    """D-017, D-018. A file as it is on a local ref, for example origin/dev. Empty on any failure. No fetch."""
    try:
        done = subprocess.run(["git", "-C", str(root), "show", f"{ref}:./{path}"],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


def lgpl_flags(root: Path, lock: str | None = None) -> list[str]:
    """D-014. LGPL in a Licence or Embeds cell is flagged with its obligation, never blocked. Open source, not distributed,
    a Licence exception, or a row the writer classed copyleft (it blocks by its class) raise no flag. The argument lock is
    the landed text of lock.md (D-017); None reads the checkout."""
    cells, words = attribution_cells(root)
    words = words if lock is None else lock
    flags = []
    for row in cells:
        if len(row) < 2 or row[1].lower() == "copyleft" or copyleft_allowed(words, row[0]):
            continue
        named = next(((label, cell) for label, cell in (("Licence", row[2] if len(row) > 2 else ""),
                                                         ("Embeds", row[5] if len(row) > 5 else "")) if LGPL.search(cell)), None)
        if named:
            component, library = split_asset(row[0])
            hint = (f"; a Licence exception names only the component {component}: write \"- Licence exception: {library}: <reason>\""
                    if library and copyleft_allowed(words, component) else "")
            flags.append(f"licences: {row[0]}: its {named[0]} cell names {named[1]}, an LGPL licence: "
                         f"link it dynamically, or ship what lets a user relink the app{hint}")
    return flags


def row_risk(row: list[str], words: str, why: str, note: str = "") -> str:
    """The entry for one row of the table when its class is NC, research-only, or copyleft with no exemption in words (the text
    of lock.md), or its Licence or Embeds cell names a copyleft licence (D-008, D-021). Empty when the row raises nothing. The argument why
    ends a copyleft entry and note ends an NC one."""
    if len(row) < 2:
        return ""
    if row[1].lower() in ("nc", "research-only"):
        return f"{row[0]} ({row[1]}{': ' + note if note else ''})"
    if copyleft_allowed(words, row[0]):
        return ""
    if row[1].lower() == "copyleft":
        return f"{row[0]} (copyleft: {why})"
    # A class that hides embedded GPL fails open (D-008, orchestrator); before D-008 the file has no Embeds cell.
    named = next(((label, cell) for label, cell in (("Licence", row[2] if len(row) > 2 else ""),
                                                     ("Embeds", row[5] if len(row) > 5 else "")) if names_copyleft(cell)), None)
    return f"{row[0]} ({row[1]}, but its {named[0]} cell names {named[1]}: the class of the row should be copyleft; {why})" if named else ""


def risky_licences(root: Path, lock: str | None = None, ref: str = "", table: str = "") -> list[str]:
    """The assets in docs/ATTRIBUTION.md whose class is NC, research-only, or copyleft unless lock.md allows it. No file, no assets.
    The argument lock is the landed text of lock.md on ref (D-017) and table the landed text of the table (D-018); None and
    "" read the checkout alone. A risky row of the landed table that the checkout drops or changes still counts."""
    cells, checkout = attribution_cells(root)
    words = checkout if lock is None else lock
    standing = ("its licence forces publishing the app's source; replace it, or the builder lands "
                "\"- Licence exception: <asset>: <reason>\" in lock.md (it counts once it is on the integration branch)")

    def why(row: list[str]) -> str:
        if lock is not None and copyleft_allowed(checkout, row[0]):
            return (f"lock.md in this checkout exempts it, but that line is not on {ref} (run git fetch if the builder has "
                    "landed it): an exemption counts once the builder "
                    "has landed it (a change to lock.md is a pull request for the builder)")
        component, library = split_asset(row[0])
        if library and (copyleft_allowed(words, component) or copyleft_allowed(checkout, component)):
            return (f"a Licence exception names only the component {component}, and the row names the library {library}: "
                    f"write \"- Licence exception: {library}: <reason>\" in lock.md (it counts once it is on {ref or 'the integration branch'})")
        return standing

    found = [(row[0], row_risk(row, words, why(row))) for row in cells if len(row) > 1]
    risky = [entry for _, entry in found if entry]
    named = {asset for asset, entry in found if entry}
    dropped = (f"docs/ATTRIBUTION.md on {ref} lists it; this checkout drops or changes the row: that counts once the builder has "
               "landed it (a change to docs/ATTRIBUTION.md is a pull request for the builder; run git fetch if it has landed)")
    for row in table_cells(table):
        entry = row_risk(row, words, dropped, dropped) if len(row) > 1 and row[0] not in named else ""
        if entry:
            risky.append(entry)
            named.add(row[0])
    return risky


# --- dated memory and the retro ---------------------------------------------------
# P1-20, spec 4.9 and 4.6. Answers: a note that says "currently" is a claim with no date, and the next session cannot tell
# whether it still holds (matt chief-of-staff, "write history, not the present"). A change is a new dated entry that
# marks the old one superseded. The retro runs on about 1 session in 5 and makes one change at most.

NOTES = Path("docs/agent/notes")
RETRO_LOG = Path(".product-studio/retro-log.jsonl")  # land.py: low findings, kept from the fixer (D-004)
RETRO = Path(".product-studio/retro.json")  # the session counter and the changes made: one machine's, git-ignored
RETRO_EVERY = 5
RETRO_CHANGES = ("add", "move", "remove")  # a mechanism added, prose moved into a check, or a mechanism removed
RETRO_LOOKS = "navigation, missing checks, standards, instruction-file bloat, tool economy, information access"
NOW_WORD = re.compile(r"\bcurrently\b", re.IGNORECASE)


def refuse_now_words(*texts: str) -> None:
    """An entry in docs/agent/ is history: it carries a date and a commit, never the word "currently"."""
    if any(NOW_WORD.search(text or "") for text in texts):
        raise ValueError('"currently" is not written into docs/agent/: an entry is true at a date and a commit, '
                         "so say what was true then, or write a new entry that supersedes the old one")


def add_note(root: Path, title: str, text: str, *, supersedes: str = "") -> str:
    """One wiki-style note in docs/agent/notes/, with its date and the commit it was true at. A change is a new note."""
    title, text = one_line(title, 120), text.strip()
    if not title or not text:
        raise ValueError("a note needs a title and its text")
    refuse_now_words(title, text)
    folder = root / NOTES
    numbers = [int(m.group(1)) for path in folder.glob("N-*.md") if (m := re.match(r"N-(\d+)", path.name))]
    new_id = f"N-{max(numbers, default=0) + 1:03d}"
    if supersedes:
        old = folder / f"{supersedes}.md"
        body = old.read_text() if old.is_file() else ""
        changed, count = re.subn(r"^- Status: active$", f"- Status: superseded by {new_id}", body, count=1, flags=re.MULTILINE)
        if not count:
            raise ValueError(f"cannot supersede {supersedes}: " + ("it is not active" if body else "no such note"))
        old.write_text(changed)
    lines = [f"# {new_id} · {dt.date.today().isoformat()} · {title}", f"- Commit: {_commit(root) or 'none'}"]
    if supersedes:
        lines.append(f"- Supersedes: {supersedes}")
    lines += ["- Status: active", "", text, ""]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{new_id}.md").write_text("\n".join(lines))
    return new_id


def _retro_state(root: Path) -> dict[str, Any]:
    try:
        found = json.loads((root / RETRO).read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return found if isinstance(found, dict) else {}


def _retro_write(root: Path, found: dict[str, Any]) -> None:
    (root / RETRO).parent.mkdir(parents=True, exist_ok=True)
    (root / RETRO).write_text(json.dumps(found, indent=2) + "\n")


def retro_due(root: Path, doc: dict[str, Any]) -> str:
    """Count one session and say whether this one carries the retro. One retro per window of five sessions: the first
    session that follows logged friction, or else the fifth. Event and prototype have one retro, at graduate."""
    if doc["profile"].get("retro") != "sampled":
        return "one retro, at graduate"
    found = _retro_state(root)
    sessions = int(found.get("sessions", 0)) + 1
    path = root / FRICTION
    logged = len(path.read_text().splitlines()) if path.is_file() else 0
    fresh = logged > int(found.get("friction_seen", 0))  # friction logged since the last session counted
    window = (sessions - 1) // RETRO_EVERY
    due = found.get("window_due") != window and (fresh or sessions % RETRO_EVERY == 0)
    found.update(sessions=sessions, friction_seen=logged)
    if due:
        found["window_due"] = window
    _retro_write(root, found)
    if not due:
        return "no retro this session"
    return (f"Retro due (checkpoint {window + 1}" + (", friction came first" if fresh else "") + "). Read friction.jsonl "
            "(studio.py friction), the low findings (studio.py retro), the human-load numbers (studio.py metrics) and the gate history (studio.py runs). "
            f"Look at: {RETRO_LOOKS}. Make one change at most: add a mechanism, move prose into a check, or remove "
            "one. Record it with studio.py decide, citing the failure it answers, then studio.py retro --done <D- id> --change <add|move|remove>.")


def retro_log(root: Path) -> str:
    """D-004: the low findings land.py logged instead of sending them to the fixer, one line each."""
    path = root / RETRO_LOG
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.is_file() else []
    if not rows:
        return "no low findings logged"
    return "\n".join(f"{row.get('date', '')} {str(row.get('commit', ''))[:12]} {row.get('lens', '')}: {row.get('summary', '')} "
                     f"({row.get('path') or 'no path'})" for row in rows)


def retro_done(root: Path, doc: dict[str, Any], decision: str, change: str) -> str:
    """Record the retro's one change: an active D- that cites its failure. A second change in the same checkpoint is refused."""
    decision, change = decision.strip(), change.strip().lower()
    if change not in RETRO_CHANGES:
        raise ValueError(f"--change is one of {', '.join(RETRO_CHANGES)}")
    path = root / DECISIONS
    found = re.search(rf"^## {re.escape(decision)} .*?(?=^## |\Z)", path.read_text() if path.is_file() else "", re.MULTILINE | re.DOTALL)
    if not decision.startswith("D-") or not found:
        raise ValueError(f"{decision or 'no id'} is not a D- entry in {DECISIONS}: record the change with studio.py decide first")
    if "- Status: active" not in found.group(0) or re.search(r"^- Why: (not recorded)?$", found.group(0), re.MULTILINE):
        raise ValueError(f"{decision} must be active and say, in --why, the failure it answers")
    state = _retro_state(root)
    if doc["profile"].get("retro") == "sampled":
        window = (int(state.get("sessions", 0)) - 1) // RETRO_EVERY
        if state.get("window_due") != window:
            raise ValueError("no retro is open in this checkpoint: studio.py retro --due says when one is")
        checkpoint = f"window-{window + 1}"
    else:
        checkpoint = "graduate"
    changes = state.get("changes", [])
    if any(item.get("checkpoint") == checkpoint for item in changes):
        raise ValueError(f"one change per checkpoint: {checkpoint} already has one ({next(i['decision'] for i in changes if i.get('checkpoint') == checkpoint)})")
    changes.append({"checkpoint": checkpoint, "decision": decision, "change": change, "date": dt.date.today().isoformat(),
                    "commit": _commit(root) or "none"})
    _retro_write(root, {**state, "changes": changes})
    return f"retro change recorded for {checkpoint}: {change} ({decision}). No second change in this checkpoint."


def decide(root: Path, text: str, why: str, *, kind: str = "decision", supersedes: str = "",
           lanes: str = "", revisit: str = "") -> str:
    """Append one entry. A decision is written once; a change is a new entry that supersedes."""
    prefix = "A" if kind == "assumption" else "D"
    path = root / DECISIONS
    body = path.read_text() if path.is_file() else (
        "# Decisions\n\nWritten once. A decision changes only through a new entry that supersedes it,\n"
        "and only with new data. `A-###` entries are assumptions, each with the signal that would revisit it.\n"
    )
    numbers = [int(n) for n in re.findall(rf"^## {prefix}-(\d+)", body, re.MULTILINE)]
    new_id = f"{prefix}-{max(numbers, default=0) + 1:03d}"
    refuse_now_words(text, why, lanes, revisit)
    if supersedes:
        found = re.search(rf"^## {re.escape(supersedes)} .*?(?=^## |\Z)", body, re.MULTILINE | re.DOTALL)
        if not found:
            raise ValueError(f"cannot supersede {supersedes}: no such entry")
        # Only this entry's own status line: a lazy match across entries would rewrite the next one.
        entry, count = re.subn(r"^- Status: active$", f"- Status: superseded by {new_id}", found.group(0), count=1, flags=re.MULTILINE)
        if not count:
            raise ValueError(f"cannot supersede {supersedes}: it is not active")
        body = body[:found.start()] + entry + body[found.end():]
    lines = [f"\n## {new_id} · {dt.date.today().isoformat()} · {text.strip()}", f"- Why: {why.strip() or 'not recorded'}"]
    if supersedes:
        lines.append(f"- Supersedes: {supersedes}")
    if lanes:
        lines.append(f"- Affected lanes: {lanes}")
    if kind == "assumption":
        lines.append(f"- Revisit when: {revisit.strip() or 'not recorded'}")
    lines.append(f"- Commit: {_commit(root) or 'none'}")  # what the entry was true at (spec 4.9)
    lines.append("- Status: active")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    return new_id


# --- self-patch and consolidation -------------------------------------------------
# P1-23. Answers: a failure that keeps recurring is fixed by hand in place, with no review, in the files that gate every
# later change (the same cause as friction repeating: the project is missing a rule). A patch to .claude/ or the bundle is
# a pull request, always sensitive, so it stacks for the builder. Consolidation answers notes that drift: an id cited after
# it was superseded, a note nobody links to, two open decisions that say the same, a date word that goes stale.

PATCH_MIN = 2  # a failure must have happened at least this often before the factory patches itself for it
RECORDS = Path("docs/learning/records")
DATE_WORDS = re.compile(r"\b(today|yesterday|currently)\b", re.IGNORECASE)
CONTRADICTIONS = ("Brief for one agent (a script cannot judge meaning): read docs/agent/notes/, the decision log and "
                  "docs/learning/records/, and list pairs of active entries that contradict each other, with both ids. Change "
                  "nothing: report the pairs, and the builder rules on each (studio.py decide --supersedes).")


def failure_count(root: Path, failure: str) -> int:
    """Lines of friction.jsonl and of the run trace that mention the failure. Case and word order do not matter."""
    needle = failure.strip().lower().split()  # every word must appear in the line, in any order
    if not needle:
        return 0
    total = 0
    for name in (FRICTION, RUNS):
        path = runs_file(root) if name == RUNS else root / name
        total += sum(all(word in line.lower() for word in needle) for line in (path.read_text().splitlines() if path.is_file() else []))
    return total


def retro_patch(root: Path, doc: dict[str, Any], what: str, failure: str) -> str:
    """The branch name and the pull request body for a patch to .claude/ or the bundle. Edits nothing."""
    if doc["profile"].get("retro") != "sampled":
        raise ValueError("self-patching is a production practice: an event or a prototype has one retro, at graduate")
    what, failure = one_line(what, 200), one_line(failure, 200)
    if not what or not failure:
        raise ValueError('retro --patch "<what>" needs --answers "<failure>"')
    count = failure_count(root, failure)
    if count < PATCH_MIN:
        raise ValueError(f"no patch: \"{failure}\" occurred {count} time(s) in friction.jsonl and the run trace, {PATCH_MIN} are needed. "
                         "A failure seen once is watched, not patched")
    slug = re.sub(r"[^a-z0-9]+", "-", what.lower()).strip("-")[:40] or "patch"
    body = (f"## Self-patch: {what}\n\nAnswers: {failure} ({count} occurrences in friction.jsonl and the run trace).\n\n"
            "Change: <fill in: the one mechanism this adds, moves or removes, and why it answers that failure>.\n\n"
            "Touches `.claude/**`, `scripts/studio/**` or the product-studio bundle: always a sensitive path, so it stacks "
            "for the builder and is never merged automatically. Never edit these files in place; open this pull request. "
            "Record the change with studio.py decide and studio.py retro --done.")
    return f"branch: self-patch/{slug}\n\n{body}"


def consolidate(root: Path, doc: dict[str, Any]) -> str:
    """The weekly pass over notes, the decision log and learning records. It flags and never fixes."""
    if doc["profile"].get("retro") != "sampled":
        raise ValueError("consolidate is a production practice")
    files = sorted((root / NOTES).glob("N-*.md")) + [root / DECISIONS] + sorted((root / RECORDS).rglob("*.md"))
    files = [path for path in files if path.is_file()]
    texts = {path: path.read_text() for path in files}
    rel = lambda path: str(path.relative_to(root))  # noqa: E731
    flags: list[str] = []
    superseded: set[str] = set()
    for path, text in texts.items():
        for entry in re.split(r"(?m)^(?=#{1,2} [NDA]-\d+ )", text):
            head = re.match(r"#{1,2} ([NDA]-\d+) ", entry)
            if head and re.search(r"^- Status: superseded by", entry, re.MULTILINE):
                superseded.add(head.group(1))
    for path, text in texts.items():
        for number, line in enumerate(text.splitlines(), 1):
            if line.startswith(("- Supersedes:", "- Status:")):
                continue  # a link to the old entry is how a change is recorded
            for found in re.findall(r"\b[NDA]-\d+\b", line):
                if found in superseded and not re.match(rf"#{{1,2}} {found} ", line):
                    flags.append(f"{rel(path)}:{number}: cites {found}, which was superseded")
            word = DATE_WORDS.search(line)
            if word:
                flags.append(f"{rel(path)}:{number}: relative date word \"{word.group(1)}\": write the date")
    everything = [p for p in [*(root / "docs").rglob("*.md"), root / "AGENTS.md", root / "CLAUDE.md"] if p.is_file()]
    for note in sorted((root / NOTES).glob("N-*.md")):
        note_id = note.stem.split(" ")[0]
        if not any(other != note and re.search(rf"\b{re.escape(note_id)}\b", other.read_text()) for other in everything):
            flags.append(f"{rel(note)}: orphan, no other file links to {note_id}")
    log = texts.get(root / DECISIONS, "")
    open_entries = []
    for entry in re.split(r"(?m)^(?=## D-\d+ )", log):
        head = re.match(r"## (D-\d+) · [^·]*· (.+)", entry)
        lanes = re.search(r"^- Affected lanes: (.+)$", entry, re.MULTILINE)
        if head and lanes and "- Status: active" in entry:
            open_entries.append((head.group(1), head.group(2).strip().lower(), lanes.group(1).strip().lower()))
    for i, (first, title, lanes) in enumerate(open_entries):
        for second, other_title, other_lanes in open_entries[i + 1:]:
            if lanes == other_lanes and difflib.SequenceMatcher(None, title, other_title).ratio() >= 0.85:
                flags.append(f"{rel(root / DECISIONS)}: {first} and {second} are open on the same lanes with near-identical titles")
    flags = [flag for flag in flags if flag]
    head = (f"{len(flags)} flag(s). Nothing was changed." if flags else "No flags. Nothing was changed.")
    return "\n".join([head, *flags, "", CONTRADICTIONS])


# --- parking ----------------------------------------------------------------------
# P0-4: an unknown that stops one branch becomes a Q- with the act that would settle it; everything else goes on.
# Answers: a missing decision stopped whole sessions (Diaphana parked it and kept the other lanes moving).
# An A- (assumption) never blocks. task_admission.py and land.py summary read this file with the same pattern.

PARK_HEAD = ("# Open questions\n\nEach `Q-###` blocks only the lane or slice it names; a task for it is refused until the question is closed.\n"
             "Close one with `studio.py park --close Q-### --answer \"<text>\"`. An assumption is an `A-` in DECISIONS.md and never blocks.\n")


# What `Blocks:` can name, the same pattern as task_admission.py: a behaviour, a demo step, a fix slice or a slice.
BLOCK_ID = re.compile(r"(?<![\w-])(?:BH-\d{3}|DS-\d{2}|FX-\d{3}|slice-\d+)(?![\w-])", re.IGNORECASE)


def team_lanes(root: Path) -> list[str] | None:
    """The lane names of .product-studio/team.json, or None when there is no readable team file."""
    try:
        lanes = json.loads((root / ".product-studio/team.json").read_text()).get("lanes", [])
    except (OSError, json.JSONDecodeError, AttributeError):
        return None
    return [str(lane.get("name")) for lane in lanes if isinstance(lane, dict) and lane.get("name")] if isinstance(lanes, list) else []


def park(root: Path, question: str, settle: str, blocks: str) -> str:
    """Append one open Q-. It needs the act that would settle it and the one lane or slice it blocks, named so that
    task_admission.py can match it: an id, or a lane of the team plan."""
    question, settle, blocks = one_line(question, 300), one_line(settle, 300), one_line(blocks, 80)
    refuse_now_words(question, settle)
    if not question or not settle or not blocks:
        raise ValueError("a parked question needs the question, --settle (the act that would settle it) and --blocks (a lane or slice)")
    lanes = team_lanes(root)
    named_lane = any(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", blocks, re.IGNORECASE) for name in lanes or [])
    if not BLOCK_ID.search(blocks) and not named_lane:
        known = f"or a lane of .product-studio/team.json ({', '.join(lanes)})" if lanes else "(a lane counts once .product-studio/team.json names it)"
        raise ValueError(f"--blocks {blocks!r} names nothing a task can be matched against: name an id (BH-###, DS-##, FX-###, slice-N) {known}")
    path = root / OPEN_QUESTIONS
    body = path.read_text() if path.is_file() else PARK_HEAD
    numbers = [int(n) for n in re.findall(r"^## Q-(\d+)", body, re.MULTILINE)]
    new_id = f"Q-{max(numbers, default=0) + 1:03d}"
    lines = [f"\n## {new_id} · {dt.date.today().isoformat()} · {question}", f"- Blocks: {blocks}", f"- Settled by: {settle}",
             f"- Commit: {_commit(root) or 'none'}", "- Status: open"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    return new_id


def close_park(root: Path, qid: str, answer: str) -> None:
    """Close an open Q- and store the ruling word for word, so it is never asked again."""
    path = root / OPEN_QUESTIONS
    body = path.read_text() if path.is_file() else ""
    found = re.search(rf"^## {re.escape(qid)} · .*?(?=^## |\Z)", body, re.MULTILINE | re.DOTALL)
    if not found:
        raise ValueError(f"no such question: {qid}")
    if not answer.strip():
        raise ValueError("closing a question needs --answer, the ruling word for word")
    refuse_now_words(answer)
    entry, count = re.subn(r"^- Status: open$", f"- Status: closed\n- Answer: {one_line(answer, 400)}", found.group(0), count=1, flags=re.MULTILINE)
    if not count:
        raise ValueError(f"{qid} is already closed")
    path.write_text(body[:found.start()] + entry + body[found.end():])
    rule(root, one_line(re.match(rf"## {re.escape(qid)} · [^·]+· (.*)", found.group(0)).group(1), 300), answer)


# --- glossary ---------------------------------------------------------------------
# P1-16: the project's own words. The file appears at the first resolved term, never before.

GLOSSARY = "GLOSSARY.md"
GLOSSARY_HEAD = ("# Glossary\n\nThe project's own words, one meaning each. Briefs and tickets use these terms.\n"
                 "A definition changes only on purpose: `studio.py term \"<term>\" \"<definition>\" --supersede`.\n\n")


def glossary_terms(root: Path) -> dict[str, str]:
    path = root / GLOSSARY
    found = re.findall(r"^- \*\*(.+?)\*\*: (.*)$", path.read_text(), re.MULTILINE) if path.is_file() else []
    return dict(found)


def add_term(root: Path, term: str, definition: str, *, supersede: bool = False) -> str:
    """Add a term, or replace its definition with supersede. Keeps the file sorted. Returns added, replaced or unchanged."""
    term, definition = one_line(term, 80), one_line(definition, 400)
    if not term or not definition:
        raise ValueError("a term needs a name and a definition")
    terms = glossary_terms(root)
    key = next((name for name in terms if name.lower() == term.lower()), None)
    if key and terms[key] == definition:
        return "unchanged"
    if key and not supersede:
        raise ValueError(f"{key} is already defined: {terms[key]} (use --supersede to replace it)")
    if key:
        del terms[key]
    terms[term] = definition
    lines = [f"- **{name}**: {terms[name]}" for name in sorted(terms, key=str.lower)]
    (root / GLOSSARY).write_text(GLOSSARY_HEAD + "\n".join(lines) + "\n")
    return "replaced" if key else "added"


# --- rulings --------------------------------------------------------------------
# Answers the builder's questions (CV-1, CV-3): a ruling is stored verbatim and never asked twice.

# Only these, said alone, are a yes or a no. "Looks fine", "I guess so" and "probably ok" are neither: hedged.
APPROVALS = frozenset({"yes", "y", "approve", "approved", "go", "ship it", "lgtm"})
REFUSALS = frozenset({"no", "n", "nope", "reject", "rejected", "stop"})
INTERRUPT_CLASSES = ("irreversible", "money", "security", "critical-path")  # loop-more.md: the only reasons to stop the builder
QUESTIONS = Path(".product-studio/questions.jsonl")  # the queue: asked, waiting for the next report


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def parse_approval(answer: str) -> str:
    """"yes" or "no" only for an unambiguous word said alone; anything hedged or longer is "hedged".
    An answer with a question mark is a question back, never a yes: "yes?" is hedged."""
    if "?" in answer:
        return "hedged"
    said = _norm(answer)
    return "yes" if said in APPROVALS else "no" if said in REFUSALS else "hedged"


def rulings(root: Path) -> list[dict[str, Any]]:
    path = root / RULINGS
    found = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            found.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return found


def find_ruling(root: Path, question: str) -> dict[str, Any] | None:
    """The latest answer to this question. A plain no is an answer; a hedged approval is not: it is asked again."""
    wanted = _norm(question)
    for item in reversed(rulings(root)):
        # A record from before the three-way parser has approved False and no "approval": that was a hedge.
        hedged = item.get("approval", "hedged" if item.get("approved") is False else "") == "hedged"
        if _norm(str(item.get("question", ""))) == wanted and not hedged:
            return item
    return None


def unknown_terms(root: Path, *texts: str) -> list[str]:
    """Capitalised terms in a brief that GLOSSARY.md does not hold. Empty when there is no glossary.
    A word that only starts a sentence is not a term. A note, never a failure."""
    if not (root / GLOSSARY).is_file():
        return []
    held = {name.lower() for name in glossary_terms(root)}
    found: list[str] = []
    for text in texts:
        for match in re.finditer(r"\b[A-Z][A-Za-z0-9]*(?:\s[A-Z][A-Za-z0-9]*)*", text):
            term = match.group(0)
            if re.search(r"(^|[.!?:]\s+)$", text[:match.start()]):
                term = term.partition(" ")[2]  # the capital that starts a sentence is not a term
            if term and term.lower() not in held and term not in found:
                found.append(term)
    return found


def brief_text(item: dict[str, Any], root: Path | None = None) -> str:
    """One brief: the decision, the recommendation and reason, the proof, what each answer does. land.py prints the same shape."""
    lines = [f"Decision: {item['question']}",
             f"Recommend: {item.get('recommendation') or 'n/a'}, because {item.get('why') or 'n/a'}",
             f"Proof: {item.get('proof') or 'n/a'}"]
    if item.get("options"):
        lines.append(f"Options: {item['options']}")
    else:
        lines.append(f"If yes: {item.get('on_yes') or 'n/a'}. If no: {item.get('on_no') or 'n/a'}.")
    unknown = unknown_terms(root, *(str(item.get(key) or "") for key in ("question", "recommendation", "why", "on_yes", "on_no", "options"))) if root else []
    if unknown:
        lines.append(f"Note: not in GLOSSARY.md: {', '.join(unknown)}. Use a glossary term, or add one with studio.py term.")
    return "\n".join(lines)


def queued(root: Path) -> list[dict[str, Any]]:
    """Questions asked and not yet ruled, oldest first."""
    path = root / QUESTIONS
    found = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("question") and not find_ruling(root, str(item["question"])):
            found.append(item)
    return found


def enqueue(root: Path, question: str, recommend: str, why: str, *, interrupt: str = "", proof: str = "",
            on_yes: str = "", on_no: str = "", options: str = "") -> dict[str, Any]:
    """Record one asked question. An interrupt carries its class; without one it waits for the next report."""
    if interrupt and interrupt not in INTERRUPT_CLASSES:
        raise ValueError(f"interrupt class must be one of: {', '.join(INTERRUPT_CLASSES)}")
    item = {"question": question.strip(), "recommendation": recommend.strip(), "why": why.strip(), "proof": proof.strip(),
            "on_yes": on_yes.strip(), "on_no": on_no.strip(), "options": options.strip(), "interrupt": interrupt, "at": now()}
    path = root / QUESTIONS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


def _commit(root: Path) -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True)
    except OSError:
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def rule(root: Path, question: str, answer: str, *, approval: bool = False) -> dict[str, Any]:
    """Append one ruling with the answer verbatim. An approval also records whether it was a clear yes."""
    if not question.strip() or not answer.strip():
        raise ValueError("a ruling needs a question and the answer, word for word")
    item: dict[str, Any] = {"question": question.strip(), "answer": answer, "date": dt.date.today().isoformat(),
                            "at": now(), "commit": _commit(root)}
    if approval:
        item["approval"] = parse_approval(answer)
        item["approved"] = item["approval"] == "yes"
    path = root / RULINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


# --- pinned block -----------------------------------------------------------------

def landing(profile: dict[str, Any]) -> str:
    """The pinned rule for how work lands, which trunk mode changes."""
    integration, release = one_line(profile["merge"]["integration_branch"]), one_line(profile["merge"]["release_branch"])
    if profile.get("integration", {}).get("mode") == "trunk":
        text = (f"- Never work on the default branch. A leaf slice lands on `{integration}` with `scripts/studio/land.py commit -m <message> -- <paths>`, "
                "which runs the free gate; a sensitive or spine path goes through a pull request and `land.py auto`. "
                "`land.py checkpoint` reviews the range and asks to promote it. "
                "The default branch moves only when a person approves: `land.py promote`.")
    else:
        text = (f"- Never work on the default branch. Branch first; pull requests target `{integration}` and land only through "
                "`scripts/studio/land.py`. The default branch moves only when a person approves: `land.py promote`.")
    return text.replace("default branch", f"release branch `{release}`") if release else text


def render_pin(doc: dict[str, Any], grant: dict[str, Any] | None = None, warning: str = "") -> str:
    profile, caps = doc["profile"], doc["capabilities"]
    note = (" " + warning if warning else grant_note(profile, grant)) if grant else ""
    budget, research = caps["budget"], caps["research"]
    state, rubric = one_line(doc["state"]), one_line(profile["rubric"])
    # What says only the default is not rendered (D-057): the Search line for built-in search, "Design tool: none".
    search = [] if research["provider"] == "builtin" else [
        f"- Search: `mcp__{research['provider']}__*` is the search tool here. If it is missing, use the built-in search and say so."]
    taste = "Taste bar: `~/.product-studio/taste-board.md`. Load any `design-taste-frontend` skill before design work."
    design = [f"- {taste}"] if one_line(caps["design"]["tool"]) == "none" else [f"- Design tool: {one_line(caps['design']['tool'])}. {taste}"]
    return "\n".join([
        PIN_START,
        "## Product Studio",
        "",
        "State: `.product-studio/project.json`, written only by",
        "`python3 scripts/studio/studio.py`. Decisions: `docs/agent/DECISIONS.md`. Standards: `docs/agent/CODING_STANDARDS.md`.",
        "",
        f"- State **{state}**, merge policy `{one_line(profile['merge_policy'])}`, guardrails `{one_line(profile['guardrails'])}`, judged by {rubric}.",
        f"- Plan profile **{one_line(budget['plan'])}**: at most {budget['concurrency']} agents at once; at {budget['guard_pct']}% usage window, stop fan-out, report.",
        *search,
        *design,
        "- Agents: choose model tier and effort before briefing (`studio.py show capabilities.budget.roles`).",
        "- Write a decision once (`studio.py decide`); new data supersedes it by a new entry.",
        "- Blocked twice by one thing: fix its cause by rule, hook or setting (`studio.py friction`).",
        "- Never install, download or add an MCP server without asking.",
        "- When, outside graduate, the builder asks for a judgment, plan or ADRs after the event or prototype, put `/product-studio:graduate` in the answer's first line and stop there: graduate gathers evidence before any verdict.",
        landing(profile),
        *([f"- A delegate grant is on until {one_line(grant['until'])}; after that it is off." + note] if grant else []),
        PIN_END,
    ])


def pin(root: Path, doc: dict[str, Any], *, remove: bool = False) -> str:
    """Write, refresh or remove the block in AGENTS.md. Text outside the markers is never touched."""
    agents = root / "AGENTS.md"
    text = agents.read_text() if agents.is_file() else ""
    has = PIN_START in text and PIN_END in text
    grant = None if remove else granted(root, doc)
    block = "" if remove else render_pin(doc, grant, still_moves(root, doc, grant))
    if has and text.index(PIN_END) < text.index(PIN_START):
        raise ValueError("the Product Studio block in AGENTS.md is damaged (its end marker comes before its start): fix it by hand, nothing was changed")
    if has:
        head, rest = text.split(PIN_START, 1)
        tail = rest.split(PIN_END, 1)[1]
        text = head.rstrip("\n") + ("\n\n" if head.strip() else "") + block + tail
    elif not remove:
        text = text.rstrip("\n") + ("\n\n" if text.strip() else "") + block + "\n"
    if text.strip():
        agents.write_text(text.strip("\n") + "\n")
    elif agents.is_file():
        agents.unlink()
    # Claude Code reads AGENTS.md on its own only when no CLAUDE.md exists beside it.
    claude = root / "CLAUDE.md"
    if remove and not agents.is_file() and claude.is_file():
        kept = [line for line in claude.read_text().splitlines(keepends=True) if line.rstrip("\r\n") != "@AGENTS.md"]
        claude.write_text("".join(kept))
    if not remove and claude.is_file() and "@AGENTS.md" not in claude.read_text():
        claude.write_text("@AGENTS.md\n\n" + claude.read_text())
    doc["pin"] = {"offered": True, "accepted": not remove}
    return "removed" if remove else ("refreshed" if has else "written")


# --- growth loop ----------------------------------------------------------------
# P1-15, spec 3.6. Answers: delegating the work must not mean losing the understanding; the builder should be able to
# explain every spine decision afterwards (from matt `teach`). The scores read the builder's own answers, never a guess.

SIGNALS = Path(".product-studio/learning/signals.jsonl")  # git-ignored with the rest of learning/; never leaves the repo
# Weight toward "gap" per event (spec 3.6). A later wait-what on the same decision is the second clarification: also +1.
SIGNAL_WEIGHTS = {
    "wait-what": 1,       # /wait-what, or a "what does X mean" follow-up on a brief
    "explain-off": 2,     # an explain-back the agent rated off
    "you-decide": 1,      # "you decide" or no reason, counted only on a concept already at +2 or more
    "reversed": 2,        # a ruling reversed later for a reason the original brief contained
    "explain-right": -2,  # an explain-back rated right, without help
    "override": -3,       # an override with a correct reason the agent did not give
}
SIGNAL_EVENTS = (*SIGNAL_WEIGHTS, "lesson")  # `lesson`: the agent wrote a lesson on the concept
GAP, WINDOW, OWNED_DAYS, SILENCE_DAYS, LESSON_DAYS, SKIPS = 4, 10, 7, 30, 7, 3


def signals(root: Path) -> list[dict[str, Any]]:
    return _jsonl(root / SIGNALS)


def _day(item: dict[str, Any]) -> dt.date:
    try:
        return dt.date.fromisoformat(str(item.get("at", ""))[:10])
    except ValueError:
        return dt.date.min


def concept_scores(events: list[dict[str, Any]], today: dt.date) -> dict[str, dict[str, Any]]:
    """Every tracked concept: its score over its last 10 tagged decisions, and whether it is a gap, owned or silenced.
    Pure: the same log and day give the same answer."""
    found: dict[str, dict[str, Any]] = {}
    for concept in dict.fromkeys(str(item.get("concept") or "") for item in events):
        if not concept:
            continue
        mine = [(number, item) for number, item in enumerate(events, 1) if item.get("concept") == concept]
        decisions = list(dict.fromkeys(str(item["decision"]) for _, item in mine if item.get("decision")))
        window = set(decisions[-WINDOW:])
        scored = [(number, item) for number, item in mine
                  if item.get("event") in SIGNAL_WEIGHTS and str(item.get("decision") or "") in window]
        unclear = {str(item["decision"]) for _, item in scored if item["event"] == "wait-what"}
        score, behind = 0, []
        for number, item in scored:
            if item["event"] == "wait-what" and len(unclear) < 2:
                continue  # asking is never penalised as such: only confusion that repeats across decisions counts
            if item["event"] == "you-decide" and score < 2:
                continue  # a click alone is never counted against the builder
            score += SIGNAL_WEIGHTS[item["event"]]
            behind.append(number)
        rights = sorted(_day(item) for _, item in mine if item.get("event") == "explain-right")
        declines = [_day(item) for _, item in mine if item.get("event") == "declined"]
        owned = len(rights) >= 2 and (rights[-1] - rights[0]).days >= OWNED_DAYS  # storage strength, not fluency
        silenced = len(declines) >= 2 and (today - declines[-1]).days < SILENCE_DAYS
        found[concept] = {"score": score, "events": behind, "decisions": len(window),
                          "unclear": len({str(events[n - 1]["decision"]) for n in behind if SIGNAL_WEIGHTS[events[n - 1]["event"]] > 0}),
                          "owned": owned, "silenced": silenced, "gap": score >= GAP and not owned}
    return found


def lesson_offer(events: list[dict[str, Any]], today: dt.date) -> str:
    """At most one line: the lesson offer for the highest gap, or the one-time question about the cadence."""
    outcomes = [item for item in events if item.get("event") in ("lesson", "declined", "cadence-asked")]
    if any(item["event"] == "lesson" and (today - _day(item)).days < LESSON_DAYS for item in outcomes):
        return ""  # at most one lesson a week
    if outcomes and outcomes[-1]["event"] == "cadence-asked":
        return ""  # asked once after the skips; no more offers until the builder asks for a lesson
    if len(outcomes) >= SKIPS and all(item["event"] == "declined" for item in outcomes[-SKIPS:]):
        return (f"You declined the last {SKIPS} lesson offers. Fewer offers? `studio.py learning off` stops them; "
                "asking for a lesson starts them again.")
    gaps = [(found["score"], concept, found) for concept, found in concept_scores(events, today).items()
            if found["gap"] and not found["silenced"]]
    if not gaps:
        return ""
    _, concept, found = max(gaps, key=lambda gap: gap[0])
    return (f"Lesson offer: {concept} was unclear on {found['unclear']} of the last {found['decisions']} decisions that rest on it. "
            f"A 10-minute lesson? Say yes, or `studio.py learning decline {concept}`.")


def learning_report(root: Path, doc: dict[str, Any], *, explain: str = "", today: dt.date | None = None) -> list[str]:
    """What the report adds: at most one explain-back prompt and one lesson offer. Nothing when off or with no signals."""
    events = signals(root)
    if doc["profile"].get("learning") != "on" or not events:
        return []
    lines = [f"Optional, before you rule on {explain}: why would you choose it? One or two lines; "
             "the agent says where it agrees or differs. It never blocks the ruling."] if explain else []
    offer = lesson_offer(events, today or dt.date.today())
    if offer.startswith("You declined"):
        log_signal(root, "cadence-asked", "")  # asked once, then never again
    return lines + ([offer] if offer else [])


def log_signal(root: Path, event: str, concept: str, decision: str = "") -> dict[str, Any]:
    concept = re.sub(r"\s+", " ", concept).strip().lower()
    if event in SIGNAL_WEIGHTS and not (concept and decision.strip()):
        raise ValueError(f"{event} needs --concept and --decision: only concepts tagged on spine decisions are tracked")
    item = {"event": event, "concept": concept, "decision": one_line(decision), "at": now()}
    path = root / SIGNALS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


def learning_show(root: Path, doc: dict[str, Any], today: dt.date | None = None) -> str:
    events = signals(root)
    lines = [f"Growth loop: {doc['profile'].get('learning')}. {len(events)} event(s) in {SIGNALS}."]
    for concept, found in concept_scores(events, today or dt.date.today()).items():
        state = "owned" if found["owned"] else "gap" if found["gap"] else "tracked"
        lines.append(f"{concept}: score {found['score']}, {state}" + (", silenced" if found["silenced"] else "")
                     + f" (events {', '.join(map(str, found['events'])) or 'none counted'})")
    lines += [f"{number}. {str(item.get('at', ''))[:10]} {item.get('event')} {item.get('concept') or '-'} {item.get('decision') or ''}".rstrip()
              for number, item in enumerate(events, 1)]
    if events:
        lines.append("Delete an event with `studio.py learning forget <n>`.")
    return "\n".join(lines)


# P2-16. Answers: a builder who wants to learn one concept should be asked to say it back once a round has touched it, and
# only that concept (grilling's learning mode). Off by default: no mark, no question.
MARKED = Path(".product-studio/learning/marked.txt")  # one concept per line; git-ignored with the rest of learning/
RATINGS = {"right": "explain-right", "off": "explain-off"}


def _tag(concept: str) -> str:
    return re.sub(r"\s+", " ", concept).strip().lower()


def marked(root: Path) -> list[str]:
    path = root / MARKED
    return [line for line in path.read_text().splitlines() if line] if path.is_file() else []


def mark_concept(root: Path, concept: str) -> str:
    concept = _tag(concept)
    if not concept:
        raise ValueError("mark needs the concept")
    if concept not in marked(root):
        path = root / MARKED
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(concept + "\n")
    return concept


def record_teach_back(root: Path, doc: dict[str, Any], concept: str, said: str, rating: str) -> Path:
    """Write the dated record, then the signal (only while the growth loop is on)."""
    concept = _tag(concept)
    if concept not in marked(root):
        raise ValueError(f"{concept or 'that concept'} is not marked: nothing is asked for it. `studio.py learning mark <concept>` first")
    if rating not in RATINGS:
        raise ValueError("--rating is right or off")
    if not said.strip():
        raise ValueError("--said needs the builder's own words, verbatim")
    slug = re.sub(r"[^a-z0-9]+", "-", concept).strip("-") or "concept"
    path = root / RECORDS / f"{dt.date.today().isoformat()}-{slug}.md"
    number = 1
    while path.exists():  # a second teach-back the same day keeps the first
        number += 1
        path = path.with_name(f"{dt.date.today().isoformat()}-{slug}-{number}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {dt.date.today().isoformat()} {concept}\n\n- **The builder's explanation:** \"{said.strip()}\"\n"
                    f"- **Rated:** {rating} (logged with `studio.py signal {RATINGS[rating]}`)\n")
    if doc["profile"].get("learning") == "on":
        log_signal(root, RATINGS[rating], concept, "teach-back")
    return path


def forget_signal(root: Path, number: int) -> dict[str, Any]:
    path = root / SIGNALS
    events = signals(root)
    if not 1 <= number <= len(events):
        raise ValueError(f"no event {number}: `studio.py learning show` numbers them from 1 to {len(events)}")
    gone = events.pop(number - 1)
    path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in events))
    return gone


# --- paid calls and private data (spec P2-15) ---------------------------------------

TEST_FILE = re.compile(r"(?:^|/)(?:[Tt]ests?|__tests__|[Ss]pecs?|[^/]*Tests)/"
                       r"|(?:^|/)(?:test_[^/]*\.py|[^/]*_test\.\w+|[^/]*Tests?\.(?:swift|kt|java)|[^/]*\.(?:test|spec)\.\w+)$")
LEDGER_ROW = re.compile(r"^\|\s*\d{4}-\d\d-\d\d\S*\s*\|\s*([0-9]+(?:\.[0-9]+)?)\s*\|")


def ledger_total(root: Path) -> float:
    path = root / LEDGER
    lines = path.read_text().splitlines() if path.is_file() else []
    return sum(float(m.group(1)) for m in map(LEDGER_ROW.match, lines) if m)


def spend(root: Path, doc: dict[str, Any], usd: float, what: str) -> tuple[bool, str]:
    """Record one paid call, or refuse it. The cap is the sum the builder allowed; 0 means ask every time.
    A refused call is not written, so the ledger holds only money that was allowed."""
    if not usd > 0 or usd == float("inf"):
        raise ValueError("spend needs an amount above 0 in US dollars")
    if not what.strip():
        raise ValueError("spend needs a note on what the money buys")
    grant, before = granted(root, doc), ledger_total(root)
    cap = float((grant or doc["profile"]["budget"])["paid_cap_usd"])  # a live grant's cap replaces the profile's
    source = "the delegate grant" if grant else "profile.budget.paid_cap_usd"
    after = before + usd
    if after > cap:
        return False, (f"over the paid cap: {before:.2f} spent and {usd:.2f} more is {after:.2f} against a cap of {cap:.2f} USD "
                       f"({source}). This is a `money` interrupt: ask the builder with "
                       f"`studio.py ask \"<question>\" --interrupt money`; a yes that raises the cap is theirs to set.")
    path = root / LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text("# Budget ledger\n\nPaid calls the builder allowed. `studio.py spend` adds a row; the sum is checked against `profile.budget.paid_cap_usd`.\n\n"
                        "| Date | USD | What | Running total |\n|---|---|---|---|\n")
    with path.open("a") as handle:
        handle.write(f"| {dt.date.today().isoformat()} | {usd:.2f} | {one_line(what).replace('|', '/')} | {after:.2f} |\n")
    return True, f"recorded {usd:.2f} USD; {after:.2f} of {cap:.2f} used"


def private_pattern(glob: str) -> re.Pattern[str]:
    """A path pattern as a search over text, so a test that spells the path out is found."""
    body = re.escape(glob.strip().removeprefix("./")).replace(r"\*\*/", r"(?:[^\s\"']*/)?").replace(r"\*\*", r"[^\s\"']*").replace(r"\*", r"[^/\s\"']*")
    return re.compile(body)


def private_in_tests(root: Path, profile: dict[str, Any]) -> list[str]:
    """Production: a test file that names a private data path. The data is real, and a test must use fixtures."""
    if profile["isolation"]["private_guard"] != "always":
        return []
    patterns = [private_pattern(p) for p in profile["merge"]["private_paths"]]
    found: list[str] = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", ".product-studio", ".venv")]
        for name in files:
            rel = (Path(folder) / name).relative_to(root).as_posix()
            if not TEST_FILE.search(rel):
                continue
            try:
                text = (root / rel).read_text(errors="ignore")
            except OSError:
                continue
            found += [f"{rel}: names {m.group(0)}" for pat in patterns for m in [pat.search(text)] if m]
    return sorted(found)


# --- preflight ------------------------------------------------------------------
# What only the builder can fix, each checked by a real call before they leave (3.10.0). No value is printed, .env is never read.
WEB_FILES = re.compile(r"\.(html|css|scss|jsx|tsx|vue|svelte)$")
ENV_TEMPLATES = ("env.example", ".env.example")
ENV_NAME = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_]\w*)[ \t]*=", re.MULTILINE)
COMPLETION_BAR = ".product-studio/ideation/completion-bar.md"
# As merge_policy.py reads them (basis_gap, SCREENSHOT): studio.py is copied alone, and tests keep them equal.
TASTE_BOARD, REFERENCE_DIR = ".product-studio/taste-board.md", ".product-studio/reference"
SCREENSHOT = re.compile(r"(.+)-(phone|desktop)\.(?:png|jpe?g|webp)", re.IGNORECASE)
LOCK_FILE, LOCK_READ = ".product-studio/ideation/lock.md", "lock-read.md"  # as land.py names them
MUTANTS = "docs/agent/mutants.json"  # as land.py names it
GOAL_LIMIT = 4000


def _answers(host: str) -> str:
    """Empty when the host answers over HTTPS with any status, else why it did not."""
    import urllib.error
    import urllib.request

    try:
        urllib.request.urlopen(urllib.request.Request(f"https://{host}/", headers={"User-Agent": "product-studio"}), timeout=20).close()
    except urllib.error.HTTPError:
        return ""
    except (OSError, ValueError) as error:
        return one_line(error)
    return ""


def board_statements(text: str) -> list[str]:
    """The checkbox lines a person filled. The unfilled ideation-lab template has none."""
    return re.findall(r"(?m)^\s*[-*] \[[ xX]\][ \t]+([^<\s].*)$", re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL))


def _interface(path: str, ui_paths: list[str]) -> bool:
    """A web file, or a path merge.ui_paths names (merge_policy.glob_match)."""
    globs = (re.escape(item).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*") for item in ui_paths)
    return bool(WEB_FILES.search(path.lower())) or any(re.fullmatch(glob, path, re.IGNORECASE) for glob in globs)


def taste_check(root: Path, integration: str) -> tuple[bool, str]:
    """Whether origin/<integration>, just fetched, holds a taste board with statements, and what it holds: a board an
    agent committed before the grant cannot be told apart from the builder's, so the builder is shown it. Regular,
    non-empty files only, as land.py taste_basis reads them."""
    ref = f"refs/remotes/origin/{integration}"
    listed = _git(root, "ls-tree", "-r", "-l", "--full-tree", "-z", ref, "--", TASTE_BOARD, REFERENCE_DIR)[1]
    entries = [line.partition("\t") for line in listed.split("\0")]
    held = [path for meta, _, path in entries if meta.startswith("100") and meta.split()[-1] != "0"]
    text = lambda path: _git(root, "show", f"{ref}:{path}")[1] if path in held else ""  # noqa: E731
    statements = board_statements(text(TASTE_BOARD))
    if not statements:
        return False, f"origin/{integration} has a taste board with statements"
    widths: dict[str, set[str]] = {}
    for path in held:
        found = SCREENSHOT.fullmatch(path.rpartition("/")[2]) if path.startswith(f"{REFERENCE_DIR}/") else None
        if found:
            widths.setdefault(found.group(1), set()).add(found.group(2).lower())
    readme = text(f"{REFERENCE_DIR}/README.md")
    screens = sorted(name for name, seen in widths.items()
                     if len(seen) == 2 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", readme, re.IGNORECASE))
    reference = f"reference screens: {', '.join(screens)}" if screens else "no reference design, so a new screen waits for you"
    last = one_line(_git(root, "log", "-1", "--format=%h %ad %an: %s", "--date=short", ref, "--", TASTE_BOARD, REFERENCE_DIR)[1])
    return True, (f"the taste board on origin/{integration} has {len(statements)} statement(s); {reference}; last change {last}. "
                  "Read them: what was committed before the grant counts as yours")


def _keep_lock(root: Path, integration: str) -> None:
    """Store the lock.md a run starts with, as land.py checkpoint reads it back to report a change. Only when none is
    stored: a later preflight does not take a changed lock as read."""
    found, text = _git(root, "show", f"refs/remotes/origin/{integration}:{LOCK_FILE}")
    known, common = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if found and known and not Path(common, "studio", LOCK_READ).exists():
        Path(common, "studio").mkdir(exist_ok=True)
        Path(common, "studio", LOCK_READ).write_text(text + "\n")


LOOP_TIMEOUT = 30 * 60  # as land.py stops a gate command


def _run_loop(command: str, cwd: Path, limit: float) -> tuple[int, float, str]:
    """(exit code, seconds, output) of one test command, killed with all it started after `limit` seconds."""
    import signal

    started = time.monotonic()
    with tempfile.TemporaryFile("w+b") as out:  # not a pipe: a child that lives on would hold it open
        process = subprocess.Popen(command, shell=True, cwd=cwd, stdout=out, stderr=out, stdin=subprocess.DEVNULL,
                                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, start_new_session=True)
        try:
            code = process.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            code = -signal.SIGKILL
        seconds = round(time.monotonic() - started, 1)
        try:  # what the loop left running ends with it
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        process.wait()
        out.seek(0)
        return code, seconds, out.read().decode(errors="replace")


def _record_loop(root: Path, command: str, seconds: float, passed: bool) -> None:
    path = runs_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps({"time": now(), "task": "measure the fast loop", "gates": [{"cmd": command, "s": seconds, "ok": passed}]}) + "\n")


MEASURE_LIMIT = 300  # seconds: the first measurement stops here; five minutes is over any fast loop


def loop_line(root: Path, profile: dict[str, Any]) -> str:
    """The newest passing fast loop against its budget, from the trace; empty without one."""
    seconds, budget = times(root)["fast_loop_s"], profile["testing"]["fast_budget_s"]
    if seconds is None:
        return ""
    return f"the fast loop takes {seconds:g} s, " + (
        f"within its budget of {budget:g} s" if seconds <= budget else
        f"over its budget of {budget:g} s: make it faster, set a faster profile.testing.fast_cmd, or raise profile.testing.fast_budget_s")


def measure(root: Path, profile: dict[str, Any], once: bool) -> str:
    """Run the fast loop here and say its seconds (D-097). With `once`, empty when there is no loop or the trace has a run
    of it. Seen in a builder's web project: the loop grew for weeks and nobody had a number to compare it with."""
    command = fast_loop(root)
    if not command:
        return "" if once else "no fast loop: set profile.testing.fast_cmd or profile.gates.test_cmd"
    if once and any(gate.get("cmd") == command for item in runs(root) if isinstance(item.get("gates"), list)
                    for gate in item["gates"] if isinstance(gate, dict)):
        return ""
    code, seconds, said = _run_loop(command, root, MEASURE_LIMIT)
    _record_loop(root, command, seconds, not code)
    if code:
        why = f"was stopped after {MEASURE_LIMIT} s" if seconds >= MEASURE_LIMIT else f"failed after {seconds:g} s: {one_line(said[-300:], 200)}"
        return f"the fast loop `{one_line(command, 80)}` {why}"
    return loop_line(root, profile)


def fresh_loop(root: Path, integration: str, profile: dict[str, Any]) -> str:
    """Why the fast loop does not pass in a fresh worktree of origin/<integration>, set up as land.py and the drill set
    one up; empty when it does. A loop that only passes in this checkout lands nothing."""
    ref = f"refs/remotes/origin/{integration}"
    gates = profile["gates"]
    setup = str(gates.get("setup_cmd", "")).strip()
    if not setup and _git(root, "cat-file", "-e", f"{ref}:package-lock.json")[0]:
        setup = "npm ci --ignore-scripts"
    loop = str(profile["testing"].get("fast_cmd", "")).strip() or str(gates.get("test_cmd", "")).strip()
    with tempfile.TemporaryDirectory(prefix="studio-preflight-") as folder:
        tree = Path(folder) / "tree"
        made, said = _git(root, "worktree", "add", "--detach", "--quiet", str(tree), ref)
        if not made:
            return f"no worktree could be made: {one_line(said)}"
        try:
            for command in filter(None, (setup, loop)):
                code, seconds, said = _run_loop(command, tree, LOOP_TIMEOUT)
                if command == loop:
                    _record_loop(root, loop, seconds, not code)
                if code:
                    return f"`{command}` failed: {one_line(said[-300:], 200)}"
        finally:
            _git(root, "worktree", "remove", "--force", str(tree))
    return ""


# The session of a run that nobody watches: Claude Code's version, its automatic continue and its permission rules.
MIN_CLAUDE = (2, 1, 284)  # from here Ultracode is set apart from the effort level
SUBAGENT_EFFORT, MIN_EFFORT = "CLAUDE_CODE_SUBAGENT_EFFORT", (2, 1, 315)  # an older version ignores it without a word (D-099)
MANAGED_DIR = Path("/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code")
# What Claude Code runs with no rule in any mode (code.claude.com/docs/en/permissions, "Read-only commands").
READ_ONLY = ("cat", "cd", "diff", "du", "echo", "find", "grep", "head", "ls", "pwd", "stat", "tail", "wc", "which")
BEFORE_COMMAND = re.compile(r"^(?:(?:[A-Za-z_]\w*=\S*|time|nohup|command|builtin|noglob|(?:timeout|nice|stdbuf)(?: -\S+)*(?: \d\S*)?) +)+")
UNSEEN = ("hooks; auto mode's classifier (it can refuse a step, and prompts after repeated refusals); whether your account has "
          "auto mode at all (without it the session starts in Manual); server or MDM policy; --settings; rules on a single "
          "path; sandbox prompts; any command not in this list or worded differently")


def claude_version(root: Path, least: tuple[int, int, int] = MIN_CLAUDE) -> tuple[bool, str]:
    found, text = _call(root, "claude", "--version")
    number = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", text.split()[0]) if found and text.split() else None
    wanted = ".".join(map(str, least))
    passed = bool(number) and tuple(map(int, number.groups())) >= least
    return passed, f"Claude Code is {wanted} or newer" + ("" if passed else
                    f": `claude --version` said {one_line(text, 60) or 'nothing'!r}; run `claude update`")


def claude_settings(root: Path) -> tuple[list[tuple[str, Path, dict[str, Any]]], list[Path]]:
    """Every settings file a session started here reads, highest precedence first, and those that do not parse."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    places = [("managed", path) for path in (*sorted(MANAGED_DIR.glob("managed-settings.d/*.json"), reverse=True),
                                             MANAGED_DIR / "managed-settings.json")]
    places += [("local", root / ".claude/settings.local.json"), ("project", root / ".claude/settings.json"),
               ("user", home / "settings.json")]
    read: list[tuple[str, Path, dict[str, Any]]] = []
    broken: list[Path] = []
    for scope, path in places:
        try:
            data = json.loads(path.read_text())
            permissions = data.get("permissions", {}) if isinstance(data, dict) else None
            if not isinstance(permissions, dict) or not all(isinstance(permissions.get(kind, []), list)
                                                            for kind in ("allow", "ask", "deny")):
                raise ValueError(path)
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            broken.append(path)
            continue
        read.append((scope, path, data))
    return read, broken


def auto_continue_off(layers: list[tuple[str, Path, dict[str, Any]]]) -> list[Path]:
    """The files that turn the wait for a usage limit off. It is read from user and managed settings; when neither sets
    it, a project or local file that sets it at all turns it off."""
    key = "autoContinueAtUsageLimit"
    owned = [(path, data[key]) for scope, path, data in layers if scope in ("managed", "user") and key in data]
    if owned:
        return [path for path, value in owned if value is not True]
    return [path for _, path, data in layers if key in data]


def permission_mode(layers: list[tuple[str, Path, dict[str, Any]]]) -> str:
    """The mode `claude` starts in here with no --permission-mode flag."""
    def disabled(key: str) -> bool:
        return any("disable" in (data.get(key), data.get("permissions", {}).get(key)) for _, _, data in layers)

    off, ignored = disabled("disableAutoMode"), ""
    for scope, _, data in layers:
        mode = data.get("permissions", {}).get("defaultMode")
        # A project cannot give itself auto or bypassPermissions.
        if scope in ("project", "local") and mode in ("auto", "bypassPermissions"):
            ignored = ignored or ("default" if mode == "bypassPermissions" else "")
        elif mode:
            refused = (mode == "auto" and off) or (mode == "bypassPermissions" and disabled("disableBypassPermissionsMode"))
            return "default" if mode == "manual" or refused else str(mode)
    return ignored or ("default" if off else "auto")


def _rule_matches(rule: str, tool: str, command: str) -> bool:
    name, _, body = rule.partition("(")
    if name != tool or not body:
        return name == tool
    body = body[:-1]
    if tool != "Bash":
        return body in ("*", "**")  # a rule on a path is not judged
    body = body[:-2] + " *" if body.endswith(":*") else body
    last = body.endswith(" *")
    pattern = re.escape(body[:-2] if last else body).replace(r"\*", ".*") + ("(?: .*)?" if last else "")
    return bool(re.fullmatch(pattern, command, re.DOTALL))


def slice_commands(profile: dict[str, Any]) -> list[str]:
    """The Bash commands a slice runs: the project's own, then the bundle's, as the skills word them."""
    gates = profile["gates"]
    own = [str(gates.get("format_cmd", "")).replace("{file}", "file"), gates.get("build_cmd", ""), gates.get("test_cmd", ""),
           profile["testing"].get("fast_cmd", ""), gates.get("smoke_cmd", ""), *(area["cmd"] for area in profile["testing"].get("areas", []))]
    land = (["scripts/studio/land.py land branch", "scripts/studio/land.py commit -m message -- file",
             "scripts/studio/land.py checkpoint"] if profile["integration"]["mode"] == "trunk" else
            ["git switch -c branch", "git push -u origin branch", "gh pr create --fill", "scripts/studio/land.py auto 1"])
    return [str(command).strip() for command in own if str(command).strip()] + [
        "git add file", "git commit -m message", *land,
        "python3 scripts/studio/studio.py decide text", "python3 scripts/studio/verdict.py record"]


def permission_problems(layers: list[tuple[str, Path, dict[str, Any]]], commands: list[str]) -> list[str]:
    """Each step of a slice that the mode and the rules would stop at: a prompt, or a refusal. Read from the settings
    files as Claude Code documents its matching; nothing is run, so this is no proof that the run never asks."""
    mode = permission_mode(layers)
    if mode == "plan":
        return ["permission mode plan changes nothing: every step of a slice stops"]
    managed_only = any(scope == "managed" and data.get("allowManagedPermissionRulesOnly") is True for scope, _, data in layers)
    rules: dict[str, list[tuple[str, Path]]] = {kind: [] for kind in ("deny", "ask", "allow")}
    for scope, path, data in layers:
        for kind, found in rules.items():
            if not (kind == "allow" and managed_only and scope != "managed"):
                found += [(str(rule), path) for rule in data.get("permissions", {}).get(kind, [])]

    def judge(shown: str, tools: tuple[str, ...], part: str, allowed: bool) -> str:
        # A deny or ask rule matches past leading variables and wrappers; an allow rule is held to the command as written.
        bare = BEFORE_COMMAND.sub("", part)
        for kind, says in (("deny", "is refused by the deny rule"), ("ask", "asks: the ask rule")):
            for rule, path in rules[kind]:
                if any(_rule_matches(rule, tool, text) for tool in tools for text in (part, bare)):
                    return f"{shown} {says} {rule} in {path}"
        if allowed or mode in ("auto", "bypassPermissions") or any(
                _rule_matches(rule, tool, part) for rule, _ in rules["allow"] for tool in tools):
            return ""
        return f"{shown} has no allow rule in permission mode {mode}: allow it, or run in auto mode"

    # Auto mode asks for no workflow launch while Ultracode is on; with it off, the first one only (said by session_checks).
    problems = [judge("editing a file", ("Edit", "Write"), "", mode == "acceptEdits"),
                judge("starting an agent", ("Agent",), "", True),
                judge("starting a workflow", ("Workflow",), "", mode == "auto")]
    for command in commands:
        parts = re.split(r"&&|\|\||[;\n]|\|&|\||(?<![<>])&(?!>)", command)
        for part in filter(None, (piece.strip(" \t(){}") for piece in parts)):
            problems.append(judge(f"`{one_line(part)}`", ("Bash",), part, part.split()[0] in READ_ONLY))
    return [problem for problem in dict.fromkeys(problems) if problem]


def session_checks(root: Path, profile: dict[str, Any]) -> list[tuple[bool, str]]:
    layers, broken = claude_settings(root)
    relies = any(isinstance(data.get("env"), dict) and data["env"].get(SUBAGENT_EFFORT) for _, _, data in layers)
    checks = [claude_version(root, max(MIN_CLAUDE, MIN_EFFORT) if relies else MIN_CLAUDE)]
    checks += [(False, f"{path} can be read as a settings file") for path in broken]
    off = auto_continue_off(layers)
    checks.append((not off, "Claude Code continues by itself after a usage limit" + (
        f": autoContinueAtUsageLimit turns it off in {', '.join(map(str, off))}; remove it (a project or local file that sets "
        "it at all turns it off)" if off else "")))
    commands = slice_commands(profile)
    problems = permission_problems(layers, commands)
    checks += [(False, f"a slice would stop: {problem}") for problem in problems]
    lead = profile.get("lead")
    if not problems:
        mode = permission_mode(layers)
        once = ("Ultracode is off, so the first workflow launch asks once unless you have said yes before; "
                if mode == "auto" and isinstance(lead, dict) and not lead.get("ultracode") else "")
        checks.append((True, f"no rule and no mode asks at a step of a slice (permission mode {mode}: file edits, agents, workflows "
                             f"and {len(commands)} commands). {once}Not seen: {UNSEEN}"))
    try:
        check_lead(lead)
    except ValueError as error:
        checks.append((False, one_line(error, 300)))
    return checks


def start_lines(lead: dict[str, Any]) -> str:
    """How the builder starts the run. Never `--effort ultracode`, which also forces xhigh."""
    return f"claude --model {lead['model']} --effort {lead['effort']}" + ("\n/effort ultracode" if lead["ultracode"] else "")


def preflight(root: Path, doc: dict[str, Any]) -> tuple[list[tuple[bool, str]], dict[str, Any] | None]:
    """Every check as (passed, line), all of them run, and the grant as origin records it."""
    checks: list[tuple[bool, str]] = []

    def check(passed: bool, line: str, fix: str = "") -> None:
        checks.append((passed, line if passed or not fix else f"{line}: {fix}"))

    profile = doc["profile"]
    merge = profile["merge"]
    integration = merge["integration_branch"]
    check(_call(root, "gh", "auth", "status")[0], "gh is signed in", "run `gh auth login`")

    listed, text = _call(root, "git", "ls-remote", "--symref", "origin")
    head = re.search(r"^ref: refs/heads/(\S+)\tHEAD$", text, re.MULTILINE)
    release = merge["release_branch"] or (head.group(1) if head else "main")
    for branch in (integration, release):
        check(listed and f"\trefs/heads/{branch}\n" in text + "\n", f"origin has the branch {branch}",
              "push it" if listed else f"git ls-remote failed: {one_line(text)}")

    try:
        _tip(root, integration)  # so granted() and taste_check() below read what origin holds now
        _keep_lock(root, integration)
    except ValueError:  # also a lock.md that is not text
        pass
    grant = granted(root, doc)
    warning = still_moves(root, doc, grant)
    if warning:
        checks.insert(0, (False, warning))
    check(bool(grant), f"a delegate grant is live on origin/{integration}",
          "run `studio.py delegate on` in your terminal; the grant's domains, packages and paid cap were not checked")

    templates = [name for name in ENV_TEMPLATES if (root / name).exists()]
    names: list[str] = []
    for name in templates:
        try:
            names += ENV_NAME.findall((root / name).read_text(errors="ignore"))
        except OSError as error:
            check(False, f"{name} can be read", one_line(error))
    for name in dict.fromkeys(names):
        check(bool(os.environ.get(name)), f"{name} is set in the environment", "export it in the shell that starts the session")

    tracked = _call(root, "git", "ls-files")[1].splitlines()
    if any(WEB_FILES.search(path) for path in tracked):
        check(_call(root, "npx", "--no-install", "playwright", "--version")[0], "the test browser (playwright) runs",
              "add @playwright/test and run `npx playwright install`")
    if grant and any(_interface(path, merge["ui_paths"]) for path in tracked):
        passed, line = taste_check(root, integration)
        check(passed, line, f"fill {TASTE_BOARD} with yes/no `- [ ]` statements, commit and push it")

    allowed = profile["isolation"]["allowed_domains"]

    def allows(host: str) -> bool:
        return host in allowed or any(item.startswith("*.") and host.endswith(item[1:]) for item in allowed)

    add = "add it to profile.isolation.allowed_domains (`studio.py set`), run the scaffold again and push"
    packages, domains = (grant["packages"], grant["domains"]) if grant else ([], [])
    if packages or any(path.rpartition("/")[2] == "package.json" for path in tracked):
        # land.py asks the registry about every package the grant does not list.
        check(allows("registry.npmjs.org"), "registry.npmjs.org is an allowed domain", add)
    for domain in domains:
        check(allows(domain), f"{domain} is an allowed domain", add)
        why = _answers(domain.removeprefix("*."))
        check(not why, f"{domain} answers over HTTPS", why)
    for package in packages:
        found, text = _call(root, "npm", "view", package, "version")
        check(found and bool(text), f"npm knows the package {package}", "check the name")
    if grant:
        cap, spent = float(grant["paid_cap_usd"]), ledger_total(root)
        check(cap > spent or cap == spent == 0, f"the paid cap {cap:g} USD is above the {spent:.2f} USD already spent",
              "turn the grant on again with a higher --paid-cap")

    gates = profile["gates"]
    if grant:  # what would leave a run with nobody there unable to land or to promote
        mode = profile["integration"]["mode"]
        check(mode == "trunk" or doc["state"] == "production", f"integration.mode is {mode}" if doc["state"] == "production" else "integration.mode is trunk",
              f"it is {mode}: the checkpoint, its planted bugs and the promotion run only in trunk mode")
        tests = bool(str(gates.get("test_cmd", "")).strip())
        check(tests, "gates.test_cmd is set", "without it the free gate refuses every commit: "
                                              "`studio.py set profile.gates.test_cmd=...`, then push")
        if tests:
            why = fresh_loop(root, integration, profile)
            check(not why, f"the fast loop passes in a fresh worktree of origin/{integration}" + (f": {why}" if why else ""),
                  "name what a fresh worktree needs in profile.gates.setup_cmd, or add one passing test")
            if not why:
                check(True, loop_line(root, profile))
        planted = _git(root, "cat-file", "-e", f"refs/remotes/origin/{integration}:{MUTANTS}")[0]
        check(True, f"{MUTANTS} is on origin/{integration}" if planted else
              f"note: {MUTANTS} is not on origin/{integration} yet, so {'nothing is promoted' if promotes(grant) else 'no promotion is recommended'} until it is there with one "
              "planted bug for each core flow")
    live = "" if gates.get("live_cmd") else " (live_cmd is empty: nothing checks the public address after a promotion)"
    check(bool(str(gates.get("smoke_cmd", "")).strip()), "gates.smoke_cmd is set" + live,
          ("the promotion question then rests on the review alone" if grant and not promotes(grant) else
           "without it the checkpoint never promotes") + ": `studio.py set profile.gates.smoke_cmd=...`")
    return checks + session_checks(root, profile), grant


def run_prompt(grant: dict[str, Any]) -> str:
    moves = promotes(grant)
    return "\n".join([
        f"Build this project until every state in {COMPLETION_BAR} is verified and the live demo "
        "(.product-studio/ideation/live-demo.md) runs. Nobody is watching: plan, build, test, review, fix, land, and "
        + ("promote with `land.py checkpoint`." if moves else
           "run `land.py checkpoint`. The release branch waits for the builder. Never run `land.py promote`: a checkpoint's "
           "question is theirs, so go on with the next slice."),
        f"Delegate grant until {grant['until']}: paid cap {grant['paid_cap_usd']:g} USD; npm packages "
        f"{', '.join(grant['packages']) or 'none'}; domains {', '.join(grant['domains']) or 'none'}.",
        "Never delegated, the grant clears nothing on: scripts/studio/**, .claude/**, .product-studio/**, .github/**, lock.md, "
        "CONSTRAINTS.md, CLAUDE.md, AGENTS.md, team.json, auth, payment and secret paths. The builder's taste board "
        f"({TASTE_BOARD}) and reference design ({REFERENCE_DIR}/) are among them: read them, never edit them. "
        "A failing check never merges. "
        "In the completion bar only a row's Status and Evidence cells are yours to change. Never remove a needs-human label.",
        "- Ask for one workflow per lane or per check, never one for the whole run: a workflow takes no input while it runs. "
        "Every agent and every workflow step names its own model (`studio.py show capabilities.budget.roles`): one without a "
        "name can run on the lead's.",
        "- A usage limit: Claude Code waits for the reset and goes on by itself, so build no wait and no sleeping loop. A "
        "workflow waits at most twice and then its agent fails: resume that workflow, or run it again.",
        "- Separate hands: one agent writes the failing test from the behaviour, another makes it pass and may not edit it; a "
        "dispute goes to the lead. Put this in each agent's brief. Exempt is only interface work about looks: comments, class "
        "and style values and SwiftUI styling modifiers. Any other change in a code file, new markup and text included, needs "
        "a test that renders it.",
        "- The tests lens counts too. land.py commit and land revert the product code and run the tests again: what no test "
        "pins does not land and is a fix slice for the test agent. At each checkpoint the suite runs twice and every planted "
        "bug in docs/agent/mutants.json must be caught; keep one bug there per core flow.",
        "- A local gate fails: at most 3 tries. Stop a fixer early when a round repeats its findings. Then one fresh agent "
        "starts from the task statement. If that fails, cut the slice or use the demo fallback, and report it.",
        f"- With {REFERENCE_DIR}/ and {TASTE_BOARD} both there, the look is decided: explore no design directions and "
        "build the screens its README.md names.",
        "- At each checkpoint compare lock.md with the version last read: land.py checkpoint prints a change with its old and "
        "new lines. If it changed, write a D- entry with the old line and the new line, drop or rewrite the slices that no "
        "longer fit, keep the rest and go on without asking. Remove merged work only when the new lock contradicts it. Only "
        "the builder edits lock.md.",
        f"- After each {'promotion' if moves else 'checkpoint'}, a stranger agent that sees only "
        f"{'the public address' if moves else 'the app run from the integration branch'} and live-demo.md walks every demo step, on "
        "desktop and at 380 px. Turn what it finds into fix slices.",
        "- A question inside an agent: take the recommended default, record an A- entry (`studio.py decide --assumption`) and "
        "list it in the report. Interrupt only for money above the cap, a secret, a login, or something published under the "
        "builder's name.",
    ])


def goal_condition(root: Path, doc: dict[str, Any], grant: dict[str, Any]) -> str:
    """The /goal line from the done bar and the completion bar, under GOAL_LIMIT characters, the grant's end last."""
    path = root / COMPLETION_BAR
    rows = [row for row in table_cells(path.read_text() if path.is_file() else "")
            if len(row) >= 5 and re.fullmatch(r"BH-\d{3}", row[0]) and "not applicable" not in " ".join(row).lower()]
    # A run whose grant leaves the release branch to the builder cannot promote, so its goal does not ask for it.
    start = "/goal All of this holds: " + "; ".join(
        item for item in doc["profile"]["done_bar"] if promotes(grant) or "was promoted" not in item) + "."
    start += f" Every applicable state in {COMPLETION_BAR} is verified, with a screenshot path or a test name as evidence"
    end = f". Past the grant end this goal is over: stop and report, done or not. Grant end: {grant['until']}"
    states = "".join(f"; {row[0]} {row[1]}: {row[4]}" for row in rows)
    if len(start + states + end) >= GOAL_LIMIT:
        states = ": " + ", ".join(row[0] for row in rows)
    return (start + states)[:GOAL_LIMIT - 1 - len(end)] + end


# --- constraints ------------------------------------------------------------------
# P1-13: the quality bar as numbers, decided once, enforced by checks. Answers: "an agent writes more in an afternoon
# than you will read that week" (addy constraint-driven-development): a bar nobody checks is a wish.

CONSTRAINTS = "CONSTRAINTS.md"
CONSTRAINT_COLUMNS = ("id", "constraint", "number", "check command", "on_fail")
ON_FAIL = ("block", "warn")
# id, name, question (empty: no question), on_fail. The default number depends on the stack: see constraint_defaults.
CONSTRAINT_ROWS = (
    ("C-1", "coverage", "What share of lines must tests cover?", "block"),
    ("C-2", "performance budget", "Which performance budget must hold?", "warn"),
    ("C-3", "accessibility", "Which accessibility bar must hold?", "warn"),
    ("C-4", "security scanning", "What must a security scan never find?", "block"),
    ("C-5", "architecture boundaries", "", "warn"),
)
CONSTRAINT_TIMEOUT = 600
NO_NUMBER = ("", "not set", "none")  # a note, not a promise; "none" is the builder's ruling that this row has no bar


def detect_stack(root: Path) -> dict[str, Any]:
    """Stack, test runner, linters and CI, read from the files and the PATH. Never runs anything."""
    def has(*names: str) -> bool:
        return any((root / name).exists() or any(root.glob(name)) for name in names)
    package = ""
    if (root / "package.json").is_file():
        package = (root / "package.json").read_text()
    pyproject = (root / "pyproject.toml").read_text() if (root / "pyproject.toml").is_file() else ""
    if has("Package.swift", "*.xcodeproj", "*.xcworkspace"):
        stack, runner = "swift", "swift test" if has("Package.swift") else "xcodebuild test"
    elif package:
        stack, runner = "node", "npm test"
    elif pyproject or has("setup.py", "requirements*.txt", "pytest.ini", "tests"):
        stack, runner = "python", "pytest"
    elif has("go.mod"):
        stack, runner = "go", "go test ./..."
    elif has("Cargo.toml"):
        stack, runner = "rust", "cargo test"
    else:
        stack, runner = "unknown", ""
    linters = [name for name in ("swiftlint", "ruff", "eslint", "flake8", "golangci-lint", "clippy")
               if shutil.which(name) or name in package or name in pyproject]
    ci = "github-actions" if has(".github/workflows") else ("other" if has(".gitlab-ci.yml", ".circleci", "Jenkinsfile") else "none")
    return {"stack": stack, "test_runner": runner, "linters": linters, "ci": ci}


# Lines of the package's own sources. SwiftPM has no threshold flag, so the second half reads its report.
SWIFT_COVERAGE = ("swift test --enable-code-coverage && python3 -c \"import json,os;"
                  "f=json.load(open(os.popen('swift test --show-codecov-path').read().strip()))['data'][0]['files'];"
                  "c=[x['summary']['lines'] for x in f if os.getcwd()+'/Sources/' in x['filename']];"
                  "exit(not c or sum(x['covered'] for x in c)<.8*sum(x['count'] for x in c))\"")


def coverage_default(stack: str, root: Path, package: str) -> tuple[str, str]:
    """The coverage command for the runner the project has, or why there is none. The Swift and Node ones were run on a
    small project that passes and on one that fails (D-084)."""
    if stack == "python":
        pyproject = (root / "pyproject.toml").read_text() if (root / "pyproject.toml").is_file() else ""
        if "pytest-cov" in pyproject:
            return "python3 -m pytest -q --cov --cov-fail-under=80", ""
        return "", "pytest-cov is not in pyproject.toml"
    if stack == "swift":
        if (root / "Package.swift").is_file():
            return SWIFT_COVERAGE, ""
        return "", "an Xcode project needs its scheme and destination: give the xcodebuild command"
    if stack == "node":
        try:
            script = str(json.loads(package)["scripts"]["test"])
        except (ValueError, KeyError, TypeError):
            script = ""
        if "node --test" in script:  # the project's own arguments stay: without them it can run no test and still pass
            return script.replace("node --test", "node --test --experimental-test-coverage --test-coverage-lines=80", 1), ""
        return "", "only node --test has a known command: give the one of your runner, with its threshold"
    return "", f"no coverage command is known for the stack {stack}"


def constraint_defaults(found: dict[str, Any], root: Path) -> dict[str, tuple[str, str, str]]:
    """id -> (default number, check command, why there is no command). A command only where its exit code can tell pass
    from fail; else empty. init writes the number only together with a command (Q-004: every number has a check)."""
    stack = found["stack"]
    package = (root / "package.json").read_text() if (root / "package.json").is_file() else ""
    coverage, no_coverage = coverage_default(stack, root, package)
    perf = ("launch under 2 s, memory under 200 MB, under 1% dropped frames" if stack == "swift"
            else "p95 response under 300 ms")
    # collect and assert, never `lhci autorun`: that one also uploads the report when the configuration names a target.
    lighthouse = "@lhci/cli" in package and any("assert" in path.read_text() for path in sorted(root.glob("*lighthouserc.*")))
    speed = "npx --no-install lhci collect && npx --no-install lhci assert" if lighthouse else ""
    access = "npx --no-install pa11y-ci" if "pa11y" in package else ""
    lines = "80% of the lines pytest-cov measures" if stack == "python" and coverage else "80% of lines"  # it counts the test files too
    security = ("npm audit --audit-level=high" if stack == "node" else
                "gitleaks detect --no-banner" if shutil.which("gitleaks") else "")
    return {"C-1": (lines, coverage, no_coverage),
            "C-2": ("the Lighthouse assertions" if speed else perf, speed, "" if speed else
                    "@lhci/cli is not in package.json with assertions in its lighthouserc" if stack == "node" else
                    "measuring it needs a test of the project's own: give its command"),
            "C-3": ("no critical violation (WCAG 2.2 AA)", access, "" if access else
                    "a UI test that calls performAccessibilityAudit() is needed: give its command" if stack == "swift" else
                    "pa11y-ci is not in package.json"),
            "C-4": ("no high-severity vulnerability" if stack == "node" else "no leaked secret", security, "" if security else "gitleaks is not installed"),
            "C-5": ("no import crosses a declared boundary", "", "the boundaries are the project's own: give a command that checks them")}


def _cell(text: str) -> str:
    return one_line(text, 400).replace("|", "\\|")  # SWIFT_COVERAGE is 316 characters


def constraint_rows(root: Path) -> list[dict[str, str]]:
    """The table of CONSTRAINTS.md. A row with a bad on_fail reads as block: the stricter reading."""
    path = root / CONSTRAINTS
    rows: list[dict[str, str]] = []
    for line in (path.read_text().splitlines() if path.is_file() else []):
        if not line.startswith("|"):
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if len(cells) != len(CONSTRAINT_COLUMNS) or cells[0] in ("id", "") or set(cells[0]) <= set("-: "):
            continue
        row = dict(zip(CONSTRAINT_COLUMNS, cells))
        row["on_fail"] = row["on_fail"] if row["on_fail"] in ON_FAIL else "block"
        rows.append(row)
    return rows


def init_constraints(root: Path, mode: str, *, floor: bool, numbers: dict[str, str], on_fail: dict[str, str],
                     commands: dict[str, str], force: bool = False) -> tuple[Path, list[str]]:
    """Write CONSTRAINTS.md, detect first. Returns the path and the Q- ids parked for unanswered questions."""
    if mode == "none":
        raise ValueError("this state has no constraints file")
    if mode == "floor" and not floor:
        raise ValueError("this state applies the floor only, with no question: use --floor")
    path = root / CONSTRAINTS
    if path.exists() and not force:
        raise ValueError(f"{CONSTRAINTS} exists: use --force to replace it")
    ids = [row[0] for row in CONSTRAINT_ROWS]
    for key in [*numbers, *on_fail, *commands]:
        if key not in ids:
            raise ValueError(f"unknown constraint id: {key} (expected one of {', '.join(ids)})")
    for key, value in on_fail.items():
        if value not in ON_FAIL:
            raise ValueError(f"on_fail for {key} must be block or warn, not {value}")
    found = detect_stack(root)
    defaults = constraint_defaults(found, root)
    lines = ["# Constraints", "",
             "The quality bar as numbers. `studio.py constraints check` runs each check command; `land.py` puts the result in the merge facts.",
             "A `block` stops a merge, a `warn` is a note. A row with a number must have a check command, or `check` fails and names it; a row with no number and no command is `unchecked`, a note. A change to this file is a spine change.", "",
             f"Detected at setup: stack {found['stack']}; test runner {found['test_runner'] or 'none'}; "
             f"linters {', '.join(found['linters']) or 'none'}; CI {found['ci']}.", "",
             "| " + " | ".join(CONSTRAINT_COLUMNS) + " |", "|" + "---|" * len(CONSTRAINT_COLUMNS)]
    parked: list[str] = []
    unset: list[str] = []
    old = {row["id"]: row for row in constraint_rows(root)} if force else {}  # --force keeps what the file holds for a row not named
    for cid, name, question, fail in CONSTRAINT_ROWS:
        number, command, why = defaults[cid]
        kept = cid in old and cid not in numbers and old[cid]["number"].lower() not in NO_NUMBER[:2]
        if kept:
            number, command = old[cid]["number"], old[cid]["check command"]
        command = commands.get(cid, command)
        if len(command) > 400:  # _cell would cut it, and a cut command can still exit 0
            raise ValueError(f"the check command of {cid} is over 400 characters: put it in a script and give its path")
        if cid in numbers:
            number = numbers[cid]
            if number.lower() == "none":
                command = ""  # a ruling, not a bar: nothing to check
            elif not command:
                raise ValueError(f"{cid} has a number and no check command: add --check {cid}=<command>, or leave the number out")
        elif question and floor and mode == "interview" and not kept:
            parked.append(f"{cid} {name}: {question} (floor applied: " + (number if command else f"not set, because {why}") + ")")
        if not command and not kept and number.lower() != "none":
            number = "not set"
            unset.append(f"- {cid} {name}: {why}.")
        lines.append("| " + " | ".join(_cell(c) for c in (cid, name, number, command, on_fail.get(cid, old[cid]["on_fail"] if cid in old else fail))) + " |")
    lines += ["| " + " | ".join(_cell(row[c]) for c in CONSTRAINT_COLUMNS) + " |" for cid, row in old.items() if cid not in ids]  # the builder's own
    if unset:
        lines += ["", "Not set, and why:", "", *unset]
    path.write_text("\n".join(lines) + "\n")
    ids_parked = [park(root, text, f"the builder's answer, then `studio.py constraints init --force --set {text.split()[0]}=...`", "slice-0")
                  for text in parked]
    return path, ids_parked


def run_constraints(root: Path) -> list[dict[str, str]]:
    """Run each check command in the project root: pass, warn, block or unchecked (no command: never a silent pass)."""
    results = []
    for row in constraint_rows(root):
        if not row["check command"]:
            numbered = row["number"].lower() not in NO_NUMBER
            status = "no_check" if numbered else "unchecked"
            detail = (f"no check for {row['id']}: add its check command or remove the number" if numbered else
                      "ruled none: no bar" if row["number"].lower() == "none" else "no number and no check command")
        else:
            try:
                done = subprocess.run(row["check command"], shell=True, capture_output=True, text=True, cwd=root, timeout=CONSTRAINT_TIMEOUT)
                tail = (done.stdout + done.stderr).strip().splitlines()[-1:]
                ok, detail = done.returncode == 0, "" if done.returncode == 0 or not tail else one_line(tail[0], 160)
            except subprocess.TimeoutExpired:
                ok, detail = False, f"timed out after {CONSTRAINT_TIMEOUT} s"
            status = "pass" if ok else row["on_fail"]
        results.append({"id": row["id"], "constraint": row["constraint"], "number": row["number"], "status": status, "detail": detail})
    return results


# --- capability discovery ---------------------------------------------------------

def discover(root: Path) -> dict[str, Any]:
    """What a script can see. MCP servers connected to the session are the skill's to add."""
    import subprocess
    clis = {name: bool(shutil.which(name)) for name in
            ("git", "gh", "python3", "node", "xcodebuild", "xcrun", "swiftlint", "swiftformat", "claude")}
    extensions: list[str] = []
    if clis["gh"]:
        try:
            out = subprocess.run(["gh", "extension", "list"], capture_output=True, text=True, timeout=20).stdout
            extensions = sorted({line.split("\t")[1].strip() for line in out.splitlines() if "\t" in line})
        except (OSError, subprocess.SubprocessError, IndexError):
            extensions = []
    servers: list[str] = []
    mcp = root / ".mcp.json"
    if mcp.is_file():
        try:
            servers = sorted(json.loads(mcp.read_text()).get("mcpServers", {}))
        except (json.JSONDecodeError, AttributeError):
            servers = []
    return {"clis": clis, "gh_extensions": extensions, "project_mcp_servers": servers,
            "stacking": "gh-stack" if any("gh-stack" in item for item in extensions) else "chained",
            "registries": registries(root)}


def registries(root: Path) -> list[str]:
    """The package registries of the dependency manifests in the project root and one folder down."""
    found: list[str] = []
    for path in sorted([*root.glob("*"), *root.glob("*/*")]):  # sorted: a file system gives no order (D-019)
        relative = path.relative_to(root).as_posix()
        if not path.is_file() or relative.startswith((".", "node_modules/")):
            continue
        for pattern, hosts in DEPENDENCY_REGISTRIES.items():
            if fnmatch.fnmatch(path.name, pattern.removeprefix("**/")):
                found += [host for host in hosts if host not in found]
    return found


# --- friction ---------------------------------------------------------------------

CHAIN_GAP = 120  # seconds: the same block again within this is the same chain
CHAIN_LONG = 10  # minutes: a chain over this is said at the start of the next session (D-098)


def chain_minutes(at: list[dt.datetime]) -> tuple[float, str]:
    """(minutes, end) of the longest run of these times with no gap over CHAIN_GAP."""
    longest, start = (0.0, ""), None
    for before, now_ in zip([None, *sorted(at)], sorted(at)):
        if before is None or (now_ - before).total_seconds() > CHAIN_GAP:
            start = now_
        longest = max(longest, (round((now_ - start).total_seconds() / 60, 1), now_.isoformat()))
    return longest


def friction(root: Path) -> list[dict[str, Any]]:
    """Blocks that happened more than once, each with how long its longest chain went on and the kind of fix it deserves."""
    path = root / FRICTION
    counts: collections.Counter[tuple[str, str]] = collections.Counter()
    reasons: dict[tuple[str, str], str] = {}
    when: dict[tuple[str, str], list[dt.datetime]] = collections.defaultdict(list)
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        key = (str(item.get("tool", "?")), str(item.get("key", ""))[:80])
        counts[key] += 1
        reasons[key] = str(item.get("reason", ""))[:200]
        try:
            at = dt.datetime.fromisoformat(str(item.get("ts")))
            when[key].append(at if at.tzinfo else at.replace(tzinfo=dt.timezone.utc))
        except ValueError:
            pass
    report = []
    for (tool, key), count in counts.most_common():
        if count < 2:
            continue
        safe = tool == "Bash" and any(key == prefix or key.startswith(prefix + " ") for prefix in SAFE_PREFIXES)
        fix = (f"allow rule candidate: Bash({key}:*)" if safe
               else "decide once: fix the cause, add a rule or a hook, or keep being asked")
        minutes, ended = chain_minutes(when[(tool, key)])
        report.append({"tool": tool, "key": key, "count": count, "minutes": minutes, "ended": ended, "last_reason": reasons[(tool, key)], "fix": fix})
    return report


# --- run trace --------------------------------------------------------------------

def runs_file(root: Path) -> Path:
    """The trace of the clone's main checkout, whichever worktree asks: land.py writes there, so a lane's lines outlive it."""
    listed, text = _git(root, "worktree", "list", "--porcelain")
    main = Path(text.splitlines()[0].split(" ", 1)[1]) if listed and text else root
    return (main if (main / STATE).is_file() else root) / RUNS


def record_run(root: Path, task: str, *, slice_id: str | None, models: list[str], tokens: int | None,
               duration: float | None, outcome: str | None) -> dict[str, Any]:
    """Append what only the session knows. A field nobody gave is absent, never guessed; land.py writes the rest."""
    if not task.strip():
        raise ValueError("run needs a task")
    if outcome is not None and outcome not in RUN_OUTCOMES:
        raise ValueError(f"outcome is one of {', '.join(RUN_OUTCOMES)}, not {outcome}")
    roles: dict[str, str] = {}
    for pair in models:
        role, _, model = pair.partition("=")
        if not role.strip() or not model.strip():
            raise ValueError(f"expected role=model id, got {pair}")
        roles[role.strip()] = model.strip()
    entry = {"time": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(), "task": task.strip(), "slice": slice_id,
             "models": roles, "tokens": tokens, "duration_s": duration, "outcome": outcome}
    entry = {key: value for key, value in entry.items() if value not in (None, "", {})}
    path = runs_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(entry) + "\n")
    return entry


def runs(root: Path, last: int | None = None) -> list[dict[str, Any]]:
    path = runs_file(root)
    found = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            found.append(item)
    return found[-last:] if last else found


# --- model bench ---------------------------------------------------------------------

# Answers: a model mix chosen from a benchmark post rather than from this project's own runs (spec P2-17).
# Counts, not percentages, and two mixes are tied when their landed counts are close: the rule of the builder's model evals.
BENCH_MIN_SLICES, BENCH_MARGIN = 30, 2


def bench_slices(root: Path) -> list[dict[str, Any]]:
    """The recorded slices: trace lines that name a model per role and an outcome, so a landing line from land.py
    (no models) is not one. Lines that share a slice id are one slice; a later field wins."""
    merged: dict[str, dict[str, Any]] = {}
    for number, item in enumerate(runs(root)):
        if item.get("models") and item.get("outcome"):
            key = str(item.get("slice") or f"line-{number}")
            merged[key] = {**merged.get(key, {}), **item}
    return list(merged.values())


def bench_table(slices: list[dict[str, Any]], margin: int = BENCH_MARGIN) -> list[dict[str, Any]]:
    """One row per (role, model): counts only. Tokens are those of the whole slice, as the trace holds no tokens per role.
    "tied" marks the models of a role whose landed count is within the margin of that role's best."""
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for item in slices:
        for role, model in sorted(item["models"].items()):
            row = rows.setdefault((role, str(model)), {"role": role, "model": str(model), "slices": 0, "landed": 0,
                                                       "stacked": 0, "failed": 0, "rework_rounds": 0, "tokens": 0})
            row["slices"] += 1
            if item["outcome"] in ("landed", "stacked", "failed"):
                row[item["outcome"]] += 1
            row["rework_rounds"] += int(item.get("rework_rounds") or 0)
            row["tokens"] += int(item.get("tokens") or 0)
    best: dict[str, int] = {}
    for row in rows.values():
        best[row["role"]] = max(best.get(row["role"], 0), row["landed"])
    for row in rows.values():
        peers = [other for other in rows.values() if other["role"] == row["role"]]
        row["tied"] = len(peers) > 1 and row["landed"] >= best[row["role"]] - margin
    return sorted(rows.values(), key=lambda row: (row["role"], -row["landed"], row["model"]))


def bench_text(root: Path, margin: int = BENCH_MARGIN, plan: list[str] | None = None) -> str:
    """The cost against quality table, or the replay plan for a mix. It never replays: that is paid model work."""
    slices = bench_slices(root)
    if len(slices) < BENCH_MIN_SLICES:
        raise ValueError(f"not enough runs: {len(slices)} recorded slices, {BENCH_MIN_SLICES} needed. "
                         f"Record each with studio.py run (it needs --model role=id and --outcome).")
    rows = bench_table(slices, margin)
    out = [f"Bench over {len(slices)} recorded slices (counts; two models are tied when their landed counts differ by at most {margin}).",
           "role | model | slices | landed | stacked | failed | rework rounds | tokens | tie"]
    out += [f"{r['role']} | {r['model']} | {r['slices']} | {r['landed']} | {r['stacked']} | {r['failed']} | {r['rework_rounds']} | "
            f"{r['tokens']} | {'tied' if r['tied'] else 'behind'}" for r in rows]
    mix: dict[str, str] = {}
    for pair in plan or []:
        role, _, model = pair.partition("=")
        if not role.strip() or not model.strip():
            raise ValueError(f"expected role=model, got {pair}")
        mix[role.strip()] = model.strip()
    if mix:
        replay = [item for item in slices if any(str(item["models"].get(role)) != model for role, model in mix.items())]
        estimate = sum(int(item.get("tokens") or 0) for item in replay)
        out += ["", "Replay plan: " + ", ".join(f"{role}={model}" for role, model in sorted(mix.items())),
                f"Slices to replay: {len(replay)} of {len(slices)}. Token estimate: {estimate} (the recorded tokens of those slices).",
                "The replay is paid model work, so this command stops here. It is a `money` interrupt: ask the builder with "
                "studio.py ask \"<question>\" --interrupt money, then record the cost with studio.py spend."]
    best = [r for r in rows if r["tied"]]
    if best:
        out += ["", "A plan-profile default changes only through a decision that cites this table, for example:",
                f"studio.py decide \"Plan-profile default for {best[0]['role']}: {best[0]['model']}\" "
                f"--why \"bench table of {len(slices)} slices: landed {best[0]['landed']}, rework {best[0]['rework_rounds']}\"",
                "This command changes nothing."]
    return "\n".join(out)


def policy_runs(root: Path) -> list[dict[str, Any]]:
    """The run trace without the landings a person approved (D-074): the policy stacked those, or never decided them. land.py
    marks one `by: person`. A trace written before that has no mark and no `doubts` on its stacked lines: there, a landing
    after such a stacked line of the same pull request is read as a person's, the usual way a stacked one lands."""
    found, unmarked = [], set()
    for item in runs(root):
        pr = str(item.get("pr") or "")
        if pr and item.get("outcome") == "stacked":
            (unmarked.discard if item.get("doubts") else unmarked.add)(pr)
        if item.get("outcome") == "landed" and (item.get("by") == "person" or pr in unmarked):
            continue
        found.append(item)
    return found


# --- human-load metrics -----------------------------------------------------------

LEAF_LAND_TARGET = 60  # percent; at or under this on leaf slices is below target (spec 3.4)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    found = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            found.append(item)
    return found


def _minutes(first: Any, second: Any) -> float | None:
    try:
        return (dt.datetime.fromisoformat(str(second)) - dt.datetime.fromisoformat(str(first))).total_seconds() / 60
    except ValueError:
        return None


def _spoken(minutes: float) -> str:
    return f"{minutes:.0f} min" if minutes < 120 else f"{minutes / 60:.1f} h" if minutes < 2880 else f"{minutes / 1440:.1f} d"


def stacked_records(root: Path, only: list[str] | None = None) -> list[dict[str, Any]]:
    """What land.py wrote when it stacked a pull request, from the verdict store under the git directory. An older record
    has no "at": its file time stands in. `only` keeps the pull requests still open (land.py knows them; this script has no gh)."""
    out = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root, capture_output=True, text=True)
    folder = Path(out.stdout.strip()) / "studio" / "stacked" if out.returncode == 0 else None
    found = []
    for path in sorted(folder.glob("*.json")) if folder and folder.is_dir() else []:
        try:
            item = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(item, dict) and (only is None or str(item.get("pr", path.stem)) in only):
            at = item.get("at") or dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).replace(microsecond=0).isoformat()
            found.append({"pr": item.get("pr", path.stem), "at": at})
    return found


def parked_open(root: Path) -> int:
    path = root / OPEN_QUESTIONS
    body = path.read_text() if path.is_file() else ""
    return sum(1 for entry in re.split(r"^(?=## Q-\d+ )", body, flags=re.MULTILINE)
               if entry.startswith("## Q-") and re.search(r"^- Status: open$", entry, re.MULTILINE))


def metrics(root: Path, *, open_prs: list[str] | None = None, at: dt.datetime | None = None) -> dict[str, Any]:
    """The six numbers of spec 3.4 and the times of D-093, the one place they are computed. Reads the question queue, the rulings, the run trace,
    the stacking records and the parked questions; writes nothing. A number with no data is None."""
    at = at or dt.datetime.now(dt.timezone.utc)
    lines = _jsonl(root / QUESTIONS)
    marks = sorted(str(item["reported"]) for item in lines if item.get("reported"))
    marker = marks[-1] if marks else ""
    asked = [item for item in lines if item.get("question")]
    since = [item for item in asked if str(item.get("at", "")) > marker]
    waits = []
    for item in asked:
        found = find_ruling(root, str(item["question"]))
        minutes = _minutes(item.get("at"), found.get("at")) if found else None
        if minutes is not None and minutes >= 0:
            waits.append(minutes)
    leaf = [item for item in policy_runs(root) if item.get("class") == "leaf"]
    rate = round(100 * sum(1 for item in leaf if item.get("outcome") == "landed") / len(leaf)) if leaf else None
    ages = [(_minutes(item["at"], at.isoformat()), item["at"]) for item in stacked_records(root, open_prs)]
    ages = [(minutes, stamp) for minutes, stamp in ages if minutes is not None]
    # A stacked pull request that was already there at the last report has outlived one report cycle.
    overdue = [stamp for _, stamp in ages if marker and stamp < marker]
    result: dict[str, Any] = {
        "interrupts_since_report": sum(1 for item in since if item.get("interrupt")),
        "questions_asked": len(since),
        "median_minutes_to_ruling": statistics.median(waits) if waits else None,
        "auto_land_rate": rate,
        "oldest_stacked_minutes": max(minutes for minutes, _ in ages) if ages else None,
        "open_questions": len(queued(root)) + parked_open(root),
        "stacked_over_one_cycle": len(overdue),
    }
    below = []
    if rate is not None and rate <= LEAF_LAND_TARGET:
        below.append(f"auto-land rate {rate}% on leaf slices")
    if overdue:
        below.append(f"{len(overdue)} stacked pull request(s) older than one report cycle")
    result["below_target"] = below
    return {**result, **times(root)}


def fast_loop(root: Path) -> str:
    """The everyday test command: testing.fast_cmd, else gates.test_cmd. Empty when neither is set or there is no project."""
    try:
        profile = load(root)["profile"]
    except (ValueError, OSError):
        return ""
    return str(profile["testing"].get("fast_cmd") or profile["gates"].get("test_cmd") or "").strip()


def times(root: Path) -> dict[str, Any]:
    """Where the waiting is, from the trace land.py writes (D-093): median minutes from last commit to landing, the minutes
    one review round costs (from a fix to the point where the next review or the merge can go on), the newest passing fast loop against the median of the ten before it, and the slowest command of the last ten measured runs."""
    found = runs(root)
    waits = [item["commit_to_landing_s"] / 60 for item in found if isinstance(item.get("commit_to_landing_s"), (int, float))]
    measured = [[gate for gate in item["gates"] if isinstance(gate, dict) and isinstance(gate.get("s"), (int, float))]
                for item in found if isinstance(item.get("gates"), list)]
    command = fast_loop(root)
    loops = [gate["s"] for gates in measured for gate in gates if command and gate.get("cmd") == command and gate.get("ok")]
    slow = max((gate for gates in measured[-10:] for gate in gates), key=lambda gate: gate["s"], default=None)
    rounds = list({(item.get("pr"), item.get("commit")): item for item in found if isinstance(item.get("round_s"), (int, float))}.values())
    longest = max((item["round_cmd"] for item in rounds[-10:] if isinstance(item.get("round_cmd"), dict) and isinstance(item["round_cmd"].get("s"), (int, float))),
                  key=lambda gate: gate["s"], default=None)
    return {"median_minutes_to_landing": statistics.median(waits) if waits else None,
            "median_minutes_per_round": statistics.median(item["round_s"] / 60 for item in rounds) if rounds else None,
            "round_command": {"cmd": str(longest.get("cmd", "")), "s": longest["s"]} if longest else None,
            "fast_loop_s": loops[-1] if loops else None,
            "fast_loop_median_s": statistics.median(loops[-11:-1]) if len(loops) > 1 else None,
            "slowest_command": {"cmd": str(slow.get("cmd", "")), "s": slow["s"]} if slow else None}


def metrics_text(found: dict[str, Any]) -> str:
    wait, age, rate = found["median_minutes_to_ruling"], found["oldest_stacked_minutes"], found["auto_land_rate"]
    text = ("Human load: " + "; ".join([
        f"interrupts since last report: {found['interrupts_since_report']}",
        f"questions asked: {found['questions_asked']}",
        f"median time to a ruling: {_spoken(wait) if wait is not None else 'n/a'}",
        f"auto-land rate: {f'{rate}%' if rate is not None else 'n/a'} (target above {LEAF_LAND_TARGET}%)",
        f"oldest stacked PR: {_spoken(age) if age is not None else 'n/a'} (target: one report cycle)",
        f"open Q- items: {found['open_questions']}"]) + ".")
    land, loop, usual, slow = (found[key] for key in ("median_minutes_to_landing", "fast_loop_s", "fast_loop_median_s", "slowest_command"))
    lap, long = found["median_minutes_per_round"], found["round_command"]
    slowest = f"`{one_line(slow['cmd'], 60)}` {slow['s']:g} s" if slow else "n/a"
    text += "\nTime (median): " + "; ".join([
        f"commit to landing {_spoken(land) if land is not None else 'n/a'}",
        f"review round {_spoken(lap) if lap is not None else 'n/a'}" + (f" (mostly `{one_line(long['cmd'], 60)}`)" if long else ""),
        f"fast loop {f'{loop:g} s' if loop is not None else 'n/a'} (last ten {f'{usual:g} s' if usual is not None else 'n/a'})",
        f"slowest command {slowest}"]) + "."
    if found["below_target"]:
        text += f"\nBelow target: {'; '.join(found['below_target'])}. The retro must name why."
    return text


# --- trust ramp --------------------------------------------------------------------

# Answers: autonomy that opens by default is trusted before it has earned it (matt software-factory, "Start slow", spec P1-19).
# A task type starts at one leaf landing in five audited by the builder after it landed; clean landings open it to one in ten.
TRUST_EVERY, TRUST_RELAXED, TRUST_AFTER = 5, 10, 20


def _run_label(item: dict[str, Any]) -> str:
    return " ".join(part for part in (f"#{item['pr']}" if item.get("pr") else "", str(item.get("task") or item.get("commit") or "")) if part)


def trust(root: Path) -> dict[str, dict[str, Any]]:
    """The audit level per task type, read from the run trace: leaf landings by the policy since the last escaped defect,
    how many defects escaped, the sampled landings and the sample rate now. A person's landing earns no trust and is never
    sampled: they already looked at it. A line with no type is the type `general`."""
    found: dict[str, dict[str, Any]] = {}
    for item in policy_runs(root):
        entry = found.setdefault(str(item.get("type") or "general"), {"clean": 0, "escaped": 0, "sampled": []})
        if item.get("escaped"):
            entry["clean"], entry["sampled"] = 0, []
            entry["escaped"] += 1
        elif item.get("class") == "leaf" and item.get("outcome") == "landed":
            entry["clean"] += 1
            if entry["clean"] % (TRUST_EVERY if entry["clean"] <= TRUST_AFTER else TRUST_RELAXED) == 0:
                entry["sampled"].append(_run_label(item))
    for entry in found.values():
        entry["one_in"] = TRUST_RELAXED if entry["clean"] >= TRUST_AFTER else TRUST_EVERY
    return found


def escaped_defect(root: Path, pr: str, kind: str) -> str:
    """Record a bug traced back to a leaf pull request. The ramp for that type starts again, and the retro gets the
    check to write (CV-4: a prose rule that failed becomes a check)."""
    number, kind = pr.strip().lstrip("#"), kind.strip().lower()
    if not number.isdigit() or not kind:
        raise ValueError("--escaped needs a pull request number and --type needs a task type")
    entry = {"time": now(), "task": f"escaped defect traced to #{number}", "pr": number, "type": kind, "escaped": True}
    path = runs_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(entry) + "\n")
    return (f"Trust for {kind} is back to 1 in {TRUST_EVERY}.\n"
            f"Check proposal: find the rule, prose or habit that let #{number} land, and turn it into a check that fails on this defect "
            f"(a test, a hook or a row in CONSTRAINTS.md). The retro records it as a D- (studio.py decide). Until then the type stays at 1 in {TRUST_EVERY}.")


def trust_text(found: dict[str, dict[str, Any]], *, brief: bool = False) -> str:
    """One line per task type. The sampled landings are proof the builder may open, never a blocker."""
    lines = []
    for kind, entry in sorted(found.items()):
        shown = entry["sampled"][-3:]
        if brief and not shown:
            continue
        more = f", {TRUST_AFTER - entry['clean']} more clean for 1 in {TRUST_RELAXED}" if entry["one_in"] == TRUST_EVERY else ""
        lines.append(f"- {kind}: 1 in {entry['one_in']}; {entry['clean']} clean leaf landing(s) since the last reset{more}"
                     + (f"; audit sample: {'; '.join(shown)}" if shown else ""))
    if brief:
        return "Trust ramp (sampled leaf pull requests are proof, never blockers):\n" + "\n".join(lines) if lines else ""
    return "\n".join(lines) or f"No leaf landings in the run trace yet: every task type starts at 1 in {TRUST_EVERY}."


# --- event kit ---------------------------------------------------------------------

# What an empty event repository may already hold: the harness, and the files a new repository starts with.
HARNESS_TOP = {".git", ".product-studio", ".claude", ".github", ".gitignore", "env.example", "AGENTS.md", "CLAUDE.md",
               "README.md", "LICENSE"}


def product_code(root: Path) -> list[str]:
    """Paths outside the harness. Any one of them means the repository is not empty, so the from-scratch rule is gone."""
    found = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if rel.parts[0] in HARNESS_TOP or rel.parts[:2] == ("scripts", "studio") or rel.parts[0] == "docs" or path.is_dir():
            continue
        found.append(rel.as_posix())
    return found


def key_name(partner: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", partner.upper()).strip("_") + "_API_KEY"


def gate_dry_run(root: Path, profile: dict[str, Any]) -> list[str]:
    """What the free gate would run, step by step, without running any of it. A step with no command is named."""
    gates = profile["gates"]
    steps = [("secrets guard", "on" if gates.get("secrets_guard", True) else ""),
             ("format", gates.get("format_cmd") if gates.get("format") else ""),
             ("build", gates.get("build_cmd")), ("test", gates.get("test_cmd")), ("smoke", gates.get("smoke_cmd"))]
    lines = [f"gate dry run, {profile['integration']['mode']} mode: nothing was run"]
    lines += [f"  {name}: {command if command else 'not set'}" for name, command in steps]
    if not (root / "scripts/studio/land.py").is_file():
        lines.append("  land.py: not installed: run the review-loop scaffold before the event")
    if not gates.get("test_cmd"):
        lines.append("  the gate would refuse every commit: set profile.gates.test_cmd")
    return lines


def ci_gate(root: Path, doc: dict[str, Any], template: Path) -> str:
    """D-023: in production with no CI, write the project gate workflow from the template. It never edits a workflow, never
    replaces one, and so never replaces its own output: once it exists, CI is no longer "none"."""
    if doc["state"] != "production":
        return f"ci-gate: the state is {doc['state']}: only production gets a project gate. Nothing written"
    branch = doc["profile"]["merge"]["integration_branch"]
    if not re.fullmatch(r"[A-Za-z0-9][\w./-]*", branch):
        raise ValueError(f"profile.merge.integration_branch {branch!r} is not a plain branch name")
    found = detect_stack(root)
    try:
        text = template.read_text()
    except OSError as error:
        raise ValueError(f"ci-gate: cannot read the template {template}: {error}")
    text = text.replace("{{INTEGRATION_BRANCH}}", branch).replace("{{RUNS_ON}}", "macos-latest" if found["stack"] == "swift" else "ubuntu-latest")
    folder = root / ".github/workflows"
    names = sorted(path.name for path in folder.iterdir() if path.suffix in (".yml", ".yaml")) if folder.is_dir() else []
    if names or found["ci"] != "none":
        seen = f"a workflow exists ({', '.join(names)})" if names else f"CI is {found['ci']}"
        carry = ("These are GitHub Actions steps: carry their three commands into your CI.\n" if found["ci"] == "other" else "")
        return (f"ci-gate: {seen}. Nothing written and nothing edited: .github is a sensitive path.\n"
                f"Add these steps as the first steps of a job, indented under its `steps:`, in a workflow that runs on pull_request and on a push to {branch}. "
                f"The first step is the checkout: skip it if the job already checks out the pull request, with credentials kept so that git fetch works. "
                f"{carry}Then ask the builder to make that check required for {branch} in the repository settings.\n"
                + ("profile.testing.areas is set: the steps below only pick the suites. Copy the job `area` and the job `studio-gate` "
                   f"from {template} too, with the outputs of the job `fast`, or no area's suite runs in CI.\n"
                   if doc["profile"]["testing"].get("areas") else "")
                + text.split("    steps:\n", 1)[1].split("\n\n  ", 1)[0] + "\n")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "studio-gate.yml").write_text(text)
    except OSError as error:
        raise ValueError(f"ci-gate: cannot write .github/workflows/studio-gate.yml: {error}")
    return (f"wrote .github/workflows/studio-gate.yml (integration branch {branch}). It only reports: until the builder makes the check "
            f"studio-gate required for {branch} in the repository settings, a pull request can merge while it is red. .github is a "
            "sensitive path: this file is a pull request for the builder")


def brief_domains(brief: Path) -> list[str]:
    """The host of every URL in the partner technology rows of the track brief. No wildcard, no host the brief lacks."""
    if not brief.is_file():
        return []
    text = brief.read_text()
    match = re.search(r"^## Partner technologies\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    hosts: list[str] = []
    for row in (match.group(1).splitlines() if match else []):
        if not row.lstrip().startswith("|"):
            continue
        for url in re.findall(r"https?://[^\s|)>\]]+", row):
            try:
                host = (urlparse(url).hostname or "").lower().rstrip(".")
            except ValueError:
                continue
            if DOMAIN.fullmatch(host) and not host.startswith("*") and host not in hosts:
                hosts.append(host)
    return hosts


def prepare_event(root: Path, partners: list[str], *, plan: str = "pro") -> list[str]:
    """The day-before kit: project file, env.example, key check, gate dry run. Writes no secret and makes no call."""
    root.mkdir(parents=True, exist_ok=True)
    code = product_code(root)
    if code:
        shown = ", ".join(code[:3]) + (f" and {len(code) - 3} more" if len(code) > 3 else "")
        raise ValueError(f"not an empty repository: found product code ({shown}). The event kit starts from scratch")
    names = [p.strip() for p in partners if p.strip()]
    keys = [key_name(p) for p in names]
    if len(set(keys)) != len(keys) or any(key == "_API_KEY" for key in keys):
        raise ValueError("each partner needs a distinct name made of letters or digits")
    template = Path(__file__).resolve().parent.parent / "templates/event/check_keys.py"
    if not template.is_file():
        raise ValueError("run prepare from the skill's own scripts/studio.py: the key-check template is not in this copy")
    out = []
    if (root / STATE).exists():
        doc = load(root)
        if doc["state"] != "event":
            raise ValueError(f"the project is in state {doc['state']}: the event kit is for an event")
        out.append(f"kept {STATE}")
    else:
        doc = new_project(root.name, "event", plan)
        save(root, doc)
        out.append(f"created {STATE} (state event, plan {plan})")
    local = root / "scripts/studio/studio.py"
    if Path(__file__).resolve() != local.resolve():
        local.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).resolve(), local)
    env = ["# Partner keys. Copy with cp env.example .env, fill in, never commit .env. The demo runs with none of them."]
    env += [f"{key}=" for key in keys]
    (root / "env.example").write_text("\n".join(env) + "\n")
    check = root / "scripts/studio/check_keys.py"
    check.parent.mkdir(parents=True, exist_ok=True)
    pairs = "[" + ", ".join(f"({p!r}, {k!r})" for p, k in zip(names, keys)) + "]"
    check.write_text(template.read_text().replace("__PARTNERS__", pairs))
    ignore = root / ".gitignore"
    have = ignore.read_text() if ignore.exists() else ""
    if ".env" not in have.splitlines():
        ignore.write_text(have + ("" if not have or have.endswith("\n") else "\n") + ".env\n")
    added: list[str] = []
    have = list(doc["profile"]["isolation"]["allowed_domains"])
    for host in brief_domains(root / ".product-studio/ideation/track-brief.md"):
        if host not in have:
            added.append(host)
            have.append(host)
    if added:
        set_value(doc, "profile.isolation.allowed_domains", json.dumps(have))
        save(root, doc)
        out += [f"sandbox allowlist: added {host} (partner domain from track-brief.md)" for host in added]
    elif (root / ".product-studio/ideation/track-brief.md").is_file():
        out += ["sandbox allowlist: track-brief.md names no new partner domain: the allowlist holds the defaults and what was added before"]
    else:
        out += ["sandbox allowlist: no track-brief.md: the allowlist holds only the defaults"]
    out += [f"wrote env.example ({len(keys)} key name(s)), scripts/studio/check_keys.py (every check is a stub: not wired)"]
    return out + gate_dry_run(root, doc["profile"])


# --- command line -----------------------------------------------------------------

def heavy(argv: list[str]) -> int:
    """`studio.py heavy [--timeout s] -- <command>`: the review-loop's wrapper, one heavy run at a time, nothing left behind."""
    script = Path(__file__).resolve().parent / "heavy.py"
    if not script.is_file():
        print("error: heavy.py is not beside this script: run the review-loop install again", file=sys.stderr)
        return 2
    os.execv(sys.executable, [sys.executable, str(script), *argv])


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["heavy"]:  # its command follows --, which argparse would read as this script's own
        return heavy(argv[1:])
    parser = argparse.ArgumentParser(description="Product Studio project state.")
    parser.add_argument("--dir", type=Path, default=Path.cwd(), help="project root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="create the state file and copy this script into the project")
    p.add_argument("name")
    p.add_argument("--state", required=True, choices=sorted(PRESETS) + sorted(STATE_ALIASES),
                   help="how much rigor the project carries (mvp is the old name of prototype)")
    p.add_argument("--plan", choices=sorted(PLANS), help="max or pro; left out, this machine's last answer (defaults.json), and none stored is an error")
    p.add_argument("--research", default="builtin", help="builtin, or the name of an MCP search server")
    p.add_argument("--design", default="none")
    p.add_argument("--force", action="store_true", help="replace an existing state file")
    p = sub.add_parser("show", help="print the state, or one field such as profile.merge_policy")
    p.add_argument("field", nargs="?")
    p = sub.add_parser("set", help="set state, plan, research, design, stacking, profile.* or budget.*")
    p.add_argument("pairs", nargs="+", metavar="key=value")
    p = sub.add_parser("delegate", help="the builder's bounded grant (in production 14 days at most, integration branch only); commits and pushes it to the integration branch")
    switch = p.add_subparsers(dest="action", required=True)
    on = switch.add_parser("on")
    on.add_argument("--until", required=True, help="ISO 8601 with an offset or Z")
    on.add_argument("--paid-cap", type=float, required=True, help="US dollars")
    on.add_argument("--packages", required=True, help="comma-separated npm names")
    on.add_argument("--domains", required=True, help="comma-separated")
    on.add_argument("--scope", choices=GRANT_SCOPES, default="integration",
                    help="integration (default): the release branch waits for you; release: the checkpoint promotes too")
    ask = switch.add_parser("request", help="for an agent: open the pull request that asks for a grant; it always waits for the builder")
    ask.add_argument("--until", required=True, help="ISO 8601 with an offset or Z")
    ask.add_argument("--why", default="", help="one sentence for the builder")
    ask.add_argument("--paid-cap", type=float, default=0, help="US dollars")
    ask.add_argument("--packages", default="", help="comma-separated npm names")
    ask.add_argument("--domains", default="", help="comma-separated")
    ask.set_defaults(scope="integration")
    switch.add_parser("off", help="end the grant: anyone may, at any time, from any branch")
    sub.add_parser("preflight", help="before a delegate run: check what only the builder can fix, then print the run prompt and the /goal line")
    p = sub.add_parser("phase", help="record the current phase and the next one")
    p.add_argument("current")
    p.add_argument("--next", default="")
    p = sub.add_parser("decide", help="append a decision or an assumption to the decision log")
    p.add_argument("text")
    p.add_argument("--why", default="")
    p.add_argument("--assumption", action="store_true")
    p.add_argument("--supersedes", default="")
    p.add_argument("--lanes", default="")
    p.add_argument("--revisit", default="")
    p = sub.add_parser("rule", help="store the builder's answer to a question, word for word")
    p.add_argument("question")
    p.add_argument("answer")
    p.add_argument("--approval", action="store_true", help="the answer is an approval: only a clear yes counts")
    p.add_argument("--decide", action="store_true", help="also write a D- entry (needs --why)")
    p.add_argument("--why", default="")
    p = sub.add_parser("ask", help="check the ruling store, then format a question for the builder")
    p.add_argument("question")
    p.add_argument("--recommend", default="", help="what you would choose (required)")
    p.add_argument("--why", default="", help="the reason for the recommendation")
    p.add_argument("--interrupt", choices=INTERRUPT_CLASSES, help="stop the builder now: one of the four classes. "
                   "Without it the question is queued for the next report")
    p.add_argument("--proof", default="", help="a link to the test, screenshot pair, number or diff")
    p.add_argument("--on-yes", default="", help="what happens on a yes (with --on-no; required unless --options)")
    p.add_argument("--on-no", default="", help="what happens on a no")
    p.add_argument("--options", default="", help="for a question that is not yes or no: each answer and what it does")
    p = sub.add_parser("park", help="park an open question that blocks one lane or slice, or close one with --close")
    p.add_argument("question", nargs="?")
    p.add_argument("--settle", default="", help="the act that would settle it (required)")
    p.add_argument("--blocks", default="", help="the lane (from team.json) or the id (BH-###, DS-##, FX-###, slice-N) that stops until it is answered (required)")
    p.add_argument("--close", default="", metavar="Q-NNN", help="close this question")
    p.add_argument("--answer", default="", help="the ruling, word for word (with --close)")
    p = sub.add_parser("pin", help="write or refresh the block in AGENTS.md")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--decline", action="store_true", help="record that the pin was offered and refused")
    p = sub.add_parser("discover", help="report the tools a script can see")
    p.add_argument("--write", action="store_true")
    p = sub.add_parser("term", help="add a term to GLOSSARY.md (created at the first term), or list the terms")
    p.add_argument("term", nargs="?")
    p.add_argument("definition", nargs="?")
    p.add_argument("--supersede", action="store_true", help="replace the definition of a term that already has one")
    p.add_argument("--list", action="store_true", help="print the terms")
    p = sub.add_parser("run", help="add to the run trace what only the session knows: models, tokens, duration, outcome")
    p.add_argument("task")
    p.add_argument("--slice", dest="slice_id")
    p.add_argument("--model", action="append", default=[], metavar="ROLE=ID")
    p.add_argument("--tokens", type=int)
    p.add_argument("--duration", type=float, help="seconds")
    p.add_argument("--outcome", choices=RUN_OUTCOMES)
    p = sub.add_parser("runs", help="print the run trace, one line per run")
    p.add_argument("--last", type=int, help="only the last n")
    p = sub.add_parser("bench", help=f"cost against quality per role and model from the run trace; needs {BENCH_MIN_SLICES} recorded slices")
    p.add_argument("--margin", type=int, default=BENCH_MARGIN, help="two models are tied when their landed counts differ by at most this")
    p.add_argument("--plan", nargs="+", metavar="ROLE=MODEL", help="print the replay plan and token estimate for another mix; replays nothing")
    p = sub.add_parser("metrics", help="the six human-load numbers and where the time goes; below target, the retro must name why")
    p.add_argument("--json", action="store_true")
    p.add_argument("--open", help="comma-separated numbers of the open stacked pull requests (land.py passes them)")
    p = sub.add_parser("trust", help="the audit level per task type from the run trace; --escaped records a defect that got through")
    p.add_argument("--escaped", metavar="PR", help="a bug traced back to this leaf pull request")
    p.add_argument("--type", dest="task_type", help="with --escaped: the task type of that pull request")
    p.add_argument("--brief", action="store_true", help="only the types with a sampled landing (land.py summary uses it)")
    p = sub.add_parser("constraints", help="CONSTRAINTS.md: write it with init, run its checks with check")
    p.add_argument("action", choices=("init", "check"))
    p.add_argument("--floor", action="store_true", help="init: apply the defaults with no question (production parks a Q- per question)")
    p.add_argument("--set", action="append", default=[], metavar="ID=NUMBER", help="init: the builder's answer for one row")
    p.add_argument("--on-fail", action="append", default=[], metavar="ID=block|warn")
    p.add_argument("--check", action="append", default=[], metavar="ID=COMMAND")
    p.add_argument("--force", action="store_true", help="init: replace an existing file")
    p.add_argument("--json", action="store_true", help="check: print the results as JSON")
    sub.add_parser("friction", help="list blocks that happened more than once")
    p = sub.add_parser("spend", help="record a paid call in docs/agent/budget_ledger.md; exits 3 over profile.budget.paid_cap_usd (a money interrupt)")
    p.add_argument("usd", type=float)
    p.add_argument("what")
    sub.add_parser("private-check", help="production: fail when a test file names a path in profile.merge.private_paths")
    sub.add_parser("heavy", help="[--timeout s] -- <command>: run a browser, simulator or full test run alone on this machine, and end all it started")
    p = sub.add_parser("measure", help="run the fast loop once and say its seconds against profile.testing.fast_budget_s")
    p.add_argument("--once", action="store_true", help="only when the trace holds no run of it: what the scaffold calls")
    p = sub.add_parser("ci-gate", help="production with no CI: write .github/workflows/studio-gate.yml from the template; with a workflow, print the steps to add")
    p.add_argument("--template", type=Path, required=True, help="graduate's templates/studio-gate.yml")
    sub.add_parser("licences", help="check docs/ATTRIBUTION.md for NC, research-only and copyleft assets; blocks in production")
    p = sub.add_parser("audit", help="show whether an audit round is due after a state change")
    p.add_argument("--done", action="store_true", help="record that the audit round was run")
    p = sub.add_parser("prepare", help="the day before an event: env.example, key check, gate dry run, in an empty repository")
    p.add_argument("--event", action="store_true", required=True)
    p.add_argument("--partners", default="", help="comma-separated partner names, one key name each")
    p.add_argument("--plan", choices=sorted(PLANS), help="left out: this machine's last answer, else pro (this command cannot ask)")
    p = sub.add_parser("signal", help="log one growth-loop event on a concept a spine decision rests on")
    p.add_argument("event", choices=SIGNAL_EVENTS)
    p.add_argument("--concept", required=True, help="a short tag, for example quantization")
    p.add_argument("--decision", default="", help="the D- id or question the event belongs to")
    p = sub.add_parser("learning", help="the growth loop: show, off, on, forget <n>, decline <concept>; report is what land.py prints")
    p.add_argument("action", choices=("show", "off", "on", "forget", "decline", "report", "mark", "record"))
    p.add_argument("target", nargs="?", default="", help="forget: the event number; decline, mark, record: the concept")
    p.add_argument("--said", default="", help="record: the builder's teach-back, verbatim")
    p.add_argument("--rating", default="", help="record: right or off")
    p.add_argument("--explain", default="", help="report: the number of the spine question to offer an explain-back on")
    p = sub.add_parser("note", help="add a dated note to docs/agent/notes/, or supersede an old one")
    p.add_argument("title")
    p.add_argument("text")
    p.add_argument("--supersedes", default="", help="the id of the note this one replaces (N-###)")
    p = sub.add_parser("retro", help="no flag: the low findings logged; --due: is this session the retro; --done <D- id>: record its one change")
    p.add_argument("--due", action="store_true")
    p.add_argument("--done", default="", metavar="D-ID")
    p.add_argument("--change", default="", help="with --done: add, move (prose into a check) or remove")
    p.add_argument("--patch", default="", metavar="WHAT", help="print the branch and pull request body for a patch to .claude/ or the bundle; edits nothing")
    p.add_argument("--answers", default="", help="with --patch: the failure it answers; it must have occurred twice")
    sub.add_parser("consolidate", help="production: flag stale ids, orphan notes, duplicate open decisions and date words; fixes nothing")
    sub.add_parser("card", help="a few lines for the start of a session; prints nothing outside a studio project")
    args = parser.parse_args(argv)
    root = args.dir.resolve()
    if args.command == "card":
        # A session hook runs this in every project: it must stay silent and succeed when there is nothing to say.
        try:
            text = card(root if (root / STATE).is_file() else Path(os.environ.get("CLAUDE_PROJECT_DIR") or root))
        except Exception:  # noqa: BLE001 - a hook that fails blocks the session
            text = ""
        if text:
            print(text)
        return 0
    try:
        if args.command == "init":
            if (root / STATE).exists() and not args.force:
                raise ValueError(f"{STATE} exists: use `set` to change it, or --force to replace it")
            plan = args.plan or stored_plan()
            if not plan:
                raise ValueError("no plan profile: none was given and none is stored on this machine. Ask the builder, then pass --plan max or --plan pro")
            doc = new_project(args.name, args.state, plan, research=args.research, design=args.design)
            save(root, doc)
            remember_plan(plan)
            local = root / "scripts/studio/studio.py"
            if Path(__file__).resolve() != local.resolve():
                local.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(__file__).resolve(), local)
            print(f"created {STATE} (state {doc['state']}, plan {plan}); project copy at scripts/studio/studio.py")
            return 0
        if args.command == "prepare":
            print("\n".join(prepare_event(root, args.partners.split(","), plan=args.plan or stored_plan() or "pro")))
            if args.plan:
                remember_plan(args.plan)
            return 0
        if args.command == "decide":
            new_id = decide(root, args.text, args.why, kind="assumption" if args.assumption else "decision",
                            supersedes=args.supersedes, lanes=args.lanes, revisit=args.revisit)
            print(new_id)
            return 0
        if args.command == "rule":
            if args.decide and not args.why.strip():
                raise ValueError("--decide needs --why")
            item = rule(root, args.question, args.answer, approval=args.approval)
            if args.approval and item["approval"] == "hedged":
                print("recorded as NOT approved: ask once more and require a plain yes or no")
                return 0
            if args.approval and item["approval"] == "no":
                print("recorded: a no. It is a ruling and is not asked again")
                return 0
            print("recorded")
            if args.decide:
                print(decide(root, f"{args.question.strip()} -> {args.answer.strip()}", args.why))
            return 0
        if args.command == "ask":
            known = find_ruling(root, args.question)
            if known:
                print(f"already ruled on {known['date']} (commit {known.get('commit') or 'none'}): {known['answer']}")
                return 3
            if not args.recommend.strip() or not args.why.strip():
                raise ValueError("a question to the builder carries your recommendation and its reason: "
                                 "--recommend and --why (facts are your job, decisions are theirs)")
            if any(_norm(str(item["question"])) == _norm(args.question) for item in queued(root)):
                print("already queued: it waits for the next report; do not ask it again")
                return 3
            if not args.proof.strip() or not ((args.on_yes.strip() and args.on_no.strip()) or args.options.strip()):
                raise ValueError("a brief carries its proof (a path, link or number) and what happens on each answer: "
                                 "--proof and --on-yes with --on-no, or --options")
            item = enqueue(root, args.question, args.recommend, args.why, interrupt=args.interrupt or "", proof=args.proof,
                           on_yes=args.on_yes, on_no=args.on_no, options=args.options)
            print(brief_text(item, root))
            if args.interrupt:
                print(f"Interrupt ({args.interrupt}): stop and put this to the builder now.")
            else:
                print("Queued: no interrupt class, so it waits for the next report (land.py summary). Keep working.")
            return 0
        if args.command == "note":
            print(add_note(root, args.title, args.text, supersedes=args.supersedes))
            return 0
        if args.command == "park":
            if args.close:
                close_park(root, args.close, args.answer)
                print(f"closed {args.close}: the answer is stored as a ruling")
            else:
                print(park(root, args.question or "", args.settle, args.blocks))
            return 0
        if args.command == "term":
            if args.list:
                print("\n".join(sorted(glossary_terms(root), key=str.lower)))
                return 0
            if not args.term or not args.definition:
                raise ValueError("term needs a term and a definition, or --list")
            print(f"{add_term(root, args.term, args.definition, supersede=args.supersede)}: {args.term.strip()}")
            return 0
        if args.command == "run":
            print(json.dumps(record_run(root, args.task, slice_id=args.slice_id, models=args.model, tokens=args.tokens,
                                        duration=args.duration, outcome=args.outcome)))
            return 0
        if args.command == "runs":
            print("\n".join(json.dumps(item) for item in runs(root, args.last)))
            return 0
        if args.command == "bench":
            print(bench_text(root, args.margin, args.plan))
            return 0
        if args.command == "metrics":
            found = metrics(root, open_prs=[n for n in args.open.split(",") if n] if args.open is not None else None)
            print(json.dumps(found, indent=2) if args.json else metrics_text(found))
            return 0
        if args.command == "trust":
            if args.escaped is not None:
                print(escaped_defect(root, args.escaped, args.task_type or ""))
                if (root / STATE).is_file() and granted(root, load(root)):  # what it cleared is in doubt too (D-105)
                    print(delegate(root, load(root), None, why=f"a defect escaped, traced to #{args.escaped.strip().lstrip('#')}"))
            else:
                text = trust_text(trust(root), brief=args.brief)
                if text:
                    print(text)
            return 0
        if args.command == "friction":
            print(json.dumps(friction(root), indent=2))
            return 0
        if args.command == "constraints":
            mode = load(root)["profile"]["constraints"]
            if args.action == "init":
                pairs = [dict(item.split("=", 1) for item in group if "=" in item) for group in (args.set, args.on_fail, args.check)]
                path, parked = init_constraints(root, mode, floor=args.floor, numbers=pairs[0], on_fail=pairs[1], commands=pairs[2], force=args.force)
                print(f"wrote {path.name}" + (f"; parked {', '.join(parked)}" if parked else ""))
                return 0
            if mode == "none" or not (root / CONSTRAINTS).is_file():
                print("no constraints in this state" if mode == "none" else f"no {CONSTRAINTS}: run `studio.py constraints init`")
                return 0
            results = run_constraints(root)
            print(json.dumps(results) if args.json else "\n".join(
                r["detail"] if r["status"] == "no_check" else
                f"{r['status']:9} {r['id']} {r['constraint']} ({r['number']})" + (f": {r['detail']}" if r["detail"] else "") for r in results))
            return 1 if any(r["status"] in ("block", "no_check") for r in results) else 0
        if args.command == "discover" and not args.write:
            print(json.dumps(discover(root), indent=2))
            return 0
        doc = load(root)
        if args.command == "delegate":
            grant = grant_from(args.until, args.paid_cap, args.packages, args.domains, args.scope, doc["state"]) if args.action != "off" else None
            print(delegate(root, doc, grant, typed_confirmation, asks=args.action == "request", why=getattr(args, "why", "")))
            return 0
        if args.command == "preflight":
            checks, grant = preflight(root, doc)
            print("\n".join(f"{'ok  ' if passed else 'FAIL'} {line}" for passed, line in checks))
            failed = sum(not passed for passed, _ in checks)
            if failed or not grant:
                print(f"preflight: {failed} check(s) failed", file=sys.stderr)
                return 1
            if doc["state"] == "production":  # work goes on as before, and land.py auto clears what the grant covers
                print("\nA grant in production needs no run prompt: `scripts/studio/land.py auto <pr>` reads it.")
                return 0
            print(f"\nStart an interactive session in this folder, signed in with a claude.ai subscription:\n\n"
                  f"{start_lines(doc['profile']['lead'])}\n\nFor the plan and the contract pull request type `/effort high` first, and "
                  f"`/effort {doc['profile']['lead']['effort']}` after.\n\nPaste this as the run prompt:\n\n{run_prompt(grant)}\n\n"
                  f"Then paste this:\n\n{goal_condition(root, doc, grant)}\n\n"
                  "Claude Code waits for a usage limit to reset and goes on by itself, at most three times in a row and never for "
                  "a reset more than 24 hours away: keep the computer awake, and write any line if automatic continue has stopped")
            return 0
        if args.command == "show":
            value = lookup(doc, args.field) if args.field else doc
            print(value if isinstance(value, str) else json.dumps(value, indent=2))
            return 0
        if args.command == "retro":
            if args.patch:
                print(retro_patch(root, doc, args.patch, args.answers))
            elif args.done:
                print(retro_done(root, doc, args.done, args.change))
            elif args.due:
                print(retro_due(root, doc))
            else:
                print(retro_log(root))
            return 0
        if args.command == "consolidate":
            print(consolidate(root, doc))
            return 0
        if args.command == "signal":
            if doc["profile"]["learning"] != "on":
                print("learning is off: nothing logged")
                return 0
            print(json.dumps(log_signal(root, args.event, args.concept, args.decision)))
            return 0
        if args.command == "learning" and args.action not in ("off", "on"):
            if args.action == "show":
                print(learning_show(root, doc))
            elif args.action == "report":
                lines = learning_report(root, doc, explain=args.explain)
                if lines:
                    print("\n".join(lines))
            elif args.action == "mark":
                print(f"marked: {mark_concept(root, args.target)}. After a grill round that touches it, ask for one teach-back")
            elif args.action == "record":
                print(f"recorded: {record_teach_back(root, doc, args.target, args.said, args.rating)}")
            elif args.action == "forget":
                if not args.target.isdigit():
                    raise ValueError("forget needs the event number from `studio.py learning show`")
                gone = forget_signal(root, int(args.target))
                print(f"forgot event {args.target}: {gone.get('event')} {gone.get('concept')}")
            else:
                if not args.target.strip():
                    raise ValueError("decline needs the concept")
                log_signal(root, "declined", args.target)
                print(f"declined: {args.target.strip()}. Declined twice, it is not offered for {SILENCE_DAYS} days")
            return 0
        if args.command == "spend":
            ok, message = spend(root, doc, args.usd, args.what)
            print(message, file=sys.stdout if ok else sys.stderr)
            return 0 if ok else 3
        if args.command == "private-check":
            hits = private_in_tests(root, doc["profile"])
            if hits:
                print("a test reads from a private data path; use a fixture:\n" + "\n".join(hits), file=sys.stderr)
            return 1 if hits else 0
        if args.command == "measure":
            print(measure(root, doc["profile"], args.once))
            return 0
        if args.command == "ci-gate":
            print(ci_gate(root, doc, args.template))
            return 0
        if args.command == "licences":
            mode = doc["profile"]["licences"]
            if mode == "silent":
                return 0
            ref = f"origin/{doc['profile']['merge']['integration_branch']}"
            lock = landed_file(root, ref, ".product-studio/ideation/lock.md") if mode == "block" else None  # D-017: only a landed exemption lifts a block
            table = landed_file(root, ref, ATTRIBUTION) if mode == "block" else ""  # D-018
            risky = risky_licences(root, lock, ref, table)
            for flag in lgpl_flags(root, lock):  # flagged in prototype and production, never a change of exit code (D-014)
                print(flag)
            if not risky:
                return 0
            print(f"licences: {len(risky)} asset(s) cannot ship in a product: " + "; ".join(risky), file=sys.stderr if mode == "block" else sys.stdout)
            return 1 if mode == "block" else 0
        if args.command == "set":
            for pair in args.pairs:
                if "=" not in pair:
                    raise ValueError(f"expected key=value, got {pair}")
                key, raw = pair.split("=", 1)
                try:
                    set_value(doc, key, raw)
                except (TypeError, KeyError, AttributeError) as error:
                    raise ValueError(f"cannot set {key}: the value does not fit its place ({error!r})") from error
                if key == "plan":
                    remember_plan(doc["capabilities"]["plan_profile"])
            if (root / ".product-studio/scaffold.json").is_file():
                print("Generated agents, hooks and settings were filled from the old values: run the scaffold again "
                      "for each installed module, and `studio.py pin` if the project is pinned.")
        elif args.command == "learning":
            set_value(doc, "profile.learning", args.action)
            print(f"learning {args.action}" + (": no signal is logged and no lesson is offered" if args.action == "off" else ""))
        elif args.command == "audit":
            if args.done:
                doc["audit"] = {"due": False, "reason": ""}
            print(json.dumps(doc.get("audit", {"due": False, "reason": ""})))
        elif args.command == "phase":
            doc["phase"] = {"current": args.current, "next": args.next}
        elif args.command == "pin":
            if args.decline:
                doc["pin"] = {"offered": True, "accepted": False}
                print("pin declined: recorded, it will not be offered again")
            else:
                print(f"pin {pin(root, doc, remove=args.remove)}: AGENTS.md")
        elif args.command == "discover":
            found = discover(root)
            doc["capabilities"]["tools"] = found
            doc["capabilities"]["stacking"] = found["stacking"]
            doc["capabilities"]["discovered_at"] = now()
            recompile(doc)
            print(json.dumps(found, indent=2))
        doc["project"]["updated_at"] = now()
        save(root, doc)
        return 0
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
