#!/usr/bin/env python3
"""The merge decision, as one pure function so that every rule has a test.

`decide(facts, profile)` returns `merge`, `stack`, `hold`, `wait` or `fix` with its reasons, and the class of the
change: `spine` or `leaf`.
It never talks to GitHub: `land.py` gathers the facts and acts on the answer.

Two kinds of reason exist. A floor reason stops every merge, a person's approval
included: a failing check, a draft, tests that never ran on this commit. A doubt is
what the policy is unsure about: size, sensitive paths, a missing or failing lens.
A person can waive a doubt. Nothing waives the floor.

Spine and leaf (spec P0-2). A spine change is large-radius and hard to undo (a schema, a migration, a cache key,
the auth model): it is a doubt under every policy, so it always waits for a person, with one finding per message and
the lens verdicts as advice. A leaf doubt, a failed lens or an open finding and nothing else, goes to the fixer when
`review.leaf_doubt` is `verifier_fixer`: the decision is `fix`, never `stack`. Every other doubt on a leaf (the policy
source, the gate files, the file list, the base, a sensitive path, the size, the confidence, a missing lens) still
stacks: those guard the decision itself. Answers: a leaf finding that reaches the human moves the review queue to them
(glendonize L.8, L.16; the v2 eval stacked 9 of 9 pull requests).

`trunk_gate` is the policy of trunk mode: a leaf slice lands with `land.py commit` and no pull
request, so a pull request that exists carries a sensitive path, and it is decided as under
`stack_on_doubt`.
"""
from __future__ import annotations

import json
import re
import sys
from typing import Any

POLICIES = ("never", "ask", "auto_on_approve", "auto_on_gates", "stack_on_doubt", "trunk_gate")
STACKING = ("stack_on_doubt", "trunk_gate")  # a doubt parks the pull request for a person and the session moves on
BLOCKING_SEVERITIES = ("medium", "high", "critical")
NEEDS_HUMAN, HUMAN_APPROVED = "needs-human", "human-approved"
CLASSES = ("spine", "leaf")


def glob_match(path: str, pattern: str) -> bool:
    regex = re.escape(pattern).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
    return re.fullmatch(regex, path, re.IGNORECASE) is not None


def matching(paths: list[str], patterns: list[str]) -> list[str]:
    return sorted(path for path in paths if any(glob_match(path, pattern) for pattern in patterns))


def current_verdicts(facts: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """One verdict per lens, and only those earned on this exact commit."""
    return {item["lens"]: item for item in facts.get("verdicts", []) if item.get("sha") == facts.get("head")}


def required_lenses(profile: dict[str, Any], files: list[str]) -> list[str]:
    """The profile's lenses; taste only when a file is UI."""
    ui_files = matching(files, profile.get("merge", {}).get("ui_paths", []))
    return [lens for lens in profile.get("review", {}).get("lenses", []) if lens != "taste" or ui_files]


def classify(facts: dict[str, Any], profile: dict[str, Any]) -> tuple[str, list[str]]:
    """`spine` or `leaf`, with the reasons for spine. From the file list: the profile's spine paths and the team's."""
    patterns = list(profile.get("merge", {}).get("spine_paths", [])) + list(facts.get("spine_paths", []))
    touched = matching(list(facts.get("files", [])), patterns)
    if not touched:
        return "leaf", []
    return "spine", [f"spine paths touched: {', '.join(touched[:5])}" + (" and more" if len(touched) > 5 else "")]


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


def decide(facts: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    policy = profile.get("merge_policy", "never")
    merge = profile.get("merge", {})
    review = profile.get("review", {})
    change, spine_why = classify(facts, profile)
    labels = set(facts.get("labels", []))
    files = list(facts.get("files", []))
    verdicts = current_verdicts(facts)
    ui_files = matching(files, merge.get("ui_paths", []))
    required = required_lenses(profile, files)

    floor: list[str] = []
    if facts.get("draft"):
        floor.append("the pull request is a draft")
    checks = facts.get("checks", "none")
    if checks == "failing":
        floor.append("a check is failing")
    elif checks == "none" and not facts.get("local_verify"):
        floor.append("no CI check exists and the tests did not pass on this exact commit")

    doubt: list[str] = []
    if not required:
        doubt.append("the profile requires no review lens, so nothing would review this change")
    if not facts.get("policy_from_base", True):
        doubt.append("the base branch has no .product-studio/project.json, so the policy comes from this checkout, which the agent can edit")
    if not facts.get("gates_intact", True):
        doubt.append("the gate files in this checkout differ from the base branch")
    if facts.get("files_missing", 0):
        doubt.append(f"the file list is incomplete: {facts['files_missing']} changed file(s) are not listed, so a sensitive path could hide")
    missing = [lens for lens in required if lens not in verdicts]
    failed = [lens for lens in required if verdicts.get(lens, {}).get("verdict") == "fail"]
    findings = [(lens, item) for lens, verdict in verdicts.items() for item in verdict.get("findings", [])
                if item.get("severity") in BLOCKING_SEVERITIES]
    if missing:
        doubt.append(f"no verdict on this commit from: {', '.join(missing)}")
    lens_doubt: list[str] = []  # what a fixer can answer; every other doubt guards the decision itself
    if failed:
        lens_doubt.append(f"lens did not pass: {', '.join(failed)}")
    if findings:
        lens_doubt.append(f"{len(findings)} open finding(s) of medium severity or higher")
    doubt += lens_doubt
    if change == "spine":
        doubt.append(f"a spine change, large-radius and hard to undo ({'; '.join(spine_why)}): a person rules on it")
    if policy != "auto_on_approve":
        # auto_on_approve trusts the review alone; the two gated policies add these limits.
        size = int(facts.get("additions", 0)) + int(facts.get("deletions", 0))
        limit = int(merge.get("max_diff_lines", 400))
        if size > limit:
            doubt.append(f"the diff is {size} lines, over the limit of {limit}")
        sensitive = matching(files, merge.get("sensitive_paths", []))
        if sensitive:
            doubt.append(f"sensitive paths touched: {', '.join(sensitive[:5])}" + (" and more" if len(sensitive) > 5 else ""))
        confident = [lens for lens, verdict in verdicts.items()
                     if verdict.get("verdict") == "pass" and verdict.get("confidence") == "high"]
        needed = int(merge.get("min_high_confidence", 2))
        if len(confident) < needed:
            doubt.append(f"{len(confident)} lens(es) report high confidence, {needed} needed")
        base = facts.get("base_kind", "integration")
        if base == "default" and not merge.get("auto_to_default", False):
            doubt.append("its base is the default branch, which moves only when a person approves")
        elif base == "stacked":
            doubt.append("its base is another open pull request, so it lands with that one")
        elif base == "other":
            doubt.append("its base is neither the integration branch nor the default branch")

    def answer(decision: str, reasons: list[str]) -> dict[str, Any]:
        # Copies: a caller that adds a note to the reasons must not change the floor or the doubts.
        return {"decision": decision, "policy": policy, "reasons": list(reasons), "ui": bool(ui_files),
                "class": change, "messages": spine_messages(facts) if change == "spine" else [],
                "floor": list(floor), "doubt": list(doubt)}

    if policy not in POLICIES:
        return answer("hold", [f"unknown merge_policy: {policy}"])
    if policy == "never":
        return answer("hold", ["merge_policy is never: merging is a person's call"])
    if checks == "pending" and not floor:
        return answer("wait", ["checks are still running"])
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
    if policy == "ask":
        # Asking is this script's job, not a permission setting's: nothing lands without a person's go.
        return answer("hold", (doubt or ["every condition holds"]) + ["merge_policy is ask: it lands when a person says so"])
    if not doubt:
        return answer("merge", ["every condition holds"])
    if policy in STACKING and change == "leaf" and review.get("leaf_doubt") == "verifier_fixer" and set(doubt) <= set(lens_doubt):
        used, limit = int(facts.get("fix_rounds", 0)), int(review.get("fixer_rounds", 2))
        if used >= limit:
            return answer("hold", doubt + [f"the fixer used {used} of {limit} round(s) and the leaf doubt remains: "
                                           "park it as a Q- (an open question that blocks only this branch) or as a fix slice"])
        return answer("fix", doubt + [f"a leaf doubt goes to the verifier, then the fixer, never to the stack: "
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
