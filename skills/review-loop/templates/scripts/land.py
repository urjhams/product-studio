#!/usr/bin/env python3
"""The one way a pull request merges.

  land.py auto <pr>            ask the merge policy; merge, stack, hold or wait
  land.py approved <pr>...     a person approved these in the conversation; bottom-up
  land.py status <pr>          print the decision, change nothing
  land.py summary              the pull requests waiting for a person, as one message
  land.py promote              open the pull request that brings the integration branch into the
                               default branch; a person approves it, then `approved` lands it

`auto` is the command the project pre-approves. `approved` is deliberately not
pre-approved: the permission prompt it raises is the person's approval. Neither
merges past the floor in merge_policy.py.

Exit codes: 0 merged or reported, 10 stacked, 11 held, 12 waiting, 2 error.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty
sys.path.insert(0, str(Path(__file__).resolve().parent))
import merge_policy  # noqa: E402

GATE_PATHS = ("scripts/studio", ".claude/hooks/studio", ".claude/settings.json", ".product-studio/project.json")
PROJECT_FILE = ".product-studio/project.json"
FAILING = {"FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
BLOCK_START, BLOCK_END = "<!-- studio:stack:start -->", "<!-- studio:stack:end -->"
EXIT = {"merge": 0, "stack": 10, "hold": 11, "wait": 12}


def run(*args: str, check: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(list(args), capture_output=True, text=True, cwd=cwd)
    if check and done.returncode != 0:
        raise SystemExit(f"error: {' '.join(args[:4])} failed: {done.stderr.strip() or done.stdout.strip()}")
    return done


def git(*args: str, check: bool = True) -> str:
    return run("git", *args, check=check).stdout.strip()


def gh_json(*args: str) -> Any:
    return json.loads(run("gh", *args).stdout or "null")


def root() -> Path:
    return Path(git("rev-parse", "--show-toplevel"))


def load_project() -> dict[str, Any]:
    try:
        return json.loads((root() / PROJECT_FILE).read_text())
    except (OSError, json.JSONDecodeError):
        raise SystemExit("error: no readable .product-studio/project.json: the merge policy has nothing to read")


def base_project(base: str) -> dict[str, Any] | None:
    """The policy a decision uses: the base branch's copy, which this branch's agent cannot edit."""
    shown = run("git", "show", f"origin/{base}:{PROJECT_FILE}", check=False)
    if shown.returncode != 0:
        return None
    try:
        return json.loads(shown.stdout)
    except json.JSONDecodeError:
        raise SystemExit(f"error: {PROJECT_FILE} on {base} is not valid JSON: fix it on {base}, the merge policy is read from there")


def store() -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio"


def stacked_head(number: Any) -> str | None:
    """The commit this pull request was stacked at, from the store verdict.py also uses."""
    try:
        return json.loads((store() / "stacked" / f"{number}.json").read_text()).get("head")
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def changed_files(info: dict[str, Any], base: str) -> tuple[list[str], int]:
    """GitHub lists at most 100 files and only the new path of a rename, so ask git too and count what is missing."""
    paths = {item["path"] for item in info.get("files", [])}
    head = info["headRefOid"]
    git("fetch", "--quiet", "origin", info["headRefName"], check=False)
    if run("git", "cat-file", "-e", f"{head}^{{commit}}", check=False).returncode == 0:
        diff = run("git", "diff", "--name-only", "-z", "--no-renames", f"origin/{base}...{head}", "--", check=False)
        if diff.returncode == 0:
            paths |= {path for path in diff.stdout.split("\0") if path}
    return sorted(paths), max(0, int(info.get("changedFiles") or 0) - len(paths))


def checks_state(rollup: list[dict[str, Any]]) -> str:
    if not rollup:
        return "none"
    results = [(item.get("conclusion") or item.get("state") or "").upper() for item in rollup]
    statuses = [(item.get("status") or "").upper() for item in rollup]
    if any(result in FAILING for result in results):
        return "failing"
    if any(result in ("", "PENDING", "EXPECTED") or status in ("IN_PROGRESS", "QUEUED", "PENDING", "WAITING") for result, status in zip(results, statuses)):
        return "pending"
    return "green"


def local_verify(head: str, gates: dict[str, Any]) -> tuple[bool, str]:
    """With no CI, the tests run here, on the exact commit, before anything merges."""
    if git("rev-parse", "HEAD") != head:
        return False, "check out the pull request head to test it: this checkout is on another commit"
    dirty = [line.split(maxsplit=1)[-1] for line in git("status", "--porcelain", "--untracked-files=no").splitlines() if line.strip()]
    if dirty:
        return False, ("tracked files have uncommitted changes, so the tests would not test the commit: "
                       + ", ".join(dirty[:5]) + (" and more" if len(dirty) > 5 else "") + ". Commit or restore them.")
    if not gates.get("test_cmd"):
        return False, "no test command is set (studio.py set profile.gates.test_cmd=...)"
    for command in (gates.get("build_cmd"), gates.get("test_cmd")):
        if command:
            done = subprocess.run(command, shell=True, capture_output=True, text=True, cwd=root())
            if done.returncode != 0:
                tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-15:])
                return False, f"`{command}` failed:\n{tail}"
    return True, ""


def base_kind(base: str, merge: dict[str, Any]) -> str:
    """Where this pull request lands: the integration branch, the default branch, or a stack."""
    default = (gh_json("repo", "view", "--json", "defaultBranchRef") or {}).get("defaultBranchRef", {}).get("name", "main")
    if base == default:
        return "default"
    if base == merge.get("integration_branch", "dev"):
        return "integration"
    below = gh_json("pr", "list", "--head", base, "--state", "open", "--json", "number")
    return "stacked" if below else "other"


def gather(pr: str, local: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], list[str], dict[str, Any]]:
    info = gh_json("pr", "view", pr, "--json",
                   "number,title,url,body,state,headRefOid,headRefName,baseRefName,isDraft,labels,files,changedFiles,additions,deletions,statusCheckRollup")
    if info.get("state") != "OPEN":
        raise SystemExit(f"error: pull request {pr} is {str(info.get('state')).lower()}, not open")
    head, base = info["headRefOid"], info["baseRefName"]
    git("fetch", "--quiet", "origin", base, check=False)
    project = base_project(base)
    profile = (project or local)["profile"]
    files, files_missing = changed_files(info, base)
    notes: list[str] = []
    facts: dict[str, Any] = {
        "pr": info["number"], "head": head, "draft": info.get("isDraft", False),
        "labels": [label["name"] for label in info.get("labels", [])],
        "files": files, "files_missing": files_missing, "policy_from_base": project is not None,
        "stacked_head": stacked_head(info["number"]),
        "additions": info.get("additions", 0), "deletions": info.get("deletions", 0),
        "checks": checks_state(info.get("statusCheckRollup") or []),
        "base_kind": base_kind(base, profile.get("merge", {})),
    }
    if facts["checks"] == "none":
        facts["local_verify"], note = local_verify(head, profile.get("gates", {}))
        if note:
            notes.append(note)
    folder = store() / "verdicts" / head
    facts["verdicts"] = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    facts["gates_intact"] = run("git", "diff", "--quiet", f"origin/{base}", "--", *GATE_PATHS, check=False).returncode == 0
    return info, facts, notes, project or local


def stack_block(info: dict[str, Any], facts: dict[str, Any], result: dict[str, Any], gates: dict[str, Any]) -> str:
    lines = [BLOCK_START, "### Waiting for a person", "", "**Why this was not merged automatically**"]
    lines += [f"- {reason}" for reason in result["reasons"]]
    if result["ui"]:
        taste = merge_policy.current_verdicts(facts).get("taste")
        gaps = [f"- {item['summary']}" for item in (taste or {}).get("findings", [])]
        lines += ["", "**Gap against the taste board**"] + (gaps or ["- no taste verdict on this commit"])
    lines += ["", "**Check it out and run it**", "```sh", f"gh pr checkout {info['number']}"]
    lines += [command for command in (gates.get("build_cmd"), gates.get("test_cmd")) if command]
    lines += ["```", "", "To land it after review: tell the agent it is approved, or add the label `human-approved` "
              "(the label counts only while the head is still this commit).", BLOCK_END]
    return "\n".join(lines)


def stack(info: dict[str, Any], facts: dict[str, Any], result: dict[str, Any], gates: dict[str, Any], integration: str) -> None:
    number = str(info["number"])
    run("gh", "label", "create", merge_policy.NEEDS_HUMAN, "--color", "B60205",
        "--description", "Waits for a person: the merge policy would not land it", "--force", check=False)
    body = info.get("body") or ""
    if BLOCK_START in body and BLOCK_END in body:
        body = body.split(BLOCK_START)[0].rstrip() + body.split(BLOCK_END, 1)[1]
    body = body.rstrip() + "\n\n" + stack_block(info, facts, result, gates) + "\n"
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as handle:
        handle.write(body)
    run("gh", "pr", "edit", number, "--add-label", merge_policy.NEEDS_HUMAN, "--body-file", handle.name)
    Path(handle.name).unlink(missing_ok=True)
    record = store() / "stacked" / f"{number}.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"pr": info["number"], "head": info["headRefOid"]}) + "\n")
    print(f"stacked #{number}: labelled {merge_policy.NEEDS_HUMAN}")
    print(f"next task: branch from {integration} if it is independent, or from {info['headRefName']} "
          f"with --base {info['headRefName']} if it builds on this one")


def retarget(dependents: list[dict[str, Any]], base: str) -> bool:
    """Move each pull request above this one onto the merged base; True when every one moved."""
    moved = True
    for item in dependents:
        done = run("gh", "pr", "edit", str(item["number"]), "--base", base, check=False)
        if done.returncode == 0:
            print(f"retargeted #{item['number']} to {base}")
        else:
            moved = False
            print(f"error: could not retarget #{item['number']} to {base}: {(done.stderr or done.stdout).strip()}. "
                  f"Run: gh pr edit {item['number']} --base {base}")
    return moved


def merge(info: dict[str, Any], rules: dict[str, Any]) -> None:
    number, method, branch, base = str(info["number"]), rules.get("method", "merge"), info["headRefName"], info["baseRefName"]
    dependents = gh_json("pr", "list", "--base", branch, "--state", "open", "--json", "number")
    # Deleting a branch closes the pull requests based on it, so the branch goes only after they moved.
    run("gh", "pr", "merge", number, f"--{method}", "--match-head-commit", info["headRefOid"])
    print(f"merged #{number} ({method})")
    moved = retarget(dependents, base)
    shared = set(rules.get("protected_branches", [])) | {rules.get("integration_branch", "dev")}
    if branch in shared:
        return  # a shared branch outlives its promotion
    if not moved:
        print(f"kept branch {branch}: a pull request based on it was not retargeted, and deleting it would close that one. "
              f"Retarget it, then run: git push origin --delete {branch}")
        return
    done = run("git", "push", "origin", "--delete", branch, check=False)
    if done.returncode == 0:
        print(f"deleted branch {branch}")
    else:
        print(f"could not delete branch {branch}: {done.stderr.strip()}. The merge is done: delete it by hand with: git push origin --delete {branch}")


def act(pr: str, project: dict[str, Any], *, approved: bool, dry_run: bool) -> int:
    info, facts, notes, project = gather(pr, project)
    if approved:
        facts["approved_by_person"] = True
    result = merge_policy.decide(facts, project["profile"])
    result["reasons"] += notes
    print(json.dumps({"pr": info["number"], "head": info["headRefOid"][:12], **result}, indent=2))
    if dry_run:
        return 0
    gates = project["profile"].get("gates", {})
    if result["decision"] == "merge":
        merge(info, project["profile"].get("merge", {}))
    elif result["decision"] == "stack":
        stack(info, facts, result, gates, project["profile"].get("merge", {}).get("integration_branch", "dev"))
    return EXIT[result["decision"]]


def branches(project: dict[str, Any]) -> tuple[str, str]:
    default = (gh_json("repo", "view", "--json", "defaultBranchRef") or {}).get("defaultBranchRef", {}).get("name", "main")
    return default, project["profile"].get("merge", {}).get("integration_branch", "dev")


def behind(default: str, integration: str) -> int:
    """Commits the integration branch holds that the default branch does not."""
    git("fetch", "--quiet", "origin", default, integration, check=False)
    count = git("rev-list", "--count", f"origin/{default}..origin/{integration}", check=False)
    return int(count) if count.isdigit() else 0


def promote(project: dict[str, Any]) -> int:
    default, integration = branches(project)
    count = behind(default, integration)
    if not count:
        print(f"{default} has everything {integration} has: nothing to promote.")
        return 0
    found = gh_json("pr", "list", "--base", default, "--head", integration, "--state", "open", "--json", "number,url")
    if found:
        number, url = found[0]["number"], found[0]["url"]
    else:
        body = (f"Promotes `{integration}` into `{default}`: {count} commit(s), each already landed through the merge policy.\n\n"
                "The default branch moves only when a person approves.")
        url = run("gh", "pr", "create", "--base", default, "--head", integration,
                  "--title", f"Promote {integration} to {default}", "--body", body).stdout.strip()
        number = url.rstrip("/").rsplit("/", 1)[-1]
    print(f"{default} is {count} commit(s) behind {integration}. Pull request #{number} promotes it: {url}")
    print(f"It lands when a person approves: scripts/studio/land.py approved {number}")
    return 0


def summary(project: dict[str, Any]) -> int:
    waiting = gh_json("pr", "list", "--label", merge_policy.NEEDS_HUMAN, "--state", "open",
                      "--json", "number,title,url,headRefName,baseRefName")
    default, integration = branches(project)
    count = behind(default, integration)
    if count:
        print(f"{default} is {count} commit(s) behind {integration}: run scripts/studio/land.py promote "
              "before a submission or a release.")
    if not waiting:
        print("Nothing is waiting for a person.")
        return 0
    bases = {item["baseRefName"] for item in waiting}
    tails = [item for item in waiting if item["headRefName"] not in bases]
    gates = project["profile"].get("gates", {})
    print(f"{len(waiting)} pull request(s) wait for you.")
    for item in sorted(waiting, key=lambda entry: entry["number"]):
        print(f"- #{item['number']} {item['title']} ({item['baseRefName']} <- {item['headRefName']}) {item['url']}")
    for tail in tails:
        commands = [f"gh pr checkout {tail['number']}"] + [c for c in (gates.get("build_cmd"), gates.get("test_cmd")) if c]
        print(f"Check out the tail and run it: {' && '.join(commands)}")
    print("Each pull request says why it was not merged. Approve in the conversation, or add the label human-approved.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("auto", "approved", "status", "summary", "promote"))
    parser.add_argument("prs", nargs="*")
    args = parser.parse_args()
    project = load_project()
    if args.command == "summary":
        return summary(project)
    if args.command == "promote":
        return promote(project)
    if not args.prs or (args.command != "approved" and len(args.prs) != 1):
        parser.error(f"{args.command} needs a pull request number")
    code = 0
    for pr in args.prs:
        code = act(pr, project, approved=args.command == "approved", dry_run=args.command == "status")
        if code:
            break
    return code


if __name__ == "__main__":
    raise SystemExit(main())
