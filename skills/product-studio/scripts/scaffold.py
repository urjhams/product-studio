#!/usr/bin/env python3
"""Copy a Product Studio module into a project, and take it out again.

A module is a directory with a `module.json` that lists files to copy and settings
to merge. This script fills `{{PLACEHOLDERS}}` from the project file, never overwrites
a file it did not write, and records a sha256 of everything it wrote so `--uninstall`
removes only what is still unchanged. One exception: a module that names `studio_py`
(review-loop) replaces the project's scripts/studio/studio.py, which `studio.py init` wrote,
when it is byte for byte a released copy (D-034). Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECT_FILE = Path(".product-studio/project.json")
MANIFEST = Path(".product-studio/scaffold.json")
SETTINGS = Path(".claude/settings.json")
RETIRED_ASK = tuple(f"Bash({python}scripts/studio/studio.py delegate:*)" for python in ("", "python3 "))  # 3.10.0 to 3.12.0
PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*(?::[a-z0-9-]+)?)\}\}")
LISTS = {"ALLOWED_DOMAINS"}  # placeholders whose value is a JSON list, filled as a list in settings
STUDIO_COPY = "scripts/studio/studio.py"
# sha256 of skills/product-studio/scripts/studio.py at each release, taken with
# `git show <commit>:skills/product-studio/scripts/studio.py` (D-034). A project's copy that matches one is a released
# copy nobody edited, and the review-loop install replaces it with the bundle's; a copy that matches none is kept.
# 3.0.0 and 3.1.0 have two each: studio.py changed between the version commit and the merge into dev.
# At each release that changes studio.py, add its sha here.
RELEASED_STUDIO = {
    "6e3071f77db79de7a08bcd8cd72f12464e4fc1489317538fa2a6a2873bd3803a": "3.0.0",  # e843b4e, the version commit
    "4ab8e7fe4aa4f2042dd465e22c848dccb4846759aaf1512997d40f6eaed7a0e4": "3.0.0",  # d6bc6b8, the merge of #18 into dev
    "d0b2072dd708d13973db78f5e30741848d8cdd42bf1e7d11fff9d047da175282": "3.1.0",  # e13b747, the version commit
    "06896df3b5131ec36b9085c1ce515a31bcb1650b9bc1d51f398bd191148baa5f": "3.1.0",  # b82e07c, the merge of #19 into dev; main 785cf7b
    "dc2f4611c615f710cc5c5a9e63bbac0c45009e0e511d23749dafe9e9ae80281c": "3.2.0",  # 1b630d0, and 230ae22, the merge of #21 into dev
    "a94c4db03d98e01f8129908e8a7106d1ea34f235e829c5addb99478b62d40d19": "3.3.0",  # 6441921 to 4f502b9, the merge of #22 into dev; main 0f8f670
    "a0e0b260471ef2b965336ac38a4b75cfd11f062c97b200b2af9187baf2f79bcc": "3.4.0",  # 10b1f8d, the last change to studio.py on v3.4
    "c31fe34da5e31670eaaffa415df5de2d5f343f6e07cd46c5c24469e15c78dcdf": "3.4.1",  # 8c8d24b, the last change to studio.py before 3.4.1 (D-052)
    "c3519e314000042b1f441c0dd6064bbab446e4271d4795b396496ce8a8bf893f": "3.5.0",  # e15f03b, the last change to studio.py before 3.5.0 (D-055, D-057)
    "6fb8fd375e8328c36f58049d39f03bd63c4d2e8824839aee8b7cdcc8fceaeed4": "3.6.0",  # 25b4011, the last change to studio.py before 3.6.0 (D-063, D-065, D-066, the D-065 addendum)
    "a78b977f49fafc1a46b9d0bcc003a10a3d86f6bddb9bbed2e152382649a3e176": "3.7.0",  # b73f222, the last change to studio.py before 3.7.0 (D-070)
    "d72ef8850f6cbbd7950ae1596107c6a6c4f3a0c05309658de4b8fe2478532e74": "3.8.0",  # f3933d9, the last change to studio.py before 3.8.0 (D-072)
    "78c5275b993c4902bc3059495a2b6914f82ccf2d702b48b9c2780f195e9ddd62": "3.8.1",  # ebc1f11, the last change to studio.py before 3.8.1 (D-074, D-075)
    "6e59758b9dfdf43302fc2ec0a25fa03f0aab45456e786cb4f0218eeef22994de": "3.9.0",  # 32d6b02, the last change to studio.py before 3.9.0 (D-077, D-080, D-084)
    "edf3570291c51c58711305bdead41f1bf210ea71722168a134364ccf2e491fc9": "3.10.0",  # setup_cmd and the preflight checks of the second review, the last change to studio.py before 3.10.0 (D-091)
    "e1da3c986baa2e2ca5548db1702e80bde074696766ad73db034736a1747c8b32": "3.11.0",  # 0c84e17, the last change to studio.py before 3.11.0 (D-102)
    "109f8dfd233dcb266cbb1cc42b7b4e4afea422e5185f0c81d83fc5d7b946f614": "3.12.0",  # the last change to studio.py before 3.12.0 (D-103, D-104)
    "8e44e92db79cbfaedfacacb94adcf83e243c88bec443de01e3ddd6cf7bc6ef04": "3.13.0",  # unreleased: the bundle's own copy, the hash moves with studio.py until the release
}
# Releases before 3.0.0 that wrote scripts/studio/studio.py. The install names such a copy and keeps it: going from 2.0.0
# to 3.x is a major version with no migration section in the README, so it is not replaced unasked.
OLDER_STUDIO = {
    "070d0f0215b546dc9271b5f14459ef4340dd99324873659d58f370b713dc1964": "2.0.0",  # 208ba8d, the merge of #17 into main
}


def sha(path: Path) -> str:
    return sha256_hex(path.read_bytes())


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def lookup(doc: dict[str, Any], dotted: str) -> Any:
    node: Any = doc
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def applies(condition: dict[str, Any] | None, project: dict[str, Any]) -> bool:
    """`{"field": "profile.merge_policy", "in": [...]}` or `{"field": ..., "not_in": [...]}`, or a list of
    them under `"any"` or `"all"`."""
    if not condition:
        return True
    if "any" in condition:
        return any(applies(part, project) for part in condition["any"])
    if "all" in condition:
        return all(applies(part, project) for part in condition["all"])
    value = lookup(project, condition["field"])
    if "in" in condition:
        return value in condition["in"]
    return value not in condition.get("not_in", [])


def values_from(project: dict[str, Any], extra: dict[str, str]) -> dict[str, str]:
    profile, caps = project.get("profile", {}), project.get("capabilities", {})
    gates, merge = profile.get("gates", {}), profile.get("merge", {})
    budget = caps.get("budget", {})
    values = {
        "PROJECT_NAME": project.get("project", {}).get("name", ""),
        "STATE": project.get("state", ""),
        "MERGE_POLICY": profile.get("merge_policy", ""),
        "TEST_CMD": gates.get("test_cmd", ""),
        "BUILD_CMD": gates.get("build_cmd", ""),
        "FORMAT_CMD": gates.get("format_cmd", ""),
        "MERGE_METHOD": merge.get("method", "merge"),
        "INTEGRATION_BRANCH": merge.get("integration_branch", "dev"),
        "PLAN_PROFILE": caps.get("plan_profile", ""),
        "CONCURRENCY": str(budget.get("concurrency", "")),
        "GUARD_PCT": str(budget.get("guard_pct", "")),
        "RESEARCH_TOOLS": caps.get("research", {}).get("tools", "WebSearch, WebFetch"),
        "DESIGN_TOOL": caps.get("design", {}).get("tool", "none"),
    }
    for role, entry in budget.get("roles", {}).items():
        values[f"MODEL:{role}"] = entry["model"]
        values[f"EFFORT:{role}"] = entry["effort"]
    values.update(extra)
    # After the command line on purpose: the sandbox allowlist comes from the profile only, so --set cannot widen it.
    values["ALLOWED_DOMAINS"] = json.dumps((profile.get("isolation") or {}).get("allowed_domains", []))
    # The project file is a person's file: a number or a null there must fill like text.
    return {key: "" if value is None else str(value) for key, value in values.items()}


def fill(text: str, values: dict[str, str], broken: set[str] | None = None) -> tuple[str, list[str]]:
    missing: list[str] = []

    def swap(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in values and values[key] != "":
            if broken is not None and re.search(r"[\r\n]", values[key]):
                broken.add(key)  # a line break in a value could add a line to agent frontmatter
            return values[key]
        missing.append(key)
        return match.group(0)

    return PLACEHOLDER.sub(swap, text), missing


def fill_tree(node: Any, values: dict[str, str], missing: list[str], broken: set[str] | None = None) -> Any:
    """Fill every string inside parsed JSON. Filling the JSON text would let a quote in a value break it."""
    whole = PLACEHOLDER.fullmatch(node) if isinstance(node, str) else None
    if whole and whole.group(1) in LISTS:
        return json.loads(values[whole.group(1)])  # a string that is only a list placeholder becomes the list
    if isinstance(node, str):
        text, absent = fill(node, values, broken)
        missing.extend(absent)
        return text
    if isinstance(node, list):
        return [fill_tree(item, values, missing, broken) for item in node]
    if isinstance(node, dict):
        return {key: fill_tree(value, values, missing, broken) for key, value in node.items()}
    return node


def merge_settings(settings: dict[str, Any], fragment: dict[str, Any]) -> dict[str, Any]:
    """Add what is missing and report it. Nothing a person wrote is changed or removed."""
    added: dict[str, Any] = {"permissions": {}, "hooks": {}, "env": {}, "set": {}}
    for kind, rules in fragment.get("permissions", {}).items():
        current = settings.setdefault("permissions", {}).setdefault(kind, [])
        for rule in rules:
            if rule not in current:
                current.append(rule)
                added["permissions"].setdefault(kind, []).append(rule)
    for event, groups in fragment.get("hooks", {}).items():
        current = settings.setdefault("hooks", {}).setdefault(event, [])
        for group in groups:
            if group not in current:
                current.append(group)
                added["hooks"].setdefault(event, []).append(group)
    for key, value in fragment.get("env", {}).items():
        if key not in settings.setdefault("env", {}):
            settings["env"][key] = value
            added["env"][key] = value
    for key, value in fragment.get("set", {}).items():
        # A top-level key such as statusLine. One the project already has is the project's: it stays.
        if key not in settings:
            settings[key] = value
            added["set"][key] = value
    if not settings.get("env"):
        settings.pop("env", None)
    return added


def held(others: list[dict[str, Any]], section: str, key: str, item: Any) -> bool:
    """True when another installed module's record lists this entry too."""
    for record in others:
        listed = record.get(section, {})
        if section in ("env", "set"):
            if key in listed and listed[key] == item:
                return True
        elif item in listed.get(key, []):
            return True
    return False


def shared_entries(fragment: dict[str, Any], others: list[dict[str, Any]]) -> dict[str, Any]:
    """The entries of this fragment that another module added first: this module needs them too."""
    shared: dict[str, Any] = {"permissions": {}, "hooks": {}, "env": {}, "set": {}}
    for section in ("permissions", "hooks"):
        for key, items in fragment.get(section, {}).items():
            kept = [item for item in items if held(others, section, key, item)]
            if kept:
                shared[section][key] = kept
    for section in ("env", "set"):
        shared[section] = {key: value for key, value in fragment.get(section, {}).items() if held(others, section, key, value)}
    return shared


def unmerge_settings(settings: dict[str, Any], added: dict[str, Any], others: list[dict[str, Any]] | None = None) -> None:
    others = others or []
    for kind, rules in added.get("permissions", {}).items():
        current = settings.get("permissions", {}).get(kind, [])
        settings.get("permissions", {})[kind] = [rule for rule in current if rule not in rules or held(others, "permissions", kind, rule)]
    for event, groups in added.get("hooks", {}).items():
        current = settings.get("hooks", {}).get(event, [])
        settings.get("hooks", {})[event] = [group for group in current if group not in groups or held(others, "hooks", event, group)]
    for key, value in added.get("env", {}).items():
        if settings.get("env", {}).get(key) == value and not held(others, "env", key, value):
            del settings["env"][key]
    for key, value in added.get("set", {}).items():
        if settings.get(key) == value and not held(others, "set", key, value):
            del settings[key]
    for section in ("permissions", "hooks"):
        for key in [key for key, value in settings.get(section, {}).items() if not value]:
            del settings[section][key]
    for section in ("permissions", "hooks", "env"):
        if section in settings and not settings[section]:
            del settings[section]


def settings_readable(dest: Path) -> bool:
    """A settings file that does not parse is a person's file with a typo, not an empty one: never overwrite it."""
    path = dest / SETTINGS
    if not path.exists():
        return True
    try:
        if isinstance(json.loads(path.read_text()), dict):
            return True
    except (OSError, ValueError):
        pass
    print(f"error: {SETTINGS} exists and is not a JSON object. Fix it first: nothing was changed.", file=sys.stderr)
    return False


def sandbox_available() -> bool:
    """Whether Claude Code's Bash sandbox can start here. macOS needs nothing extra. Linux needs the bubblewrap and
    socat packages: the binary name `bwrap` is inferred from the bubblewrap package, the Claude Code docs name only
    the packages. A test replaces this function."""
    if sys.platform == "darwin":
        return Path("/usr/bin/sandbox-exec").is_file()
    if sys.platform.startswith("linux"):
        return bool(shutil.which("bwrap") and shutil.which("socat"))
    return False


def sandbox_missing() -> str:
    """What the Bash sandbox lacks on this machine, for the one warning."""
    if sys.platform == "darwin":
        return "/usr/bin/sandbox-exec"
    if sys.platform.startswith("linux"):
        return " and ".join(name for name in ("bwrap", "socat") if not shutil.which(name)) or "bwrap and socat"
    return f"a sandbox backend for {sys.platform}"


def inside(dest: Path, relative: str) -> bool:
    """True when the path stays inside the project, symlinks resolved. A placeholder value must not walk out of it."""
    try:
        return (dest / relative).resolve().is_relative_to(dest.resolve())
    except OSError:
        return False


def studio_refresh(dest: Path, source: Path) -> tuple[str, str]:
    """What to do with the project's scripts/studio/studio.py: ("write", the release it matches), ("older", the release)
    for a copy from a release before 3.0.0, ("keep", "") for a copy that matches no release, or ("", "") when there is
    nothing to do: no copy (`init` writes it), or one that is already the bundle's."""
    target = dest / STUDIO_COPY
    if not target.is_file() or not inside(dest, STUDIO_COPY) or target.read_bytes() == source.read_bytes():
        return "", ""
    digest = sha(target)
    if digest in RELEASED_STUDIO:
        return "write", RELEASED_STUDIO[digest]
    return ("older", OLDER_STUDIO[digest]) if digest in OLDER_STUDIO else ("keep", "")


def install(dest: Path, module_dir: Path, extra: dict[str, str], *, force: bool = False, dry_run: bool = False) -> int:
    spec = read_json(module_dir / "module.json")
    if not spec:
        print(f"error: no module.json in {module_dir}", file=sys.stderr)
        return 2
    project = read_json(dest / PROJECT_FILE)
    if spec.get("settings") and not settings_readable(dest):
        return 2
    refusal = spec.get("requires")
    if refusal and not applies(refusal, project) and not force:
        print(f"error: module {spec['name']} is not for this project: {refusal.get('message', refusal)}", file=sys.stderr)
        return 2
    values = values_from(project, extra)
    manifest = read_json(dest / MANIFEST) or {"modules": {}}
    absent = [name for name in spec.get("needs", []) if name not in manifest["modules"]]
    if absent:
        print(f"error: module {spec['name']} builds on {', '.join(absent)}: install that first", file=sys.stderr)
        return 2
    record = manifest["modules"].setdefault(spec["name"], {"files": {}, "settings": {}})
    record["needs"] = spec.get("needs", [])
    plan: list[tuple[Path, str, bytes, bool]] = []
    unfilled: dict[str, list[str]] = {}
    skipped: list[str] = []
    broken: set[str] = set()
    for entry in spec.get("files", []):
        if not applies(entry.get("when"), project):
            continue
        # A destination can carry a placeholder too: one builder agent per lane.
        relative, missing = fill(entry["dst"], values, broken)
        if missing:
            unfilled[entry["dst"]] = sorted(set(missing))
            continue
        if not inside(dest, relative):
            print(f"error: {relative} is outside the project: a placeholder value must not contain a path", file=sys.stderr)
            return 2
        source, target = module_dir / entry["src"], dest / relative
        if not source.is_file():
            print(f"error: module {spec['name']} lists a missing file: {entry['src']}", file=sys.stderr)
            return 2
        data = source.read_bytes()
        if entry.get("fill", True):
            text, missing = fill(data.decode(), values, broken)
            if missing:
                unfilled[relative] = sorted(set(missing))
            data = text.encode()
        if target.exists():
            ours = record["files"].get(relative)
            if not (ours and sha(target) == ours):
                # A file this script did not write, or one edited since: it is the project's now.
                skipped.append(relative)
                continue
        plan.append((target, relative, data, bool(entry.get("exec"))))
    refresh, studio_source = ("", ""), module_dir
    if spec.get("studio_py"):
        studio_source = (module_dir / spec["studio_py"]).resolve()
        if not studio_source.is_file():
            print(f"error: module {spec['name']} lists a missing file: {spec['studio_py']}", file=sys.stderr)
            return 2
        refresh = studio_refresh(dest, studio_source)
    pieces: list[dict[str, Any]] = []
    for part in spec.get("settings", []):
        if applies(part.get("when"), project):
            absent: list[str] = []
            pieces.append(fill_tree(part["add"], values, absent, broken))
            if absent:
                unfilled[str(SETTINGS)] = sorted(set(unfilled.get(str(SETTINGS), []) + absent))
    wanted = lookup(project, "profile.isolation.sandbox")
    if wanted == "on" and any("sandbox" in piece.get("set", {}) for piece in pieces) and not sandbox_available():
        # Q-015 (D-002): event and prototype warn and go on. The settings still turn the sandbox on, with failIfUnavailable false.
        print(f"warning: the Bash sandbox cannot start on this machine: missing {sandbox_missing()}. macOS has it built in; Linux needs "
              "the bubblewrap and socat packages. The settings turn it on anyway and Bash runs unconfined until it can start; the "
              "secret deny rules still hold. Continuing.", file=sys.stderr)
    if (wanted == "required" and any("sandbox" in piece.get("set", {}) for piece in pieces)
            and not sandbox_available()):
        # Answers CV-10: with no sandbox, Bash runs unconfined and a deny rule does not stop a subprocess reading a key.
        print("error: this state requires the Bash sandbox and it cannot start on this machine. macOS has it built in "
              "(/usr/bin/sandbox-exec); Linux needs the bubblewrap and socat packages. Ask the builder to install them, "
              "then run this again. Nothing was written.", file=sys.stderr)
        return 2
    if broken:
        print(f"error: the value of {', '.join(sorted(broken))} has a line break: put it on one line, in the project file or with --set. Nothing was written.", file=sys.stderr)
        return 2
    if unfilled:
        for path, keys in unfilled.items():
            print(f"error: {path} has unfilled placeholders: {', '.join(keys)}", file=sys.stderr)
        print("Give them with --set KEY=VALUE, or set the value in the project file. Nothing was written.", file=sys.stderr)
        return 2
    def save_manifest() -> None:
        (dest / MANIFEST).parent.mkdir(parents=True, exist_ok=True)
        (dest / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")

    blocked: list[str] = []

    def refused() -> int:
        """A protected path is the host's decision. Write what is allowed, say what was not, and exit non-zero."""
        try:
            save_manifest()
        except OSError:
            pass
        print("The host or its sandbox protects these paths. Do not write them somewhere else: ask the builder to run this "
              "same command in their own terminal. What was written is on record, so a second run only adds the rest.", file=sys.stderr)
        return 2

    for target, relative, data, executable in plan:
        if dry_run:
            print(f"would write: {relative}")
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if executable:
                target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError as error:
            blocked.append(relative)
            print(f"error: cannot write {relative}: {error.strerror or error}", file=sys.stderr)
            continue
        record["files"][relative] = sha(target)
        print(f"wrote: {relative}")
    if refresh[0] == "write" and dry_run:
        print(f"would write: {STUDIO_COPY} (the released {refresh[1]} copy)")
    elif refresh[0] == "write":
        # Not put in the module's record: uninstall must never remove the copy every skill runs.
        try:
            (dest / STUDIO_COPY).write_bytes(studio_source.read_bytes())
        except OSError as error:
            blocked.append(STUDIO_COPY)
            print(f"error: cannot write {STUDIO_COPY}: {error.strerror or error}", file=sys.stderr)
        else:
            print(f"wrote: {STUDIO_COPY} (it was the released {refresh[1]} copy; scripts/studio/** is a sensitive path, "
                  "so this change lands as a pull request for the builder)")
    elif refresh[0]:
        why = (f"the released {refresh[1]} copy, older than 3.0.0; the install replaces only a 3.x copy"
               if refresh[0] == "older" else "edited: it matches no 3.x release")
        print(f"kept ({why}): {STUDIO_COPY}. To take the bundle's copy anyway, run cp {shlex.quote(str(studio_source))} "
              f"{STUDIO_COPY} from the project root; it lands as a pull request for the builder")
    for relative in skipped:
        print(f"kept (exists, not generated or edited since): {relative}")
    fragment: dict[str, Any] = {}
    for piece in pieces:
        for section in ("permissions", "hooks"):
            for key, items in piece.get(section, {}).items():
                fragment.setdefault(section, {}).setdefault(key, []).extend(items)
        for section in ("env", "set"):
            fragment.setdefault(section, {}).update(piece.get(section, {}))
    if fragment and not dry_run:
        settings_path = dest / SETTINGS
        settings = read_json(settings_path)
        previous = record.get("settings") or {"permissions": {}, "hooks": {}, "env": {}, "set": {}}
        for key, value in fragment.get("set", {}).items():
            # A key this module set and nobody changed since is still ours: a new value (a domain the builder added
            # to the allowlist) replaces it. One a person changed stays theirs.
            if key in previous.get("set", {}) and settings.get(key) == previous["set"][key] != value:
                del settings[key]
        for rule in RETIRED_ASK:  # an ask rule of an older release that would still ask for what no longer does (D-105)
            ours, theirs = previous.get("permissions", {}).get("ask", []), settings.get("permissions", {}).get("ask", [])
            if rule in ours:
                ours.remove(rule)
                if rule in theirs:
                    theirs.remove(rule)
        added = merge_settings(settings, fragment)
        shared = shared_entries(fragment, [entry.get("settings") or {} for other, entry in manifest["modules"].items() if other != spec["name"]])
        for section in ("permissions", "hooks"):
            for found in (added[section], shared[section]):
                for key, items in found.items():
                    have = previous.setdefault(section, {}).setdefault(key, [])
                    have.extend(item for item in items if item not in have)
        for section in ("env", "set"):
            previous.setdefault(section, {}).update(added[section])
            previous[section].update(shared[section])
        try:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            settings_path.write_text(json.dumps(settings, indent=2) + "\n")
        except OSError as error:
            blocked.append(str(SETTINGS))
            print(f"error: cannot write {SETTINGS}: {error.strerror or error}", file=sys.stderr)
        else:
            record["settings"] = previous
            count = sum(len(v) for s in ("permissions", "hooks") for v in added[s].values()) + len(added["env"]) + len(added["set"])
            print(f"settings: {count} entries added to {SETTINGS}")
            for key in fragment.get("set", {}):
                if key not in added["set"] and key not in previous.get("set", {}):
                    print(f"kept (the project already sets it): {key} in {SETTINGS}")
            worktree = settings.get("worktree")
            if "worktree" in fragment.get("set", {}) and not (isinstance(worktree, dict) and worktree.get("baseRef") == "head"):
                print(f'warning: add "baseRef": "head" under worktree in {SETTINGS}: without it an agent worktree starts from the '
                      "default branch, which is behind the integration branch")
    if blocked:
        return refused()
    if not dry_run:
        save_manifest()
    return 0


def uninstall(dest: Path, name: str) -> int:
    manifest = read_json(dest / MANIFEST)
    record = manifest.get("modules", {}).get(name)
    if record is None:
        print(f"nothing to uninstall: module {name} is not in {MANIFEST}")
        return 0
    dependents = [other for other, entry in manifest["modules"].items() if name in entry.get("needs", [])]
    if dependents:
        print(f"error: {', '.join(dependents)} build(s) on {name}: uninstall that first", file=sys.stderr)
        return 2
    if record.get("settings") and not settings_readable(dest):
        return 2
    for relative, digest in record["files"].items():
        target = dest / relative
        if not inside(dest, relative):
            print(f"kept (outside the project, not ours to remove): {relative}")
            continue
        if not target.is_file():
            continue
        if sha(target) == digest:
            target.unlink()
            print(f"removed: {relative}")
            parent = target.parent
            while parent != dest and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        else:
            print(f"kept (edited since it was generated): {relative}")
    if record.get("settings"):
        settings_path = dest / SETTINGS
        settings = read_json(settings_path)
        unmerge_settings(settings, record["settings"], [entry.get("settings") or {} for other, entry in manifest["modules"].items() if other != name])
        if settings:
            settings_path.write_text(json.dumps(settings, indent=2) + "\n")
        elif settings_path.is_file():
            settings_path.unlink()
            if not any(settings_path.parent.iterdir()):
                settings_path.parent.rmdir()
    del manifest["modules"][name]
    (dest / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=Path.cwd(), help="project root")
    parser.add_argument("--module", type=Path, action="append", default=[], help="module directory; repeatable")
    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a placeholder value")
    parser.add_argument("--force", action="store_true", help="install a module its `requires` rule refuses")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--uninstall", metavar="NAME", help="remove a module's unchanged files and its settings")
    args = parser.parse_args(argv)
    dest = args.dest.resolve()
    if args.uninstall:
        return uninstall(dest, args.uninstall)
    if not args.module:
        parser.error("give at least one --module, or --uninstall NAME")
    extra = dict(pair.split("=", 1) for pair in args.set if "=" in pair)
    for module_dir in args.module:
        code = install(dest, module_dir.resolve(), extra, force=args.force, dry_run=args.dry_run)
        if code:
            return code
    if not args.dry_run and (dest / "scripts/studio/land.py").is_file():  # D-097: a first number to compare later ones with
        said = subprocess.run([sys.executable, str(Path(__file__).with_name("studio.py")), "--dir", str(dest), "measure", "--once"],
                              capture_output=True, text=True).stdout.strip()
        if said:
            print(said)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
