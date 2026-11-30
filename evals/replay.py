#!/usr/bin/env python3
"""Event replay in trunk mode: 20 leaf slices land in a scratch repository, with a stand-in for gh.

No model call and no network. The lenses are played by fixed verdicts, recorded through verdict.py on
the commit each checkpoint reviews. What it asserts (spec P0-1, eval item 1):

- 0 pull requests: every leaf slice lands with `land.py commit`;
- 1 batch review per checkpoint, of the range since the last `checkpoint-N` tag;
- at most 3 questions per report, even with more waiting;
- promotion at each checkpoint: the checkpoint asks and leaves the default branch alone; the replay
  plays the builder and runs `land.py promote`, which moves the default branch to the new tag.

  run.py replay event        a checkpoint every 5 slices (every 3 hours at an event), with a smoke test set
  run.py replay prototype    a checkpoint every 10 slices (daily), with no smoke test set
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/review-loop/templates/scripts"
HOOKS = ROOT / "skills/review-loop/templates/hooks"
SLICES = 20
EVERY = {"event": 5, "prototype": 10}
WAITING = 4  # pull requests a person left labelled needs-human, more than a report may ask about

FAKE_GH = '''#!/usr/bin/env python3
import json, os, sys
home = os.environ["REPLAY_GH"]
args = sys.argv[1:]
with open(os.path.join(home, "calls.jsonl"), "a") as log:
    log.write(json.dumps(args) + "\\n")
if args[:2] == ["repo", "view"]:
    print(json.dumps({"defaultBranchRef": {"name": "main"}}))
elif args[:2] == ["pr", "list"] and "--label" in args:
    path = os.path.join(home, "waiting.json")
    print(open(path).read() if os.path.exists(path) else "[]")
elif args[:2] == ["pr", "list"]:
    print("[]")
elif args[:2] == ["pr", "create"]:
    print("https://example.test/pr/1")
'''


def sh(cwd: Path, *args: str, env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True, env=env)
    if check and done.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} failed: {done.stdout}{done.stderr}")
    return done


def setup(base: Path, state: str) -> tuple[Path, dict[str, str]]:
    sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
    import studio
    origin, repo, fake = base / "origin.git", base / "repo", base / "gh"
    (fake / "bin").mkdir(parents=True)
    gh = fake / "bin/gh"
    gh.write_text(FAKE_GH)
    gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
    env = {**os.environ, "PATH": f"{gh.parent}{os.pathsep}{os.environ['PATH']}", "REPLAY_GH": str(fake)}
    sh(base, "git", "init", "-q", "--bare", "-b", "main", str(origin))
    sh(base, "git", "clone", "-q", str(origin), str(repo))
    sh(repo, "git", "config", "user.email", "replay@example.test")
    sh(repo, "git", "config", "user.name", "Replay")
    doc = studio.new_project("Replay", state, "max")
    studio.set_value(doc, "profile.gates.test_cmd", "true")
    if state == "event":
        studio.set_value(doc, "profile.gates.smoke_cmd", "test -f app/hero.txt")
    studio.save(repo, doc)
    (repo / "scripts/studio").mkdir(parents=True)
    for name in ("land.py", "merge_policy.py", "verdict.py"):
        shutil.copy(SCRIPTS / name, repo / "scripts/studio" / name)
    (repo / ".claude/hooks/studio").mkdir(parents=True)
    for name in ("_common.py", "guard_secrets.py"):
        shutil.copy(HOOKS / name, repo / ".claude/hooks/studio" / name)
    (repo / "app").mkdir()
    (repo / "app/hero.txt").write_text("the hero flow\n")
    (repo / ".gitignore").write_text("__pycache__/\n")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-q", "-m", "base")
    sh(repo, "git", "push", "-q", "origin", "main")
    sh(repo, "git", "switch", "-q", "-c", "dev")
    sh(repo, "git", "push", "-q", "-u", "origin", "dev")
    return repo, env


def replay(state: str) -> int:
    failures: list[str] = []

    def check(ok: bool, what: str) -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup(Path(tmp), state)
        fake = Path(env["REPLAY_GH"])
        land = lambda *args: sh(repo, sys.executable, "scripts/studio/land.py", *args, env=env, check=False)  # noqa: E731
        verdict = lambda *args: sh(repo, sys.executable, "scripts/studio/verdict.py", *args, env=env)  # noqa: E731
        default_branch = lambda: sh(repo, "git", "ls-remote", "origin", "refs/heads/main").stdout.split()[0]  # noqa: E731
        reviews, checkpoints, landed = 0, 0, 0
        (repo / "Package.swift").write_text("// swift-tools-version: 5.9\n")
        refused = land("commit", "-m", "a sensitive change", "--", "Package.swift")
        check(refused.returncode == 11 and "pull request" in refused.stdout, "a sensitive path is refused and sent to a pull request")
        (repo / "Package.swift").unlink()
        for number in range(1, SLICES + 1):
            path = f"app/Views/Slice{number}View.swift" if number % 4 == 0 else f"app/slice{number}.txt"
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(f"slice {number}\n")
            landed += land("commit", "-m", f"slice {number}", "--", path).returncode == 0
            if number % EVERY[state]:
                continue
            checkpoints += 1
            if checkpoints == 2:
                (fake / "waiting.json").write_text(json.dumps([
                    {"number": n, "title": f"Sensitive change {n}", "url": f"https://example.test/pr/{n}"} for n in range(1, WAITING + 1)]))
            asked = land("checkpoint")
            lenses = re.search(r"by these lenses: (.+)\.", asked.stdout)
            reviews += asked.returncode == 12 and lenses is not None
            for lens in (lenses.group(1).split(", ") if lenses else []):
                findings = [{"severity": "medium", "summary": f"{lens} finding at checkpoint {checkpoints}"}] if lens == "correctness" else []
                with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
                    json.dump(findings, handle)
                verdict("record", "--lens", lens, "--verdict", "fail" if findings else "pass", "--confidence", "high", "--findings", handle.name)
                Path(handle.name).unlink()
            before = default_branch()
            report = land("checkpoint")
            reviews += "One batch review" in report.stdout
            tag = f"checkpoint-{checkpoints}"
            head = sh(repo, "git", "rev-parse", "HEAD").stdout.strip()
            questions = len(re.findall(r"^  \d+\. ", report.stdout, re.MULTILINE))
            print(f"--- {tag} report\n{report.stdout.strip()}")
            check(report.returncode == 0, f"{tag}: the checkpoint completes")
            check(sh(repo, "git", "rev-parse", "-q", "--verify", f"{tag}^{{commit}}", check=False).stdout.strip() == head, f"{tag}: tagged")
            check(default_branch() == before, f"{tag}: the checkpoint left the default branch where it was")
            check(f"1. Promote {tag} to main? Recommended: yes" in report.stdout, f"{tag}: the report asks to promote, and recommends it")
            check(questions <= 3, f"{tag}: {questions} question(s), at most 3")
            if checkpoints == 2:
                more = WAITING + 1 - 3  # the promotion question comes first
                check(questions == 3 and f"{more} more" in report.stdout, f"{tag}: {WAITING} waiting and the promotion, 3 asked, the rest named")
                (fake / "waiting.json").unlink()
            promoted = land("promote")  # the replay plays the builder, who answers yes
            check(promoted.returncode == 0 and default_branch() == head, f"{tag}: promoted by the builder, the default branch is at the tag")
            smoke_note = report.stdout.count("No smoke test is set")
            check(smoke_note == (0 if state == "event" else 1), f"{tag}: the missing smoke test is said {smoke_note} time(s)")
        calls = [json.loads(line) for line in (fake / "calls.jsonl").read_text().splitlines()]
        created = [call for call in calls if call[:2] == ["pr", "create"]]
        slices = (repo / ".product-studio/fix-slices.jsonl").read_text().splitlines()
        check(landed == SLICES, f"{landed} of {SLICES} leaf slices landed")
        check(not created, f"{len(created)} pull request(s) opened")
        check(checkpoints == SLICES // EVERY[state] and reviews == checkpoints, f"{reviews} batch review(s) for {checkpoints} checkpoint(s)")
        check(len(slices) == checkpoints, f"{len(slices)} fix slice(s), one per correctness finding")
    print(f"replay {state}: {'passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(replay(sys.argv[1] if len(sys.argv) > 1 else "event"))
