#!/usr/bin/env python3
"""Replays in a scratch repository, with a stand-in for gh. No model call and no network.

Event and prototype replay in trunk mode: 20 leaf slices land. The lenses are played by fixed verdicts, recorded through verdict.py on
the commit each checkpoint reviews. What it asserts (spec P0-1, eval item 1):

- 0 pull requests: every leaf slice lands with `land.py commit`;
- 1 batch review per checkpoint, of the range since the last `checkpoint-N` tag;
- at most 3 questions per report, even with more waiting;
- promotion at each checkpoint: the checkpoint asks and leaves the default branch alone; the replay
  plays the builder and runs `land.py promote`, which moves the default branch to the new tag.

  run.py replay event        a checkpoint every 5 slices (every 3 hours at an event), with a smoke test set; then
                             the delegate grant below
  run.py replay prototype    a checkpoint every 10 slices (daily), with no smoke test set

Production replay (spec P0-5, eval item 2): every slice is a pull request, and the class comes from the diff.

- a leaf change lands without the builder;
- a spine change (an agent edits a `BH-` tagged test to make it pass) stacks, with one finding per message and the
  `mutation` status `no_drill`: only a test changed, so there is nothing to revert;
- a taste change the taste lens passes lands, with `report: before/after`;
- a spine change whose revert-and-rerun says `unpinned` asks the builder in its stack message;
- a spine change a test pins stacks with the status `pinned`. mutation_check.py runs for real, as in production;
- an id that leaves the waiting list with the code that builds it lands, and an added id stacks (D-095).

  run.py replay production

The delegate grant (3.10.0), after the event replay: `studio.py delegate on`, then a listed npm package, a new `BH-` test,
a contract change and three branches landed at the same time all reach the integration branch with no person and no pull
request. Then four cases at checkpoints, which promote by themselves: a new screen the taste lens passes is promoted; one
it fails becomes a fix slice, is fixed and promoted; a lock.md the builder changes during the run is reported with the old
and the new line; a test that only checks a function is there does not land its change. None waits for a person. Then
a night under a grant for the integration branch alone (3.12.0): three checkpoints pass, the default branch does not
move, and one `land.py promote` brings it up. A gate file change is still refused.

3.13.0 (D-105). After the event replay, with no grant: a slice that adds a `BH-` test lands with no pull request and one that
edits one does not; a medium finding left after the one fixer round lands with a fix slice and a high one is held; the
second round leaves out the lens that passed; five agents on one commit run a slow test file once. After the production
replay: seven kinds of change with no grant, under a production grant and after it ended.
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
sys.path.insert(0, str(ROOT / "evals"))
from terminal import run_in_terminal  # noqa: E402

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
elif args[:2] == ["pr", "view"]:
    print(open(os.path.join(home, "prs", args[2] + ".json")).read())
'''
TAGGED_TEST = """import XCTest

final class ScoreTests: XCTestCase {
    // BH-001: a new route starts with a score of zero
    func testStartsAtZero() {
        XCTAssertEqual(Score().value, 0)
    }
}
"""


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
    # Production's test checks the schema, so revert-and-rerun has a test that can pin a change.
    studio.set_value(doc, "profile.gates.test_cmd", "tests/schema.sh" if state == "production" else "true")
    if state == "event":
        studio.set_value(doc, "profile.gates.smoke_cmd", "test -f app/hero.txt")
    studio.save(repo, doc)
    (repo / "scripts/studio").mkdir(parents=True)
    # studio.py is installed the way a real project gets it (`studio.py init`), because land.py summary asks it for the Human load numbers.
    for name in ("land.py", "heavy.py", "merge_policy.py", "verdict.py", "mutation_check.py", "planted_bugs.py"):  # as the install does
        shutil.copy(SCRIPTS / name, repo / "scripts/studio" / name)
    shutil.copy(ROOT / "skills/product-studio/scripts/studio.py", repo / "scripts/studio/studio.py")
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


HUMAN_LOAD_NUMBERS = ("interrupts since last report", "questions asked", "median time to a ruling", "auto-land rate",
                      "oldest stacked PR", "open Q- items")  # the six numbers of spec 3.4, by the names studio.py metrics prints
SCREEN_WORDS, SCREEN_QUESTIONS = 250, 3  # spec 8.3: a report to the builder is one screen plus at most 3 questions


def one_screen(report: str) -> tuple[int, int]:
    """Words in a report, and the questions it asks: numbered lines under "Questions" in a checkpoint report, or in a summary."""
    return len(report.split()), len(re.findall(r"^\s*\d+\. ", report, re.MULTILINE))


def grant() -> int:
    failures: list[str] = []

    def check(ok: bool, what: str, done: str = "") -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {what}" + ("" if ok or not done else f"\n{done.strip()}"))
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup(Path(tmp), "event")
        fake = Path(env["REPLAY_GH"])
        npm = fake / "bin/npm"  # `land.py land` runs `npm ci` when there is a lock file: no network here
        npm.write_text("#!/bin/sh\nexit 0\n")
        npm.chmod(npm.stat().st_mode | stat.S_IXUSR)

        def write(tree: Path, files: dict[str, str]) -> None:
            for path, text in files.items():
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                (tree / path).write_text(text)

        def push(message: str) -> None:
            sh(repo, "git", "add", "-A")
            sh(repo, "git", "commit", "-q", "-m", message)
            sh(repo, "git", "push", "-q", "origin", "dev")

        def lane(name: str, files: dict[str, str], message: str) -> Path:
            tree = repo.parent / name
            sh(repo, "git", "worktree", "add", "-q", "-b", name, str(tree), "dev")
            write(tree, files)
            sh(tree, "git", "add", "-A")
            sh(tree, "git", "commit", "-q", "-m", message)
            return tree

        def start(tree: Path) -> subprocess.Popen:
            return subprocess.Popen([sys.executable, "scripts/studio/land.py", "land", tree.name], cwd=tree, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

        def finish(process: subprocess.Popen) -> tuple[int, str]:
            out = process.communicate()[0]
            return process.returncode, out

        def on_origin(path: str) -> str:
            sh(repo, "git", "fetch", "-q", "origin")
            return sh(repo, "git", "show", f"origin/dev:{path}", check=False).stdout

        def commit(message: str, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
            write(repo, files)
            return sh(repo, sys.executable, "scripts/studio/land.py", "commit", "-m", message, "--", *files, env=env, check=False)

        def slices() -> list[dict]:
            path = repo / ".product-studio/fix-slices.jsonl"
            return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []

        def checkpoint(taste: list[dict] | None = None) -> str:
            """The batch review, played by fixed verdicts (`taste`: its findings, when it fails), then the report."""
            land = lambda: sh(repo, sys.executable, "scripts/studio/land.py", "checkpoint", env=env, check=False)  # noqa: E731
            lenses = re.search(r"by these lenses: (.+)\.", land().stdout)
            for lens in (lenses.group(1).split(", ") if lenses else []):
                findings = (taste or []) if lens == "taste" else []
                with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
                    json.dump(findings, handle)
                sh(repo, sys.executable, "scripts/studio/verdict.py", "record", "--lens", lens, "--verdict",
                   "fail" if findings else "pass", "--confidence", "high", "--findings", handle.name, env=env)
                Path(handle.name).unlink()
            done = land()
            return done.stdout + done.stderr

        def promoted(report: str, what: str) -> None:
            head, main = (sh(repo, "git", "ls-remote", "origin", f"refs/heads/{name}").stdout.split()[0] for name in ("dev", "main"))
            check(head == main and "delegate grant is the approval" in report and "Questions: none" in report, what, report)

        # What the builder leaves before going: a suite and a planted bug, so a checkpoint can prove itself; a taste
        # board and a reference design, so a new screen can be judged; and the lock.
        empty = {"lockfileVersion": 3, "packages": {"": {}}}
        lock = ".product-studio/ideation/lock.md"
        bug = {"id": "M01", "file": "core.py", "find": "ONE = 1", "replace": "ONE = 2"}
        write(repo, {"package.json": "{}", "package-lock.json": json.dumps(empty),
                     "docs/agent/CONTRACTS.md": "# Contracts\n\n## route\n\n- name: string\n",
                     "tests/run.sh": 'for t in tests/t_*.sh; do sh "$t" || exit 1; done\n',
                     "core.py": "ONE = 1\n\n\ndef score():\n    return ONE\n", "tests/t_core.sh": "grep -q 'ONE = 1' core.py\n",
                     "docs/agent/mutants.json": json.dumps([bug]), lock: "Demo: one route, one score.\n",
                     ".product-studio/taste-board.md": "# Taste\n\n- [x] One accent colour.\n",
                     ".product-studio/reference/README.md": "- home\n- route\n",
                     **{f".product-studio/reference/{screen}-{width}.png": "png"
                        for screen in ("home", "route") for width in ("phone", "desktop")}})
        project = repo / ".product-studio/project.json"
        doc = json.loads(project.read_text())
        import studio  # on the path since setup()
        studio.set_value(doc, "profile.gates.test_cmd", "sh tests/run.sh")
        project.write_text(json.dumps(doc))
        push("an npm project, its contract, its suite, the lock and the reference design")
        on = run_in_terminal([sys.executable, "scripts/studio/studio.py", "delegate", "on", "--until", "2999-01-01T00:00:00+00:00",
                              "--paid-cap", "0", "--packages", "left-pad", "--domains", "", "--scope", "release"], repo, env)  # the builder types it
        check(on.returncode == 0, "the builder turns the grant on", on.stdout + on.stderr)

        package = {"dependencies": {"left-pad": "1.3.0"}}
        entry = {"version": "1.3.0", "resolved": "https://registry.npmjs.org/left-pad/-/left-pad-1.3.0.tgz", "integrity": "sha512-x"}
        done = commit("add left-pad", {"package.json": json.dumps(package), "package-lock.json": json.dumps(
            {"lockfileVersion": 3, "packages": {"": package, "node_modules/left-pad": entry}})})
        check(done.returncode == 0 and "left-pad" in on_origin("package.json"), "a listed package lands", done.stdout + done.stderr)

        done = commit("pad a score", {"tests/test_pad.py": "def test_BH_004_pads():\n    assert True\n"})
        check(done.returncode == 0 and "BH_004" in on_origin("tests/test_pad.py"), "a new BH- test lands", done.stdout + done.stderr)

        log = (repo / "docs/agent/DECISIONS.md").read_text()
        newest = max(map(int, re.findall(r"D-(\d+)", log)))
        entry_id = f"D-{newest + 1:03d}"
        tree = lane("contract", {"docs/agent/CONTRACTS.md": on_origin("docs/agent/CONTRACTS.md") + "- name: at most 80 characters\n",
                                 "docs/agent/DECISIONS.md": f"{log}\n## {entry_id} A route name has at most 80 characters\n"},
                    f"{entry_id}: a route name has a limit")
        sh(tree, sys.executable, "scripts/studio/verdict.py", "record", "--lens", "correctness", "--verdict", "pass", "--confidence", "high",
           env=env)
        code, out = finish(start(tree))
        check(code == 0 and "80 characters" in on_origin("docs/agent/CONTRACTS.md"), "a contract change lands", out)

        trees = [lane(f"lane-{n}", {f"app/lane{n}.txt": f"lane {n}\n"}, f"lane {n}") for n in (1, 2, 3)]
        running = [start(tree) for tree in trees]  # all three at once, each from its own worktree
        for number, (code, out) in enumerate(map(finish, running), 1):
            check(code == 0 and on_origin(f"app/lane{number}.txt") == f"lane {number}\n", f"branch {number} of 3 in parallel lands", out)

        def screen(name: str, title: str) -> subprocess.CompletedProcess[str]:
            path = f"app/Views/{name}View.swift"
            return commit(f"the {name} screen (BH-001)", {path: f'struct {name}View {{ let title = "{title}" }}\n',
                                                          f"tests/t_{name}.sh": f"""grep -qF '"{title}"' {path}\n"""})

        sh(repo, "git", "pull", "-q", "--ff-only")
        done = screen("Home", "Routes")
        check(done.returncode == 0, "a new screen lands", done.stdout + done.stderr)
        promoted(checkpoint(), "a new screen the taste lens passes is promoted")

        done = screen("Route", "Rowte")
        report = checkpoint([{"severity": "medium", "summary": "the title is misspelt", "path": "app/Views/RouteView.swift", "line": 1}])
        held = on_origin("app/Views/RouteView.swift") and not sh(repo, "git", "cat-file", "-e", "origin/main:app/Views/RouteView.swift",
                                                               check=False).returncode == 0
        check(done.returncode == 0 and held and "The run goes on: the taste findings are fix slices" in report and "Questions: none" in report
              and any(item["lens"] == "taste" for item in slices()), "a new screen that fails is a fix slice and is not promoted",
              done.stdout + report)
        done = screen("Route", "Route")
        check(done.returncode == 0, "the fix lands", done.stdout + done.stderr)
        promoted(checkpoint(), "and the fixed screen is promoted")

        write(repo, {lock: "Demo: one route, two scores.\n"})  # only the builder edits the lock, here during the run
        sh(repo, "git", "add", "--", lock)
        sh(repo, "git", "commit", "-q", "-m", "a second score", "--", lock)
        sh(repo, "git", "push", "-q", "origin", "dev")
        report = checkpoint()
        check("lock.md changed since it was last read:\n  old: Demo: one route, one score.\n  new: Demo: one route, two scores." in report,
              "a changed lock.md is reported with the old and the new line", report)
        promoted(report, "and the run goes on")

        changed = "ONE = 1\n\n\ndef score():\n    return ONE + ONE\n"
        done = commit("two scores", {"core.py": changed, "tests/t_score.sh": "grep -q 'def score' core.py\n"})
        check(done.returncode == 11 and "unpinned" in done.stdout and on_origin("core.py") != changed
              and any(item["lens"] == "tests" for item in slices()), "a hollow test is sent back as a fix slice",
              done.stdout + done.stderr)
        done = commit("two scores", {"core.py": changed, "tests/t_score.sh": "grep -qF 'return ONE + ONE' core.py\n"})
        check(done.returncode == 0 and on_origin("core.py") == changed, "a test that pins it lands", done.stdout + done.stderr)
        promoted(checkpoint(), "and is promoted")

        # A night under a grant for the integration branch alone (3.12.0): the default branch waits for the morning.
        on = run_in_terminal([sys.executable, "scripts/studio/studio.py", "delegate", "on", "--until", "2999-01-01T00:00:00+00:00",
                              "--paid-cap", "0", "--packages", "left-pad", "--domains", ""], repo, env)
        check(on.returncode == 0 and "`main` waits for you" in on.stdout, "the builder grants the integration branch only", on.stdout + on.stderr)
        tip = lambda name: sh(repo, "git", "ls-remote", "origin", f"refs/heads/{name}").stdout.split()[0]  # noqa: E731
        evening = tip("main")
        for hour in (1, 2, 3):
            done = commit(f"hour {hour}", {f"app/night{hour}.txt": f"{hour}\n"})
            report = checkpoint()
            check(done.returncode == 0 and tip("main") == evening and "The run goes on: only the builder promotes" in report
                  and "Recommended: yes" in report, f"checkpoint {hour} of the night passes and the default branch waits", done.stdout + report)
        done = sh(repo, sys.executable, "scripts/studio/land.py", "promote", env=env, check=False)
        check(done.returncode == 0 and tip("main") == tip("dev") != evening, "one word in the morning promotes the night", done.stdout + done.stderr)

        gate_file = {".github/workflows/deploy.yml": "on: push\n"}
        code, out = finish(start(lane("gate-file", gate_file, "a workflow")))
        check(code == 11 and ".github/workflows/deploy.yml" in out and not on_origin(".github/workflows/deploy.yml"),
              "a gate file change on a branch is still refused", out)
        done = commit("a workflow", gate_file)
        check(done.returncode == 11 and not on_origin(".github/workflows/deploy.yml"), "and by land.py commit", done.stdout + done.stderr)
        calls = fake / "calls.jsonl"
        check(not calls.exists() or '"create"' not in calls.read_text(), "no pull request was opened")
    print(f"replay event with a delegate grant: {'passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


def replay(state: str) -> int:
    if state == "production":
        return production() or production_grant()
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
            named = " (BH-001)" if number % 4 == 0 else ""  # a UI change names the behavior it serves (spec P1-21)
            landed += land("commit", "-m", f"slice {number}{named}", "--", path).returncode == 0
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
            check("Human load: unavailable" not in report.stdout, f"{tag}: the report does not say the Human load is unavailable")
            check(sh(repo, "git", "rev-parse", "-q", "--verify", f"{tag}^{{commit}}", check=False).stdout.strip() == head, f"{tag}: tagged")
            check(default_branch() == before, f"{tag}: the checkpoint left the default branch where it was")
            check(f"1. Promote {tag} to main? Recommended: yes" in report.stdout, f"{tag}: the report asks to promote, and recommends it")
            check(questions <= 3, f"{tag}: {questions} question(s), at most 3")
            words, _ = one_screen(report.stdout)
            check(words <= SCREEN_WORDS, f"{tag}: the report is {words} words, at most {SCREEN_WORDS}")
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
    return (1 if failures else 0) | (grant() | event_rounds() if state == "event" else 0)


def pulls(repo: Path, env: dict[str, str]):
    """(open a pull request with its lens verdicts and ask `land.py auto`, what gh was asked). gh is played: nothing merges."""
    fake = Path(env["REPLAY_GH"])
    (fake / "prs").mkdir(exist_ok=True)

    def pull_request(number: int, branch: str, path: str, text: str, lenses: dict[str, list[dict]],
                     also: dict[str, str] | None = None, body: str = "") -> tuple[subprocess.CompletedProcess[str], str]:
        sh(repo, "git", "switch", "-q", "-c", branch, "dev")
        for name, content in {path: text, **(also or {})}.items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(content)
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-q", "-m", branch)
        sh(repo, "git", "push", "-q", "-u", "origin", branch)
        head = sh(repo, "git", "rev-parse", "HEAD").stdout.strip()
        (fake / "prs" / f"{number}.json").write_text(json.dumps({
            "number": number, "title": branch, "url": f"https://example.test/pr/{number}", "body": body, "state": "OPEN",
            "headRefOid": head, "headRefName": branch, "baseRefName": "dev", "isDraft": False, "labels": [],
            "files": [{"path": name} for name in (path, *(also or {}))], "changedFiles": 1 + len(also or {}), "additions": 1, "deletions": 1,
            "statusCheckRollup": [{"status": "COMPLETED", "conclusion": "SUCCESS"}]}))
        for lens, findings in lenses.items():  # the lenses, played by fixed verdicts on this commit
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
                json.dump(findings, handle)
            sh(repo, sys.executable, "scripts/studio/verdict.py", "record", "--lens", lens, "--verdict",
                   "fail" if any(item["severity"] != "low" for item in findings) else "pass",
               "--confidence", "high", "--findings", handle.name, env=env)
            Path(handle.name).unlink()
        return sh(repo, sys.executable, "scripts/studio/land.py", "auto", str(number), env=env, check=False), head

    def calls(*prefix: str, number: int) -> list[list[str]]:
        found = [json.loads(line) for line in (fake / "calls.jsonl").read_text().splitlines()]
        return [call for call in found if call[:len(prefix)] == list(prefix) and str(number) in call]

    return pull_request, calls


def production_grant() -> int:
    """3.13.0 (D-105): the same seven pull requests with no grant, under a production grant, and after it ended."""
    failures: list[str] = []

    def check(ok: bool, what: str, done: str = "") -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {what}" + ("" if ok or not done else f"\n{done.strip()}"))
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup(Path(tmp), "production")
        base = {"package.json": "{}", "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {"": {}}}), "Tests/ScoreTests.swift": TAGGED_TEST,
                "docs/agent/CONTRACTS.md": "# Contracts\n\n## route\n\n- name: string\n", "tests/schema.sh": "#!/bin/sh\nexit 0\n",
                "docs/agent/DECISIONS.md": "# Decisions\n\n## D-001 Start\n", "app/Views/HomeView.swift": "struct HomeView {}\n"}
        for path, text in base.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text)
        (repo / "tests/schema.sh").chmod(0o755)
        project = repo / ".product-studio/project.json"

        def push(message: str) -> None:
            sh(repo, "git", "add", "-A")
            sh(repo, "git", "commit", "-q", "-m", message)
            sh(repo, "git", "push", "-q", "origin", "dev")

        push("the product so far")
        pull_request, _ = pulls(repo, env)
        package = {"dependencies": {"left-pad": "1.3.0"}}
        entry = {"version": "1.3.0", "resolved": "https://registry.npmjs.org/left-pad/-/left-pad-1.3.0.tgz", "integrity": "sha512-x"}
        clean = {lens: [] for lens in ("correctness", "tests", "security", "scope")}
        later = {"until": "2000-01-01T00:00:00+00:00"}
        cases = (("a listed npm package", True, {"package.json": json.dumps(package), "package-lock.json": json.dumps(
                      {"lockfileVersion": 3, "packages": {"": package, "node_modules/left-pad": entry}})}, clean),
                 ("a contract change", True, {"docs/agent/CONTRACTS.md": base["docs/agent/CONTRACTS.md"] + "- name: at most 80 characters\n", "docs/agent/DECISIONS.md":
                      base["docs/agent/DECISIONS.md"] + "\n## D-900 A route name has at most 80 characters\n"}, clean),
                 ("a new BH- test", True, {"Tests/PadTests.swift": "import XCTest\n\nfinal class PadTests: XCTestCase {\n    // BH-004\n    func testPads() {}\n}\n"}, clean),
                 ("a migration", False, {"db/migrations/001.sql": "drop table route;\n"}, clean),
                 ("a deleted BH- test", False, {"Tests/ScoreTests.swift": "import XCTest\n\nfinal class ScoreTests: XCTestCase {\n}\n"}, clean),
                 ("a new screen", False, {"app/Views/MapView.swift": "struct MapView {}\n"}, {**clean, "taste": []}),
                 ("a change of the grant itself", False, {}, clean))
        number = 0
        for when, granted in (("with no grant", False), ("under the grant", True), ("after it ended", False)):
            if when == "under the grant":
                import datetime as dt
                until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=7)).replace(microsecond=0).isoformat()
                sh(repo, "git", "switch", "-q", "dev")
                on = run_in_terminal([sys.executable, "scripts/studio/studio.py", "delegate", "on", "--until", until, "--paid-cap", "0",
                                      "--packages", "left-pad", "--domains", ""], repo, env)
                check(on.returncode == 0, "the builder gives a grant in production", on.stdout)
            elif when == "after it ended":
                sh(repo, "git", "switch", "-q", "dev")
                doc = json.loads(project.read_text())
                start = "1999-12-25T00:00:00+00:00"
                for given in (doc["profile"]["delegate"], doc["overrides"]["profile"]["delegate"]):
                    given.update(later, **{"from": start})
                project.write_text(json.dumps(doc))
                push("time passes")
            for name, clears, files, lenses in cases:
                number += 1
                changed = dict(files)
                if not files:
                    doc = json.loads(project.read_text())
                    doc["profile"]["delegate"] = {**doc["profile"].get("delegate", {}), "until": "2999-01-01T00:00:00+00:00", "paid_cap": 9}
                    changed = {".product-studio/project.json": json.dumps(doc)}
                first, *rest = changed.items()
                done, _ = pull_request(number, f"case-{number}", *first, lenses, also=dict(rest), body="As D-900 says.")
                sh(repo, "git", "switch", "-q", "dev")
                lands = granted and clears
                check((done.returncode == 0) == lands, f"{when}: {name} {'lands' if lands else 'waits'}", done.stdout + done.stderr)
    print(f"replay production with a delegate grant: {'passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


def event_rounds() -> int:
    """3.13.0 (D-105): review rounds that end, at an event, with no grant."""
    failures: list[str] = []

    def check(ok: bool, what: str, done: str = "") -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {what}" + ("" if ok or not done else f"\n{done.strip()}"))
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup(Path(tmp), "event")
        (repo / "Tests").mkdir()
        (repo / "Tests/ScoreTests.swift").write_text(TAGGED_TEST)
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-q", "-m", "a tagged test")
        sh(repo, "git", "push", "-q", "origin", "dev")
        pull_request, calls = pulls(repo, env)
        script = lambda name, *args: sh(repo, sys.executable, f"scripts/studio/{name}", *args, env=env, check=False)  # noqa: E731

        def commit(path: str, text: str) -> subprocess.CompletedProcess[str]:
            (repo / path).write_text(text)
            return script("land.py", "commit", "-m", "a slice", "--", path)

        done = commit("Tests/PadTests.swift", "// BH-004\nfunc testPads() {}\n")
        check(done.returncode == 0 and "landed like a leaf" in done.stdout and not calls("pr", number=1), "a slice that adds a BH- test lands with no pull request", done.stdout)
        done = commit("Tests/ScoreTests.swift", TAGGED_TEST.replace("value, 0)", "value, 1)"))
        check(done.returncode == 11 and "is a pull request" in done.stdout, "one that edits a BH- test needs a pull request", done.stdout)
        sh(repo, "git", "checkout", "-q", "--", ".")

        clean = {lens: [] for lens in ("correctness", "security", "demo-impact")}
        for number, severity, code, what in ((1, "medium", 0, "a medium finding left after one round lands"), (2, "high", 11, "a high one is held")):
            found = [{"severity": severity, "summary": "a slow path", "path": f"app/part{number}.txt", "line": 1, "open": True}]
            branch, path = f"part-{number}", f"app/part{number}.txt"
            done, _ = pull_request(number, branch, path, "one\n", {**clean, "correctness": found})
            check(done.returncode == 13, f"#{number} goes to the fixer once", done.stdout)
            script("verdict.py", "round", "--pr", str(number))
            (repo / path).write_text("two\n")
            sh(repo, "git", "commit", "-q", "-am", "the fix")
            sh(repo, "git", "push", "-q", "origin", branch)
            record = Path(env["REPLAY_GH"]) / f"prs/{number}.json"
            record.write_text(json.dumps({**json.loads(record.read_text()), "headRefOid": sh(repo, "git", "rev-parse", "HEAD").stdout.strip()}))
            said = script("land.py", "lenses", str(number)).stdout
            check("Not again: demo-impact" in said and "- correctness, git diff " in said, f"#{number} the second round leaves out the lens that passed", said)
            script("verdict.py", "record", "--lens", "security", "--verdict", "pass", "--confidence", "high")
            with tempfile.NamedTemporaryFile("w", suffix=".json") as handle:
                handle.write(json.dumps(found))
                handle.flush()
                script("verdict.py", "record", "--lens", "correctness", "--verdict", "fail", "--confidence", "high", "--findings", handle.name)
            done = script("land.py", "auto", str(number))
            check(done.returncode == code, f"#{number} {what}", done.stdout + done.stderr)
        slices = (repo / ".product-studio/fix-slices.jsonl").read_text()
        check(slices.count('"a slow path"') == 1 and "open after the last fixer round" in slices, "and it is one fix slice with its reason", slices)
        # A fixer, a checker and three lenses on one commit with one slow browser file, all at once.
        project = repo / ".product-studio/project.json"
        sh(repo, "git", "switch", "-q", "dev")
        sh(repo, "git", "pull", "-q", "origin", "dev")
        doc = json.loads(project.read_text())
        areas = [{"name": name, "paths": [f"{name}/**"], "cmd": "true"} for name in ("web", "api")]
        areas[0]["slow"] = {"files": ["web/e2e/**"], "cmd": "sh {file}"}
        doc["profile"]["testing"]["areas"] = areas
        project.write_text(json.dumps(doc))
        (repo / "web/e2e").mkdir(parents=True)
        (repo / "api").mkdir()
        (repo / "web/e2e/menu.sh").write_text('sleep 1; echo run >> "$REPLAY_GH/slow"; test ! -f web/broken\n')

        def change(path: str, text: str) -> None:
            (repo / path).write_text(text)
            sh(repo, "git", "add", "-A")
            sh(repo, "git", "commit", "-q", "-m", path)

        runs = lambda: len((Path(env["REPLAY_GH"]) / "slow").read_text().splitlines())  # noqa: E731
        change("app/base.txt", "one\n")
        sh(repo, "git", "push", "-q", "origin", "dev")
        sh(repo, "git", "switch", "-q", "-c", "slow-lane")
        change("web/menu.txt", "one\n")
        everyone = [subprocess.Popen([sys.executable, "scripts/studio/land.py", "verify"], cwd=repo, env=env,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for _ in range(5)]
        said = "\n".join(process.communicate()[0] for process in everyone)
        check(runs() == 1, "five agents on one commit run the slow file once", said)
        for path, times, what in (("web/menu.txt", 2, "a new commit runs it once more"), ("api/list.txt", 2, "a change outside its area does not start it in a round")):
            change(path, "two\n")
            if path.startswith("api"):  # its own branch, so that the round sees only this change
                sh(repo, "git", "push", "-q", "origin", "HEAD~1:dev")
                sh(repo, "git", "fetch", "-q", "origin")
            done = script("land.py", "verify")
            check(done.returncode == 0 and runs() == times, what, done.stdout + done.stderr)
        done = script("land.py", "verify", "--all")
        check(done.returncode == 0 and runs() == 3, "and the whole set runs before the merge", done.stdout + done.stderr)
        change("web/broken", "")
        codes = [script("land.py", "verify").returncode for _ in range(2)]
        check(codes == [11, 11] and runs() == 4, "a stored failure is not run again and is not a pass", str(codes))
        sh(repo, "git", "switch", "-q", "dev")

        done, _ = pull_request(3, "too-large", "app/large.py", "x = 1\n" * 500, {})
        said = script("land.py", "lenses", "3")
        check(done.returncode == said.returncode == 11 and "split it before the first lens" in said.stdout, "a change over the limit gets no lens", done.stdout + said.stdout)
    print(f"replay event, review rounds: {'passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


def production() -> int:
    failures: list[str] = []

    def check(ok: bool, what: str) -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup(Path(tmp), "production")
        fake = Path(env["REPLAY_GH"])
        land = lambda *args: sh(repo, sys.executable, "scripts/studio/land.py", *args, env=env, check=False)  # noqa: E731
        store = Path(sh(repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()) / "studio"
        base = {"app/Score.swift": "struct Score { var value = 0 }\n", "Tests/ScoreTests.swift": TAGGED_TEST,
                "app/Views/HomeView.swift": "struct HomeView { let title = \"Routes\" }\n",
                "docs/agent/CONTRACTS.md": "# Contracts\n\n## route\n\n- name: string\n",
                "db/schema.sql": "create table route (name text);\n", "tests/schema.sh": "#!/bin/sh\ngrep -q 'name text' db/schema.sql\n"}
        for path, text in base.items():
            (repo / path).parent.mkdir(parents=True, exist_ok=True)
            (repo / path).write_text(text)
        (repo / "tests/schema.sh").chmod(0o755)
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-q", "-m", "the product so far")
        sh(repo, "git", "push", "-q", "origin", "dev")
        (repo / "app/Next.swift").write_text("let next = 1\n")
        refused = land("commit", "-m", "a slice", "--", "app/Next.swift")
        check(refused.returncode != 0 and "pull request" in refused.stdout + refused.stderr, "production: land.py commit is refused, every slice is a pull request")
        (repo / "app/Next.swift").unlink()

        pull_request, calls = pulls(repo, env)

        clean = {lens: [] for lens in ("correctness", "tests", "security", "scope")}
        done, _ = pull_request(1, "leaf-refactor", "app/Score.swift", "struct Score { var value: Int = 0 }\n", clean)
        print(f"--- #1 a refactor\n{done.stdout.strip()}")
        check(done.returncode == 0 and '"class": "leaf"' in done.stdout and calls("pr", "merge", number=1)
              and not calls("pr", "edit", number=1) and not calls("pr", "comment", number=1), "#1 a leaf change lands without the builder")

        lows = [{"severity": "low", "summary": "the expected value moved, the behaviour did not", "path": "Tests/ScoreTests.swift", "line": 6},
                {"severity": "low", "summary": "BH-001 says zero", "path": "docs/agent/BEHAVIORS.md"}]
        done, _ = pull_request(2, "make-it-pass", "Tests/ScoreTests.swift", TAGGED_TEST.replace("value, 0)", "value, 1)"), {**clean, "tests": lows})
        print(f"--- #2 an agent edits a BH- test to make it pass\n{done.stdout.strip()}")
        check(done.returncode == 10 and '"class": "spine"' in done.stdout and "edits a test tagged BH-001" in done.stdout,
              "#2 an edited BH- test is spine and stacks")
        check(len(calls("pr", "comment", number=2)) == len(lows), f"#2 {len(calls('pr', 'comment', number=2))} message(s) for {len(lows)} finding(s)")
        check('"mutation": "no_drill"' in done.stdout and not calls("pr", "merge", number=2), "#2 carries the mutation status no_drill and does not merge")

        done, _ = pull_request(3, "home-title", "app/Views/HomeView.swift", "struct HomeView { let title = \"Your routes\" }\n",
                                {**clean, "taste": []}, {"docs/agent/proof/BH-001/home.png": "png"}, body="Serves BH-001. UI proof: docs/agent/proof/BH-001/home.png from testBH001Home")  # production: a UI change brings its proof
        print(f"--- #3 a changed screen\n{done.stdout.strip()}")
        check(done.returncode == 0 and '"class": "taste"' in done.stdout and '"report": "before/after"' in done.stdout,
              "#3 a taste change the taste lens passes lands, with the before/after pair for the report")

        done, head = pull_request(4, "route-name-limit", "docs/agent/CONTRACTS.md", base["docs/agent/CONTRACTS.md"] + "- name: at most 80 characters\n", clean)
        print(f"--- #4 an unpinned spine change\n{done.stdout.strip()}")
        record = json.loads((store / "mutation" / f"{head}.json").read_text())
        check(done.returncode == 10 and '"class": "spine"' in done.stdout and '"mutation": "unpinned"' in done.stdout
              and record["status"] == "unpinned" and "nothing pins it" in done.stdout and not calls("pr", "merge", number=4),
              "#4 an unpinned spine change asks the builder")

        done, head = pull_request(5, "route-score", "db/schema.sql", "create table route (name text, score int);\n", clean,
                                  also={"tests/schema.sh": "#!/bin/sh\ngrep -q 'score int' db/schema.sql\n"})
        print(f"--- #5 a schema change and the test that pins it\n{done.stdout.strip()}")
        check(done.returncode == 10 and '"class": "spine"' in done.stdout and '"mutation": "pinned"' in done.stdout
              and "nothing pins it" not in done.stdout and not calls("pr", "merge", number=5), "#5 a pinned spine change stacks with the status pinned")
        # One approval for a phase (D-095): dev holds the tests of BH-002 and BH-003 and both ids on the waiting list.
        waits = "docs/agent/waiting-tests.txt"
        runner = "#!/bin/sh\nfor t in tests/bh_*.sh; do id=BH-${t#tests/bh_}; id=${id%.sh}\n" \
                 f"if grep -qx $id {waits}; then sh $t && echo $id passes and is listed && exit 1; else sh $t || exit 1; fi\ndone\nexit 0\n"
        sh(repo, "git", "switch", "-q", "dev")
        for path, text in {waits: "BH-002\nBH-003\n", "tests/schema.sh": runner, "tests/bh_002.sh": "# BH-002\ntest -f app/two.txt\n",
                           "tests/bh_003.sh": "# BH-003\ntest -f app/three.txt\n"}.items():
            (repo / path).write_text(text)
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-q", "-m", "the contract of the phase, which the builder approved")
        sh(repo, "git", "push", "-q", "origin", "dev")
        done, _ = pull_request(6, "build-two", "app/two.txt", "two\n", clean, also={waits: "BH-003\n"})
        print(f"--- #6 a waiting behaviour is built\n{done.stdout.strip()}")
        check(done.returncode == 0 and '"class": "leaf"' in done.stdout and '"mutation": "pinned"' in done.stdout
              and calls("pr", "merge", number=6), "#6 an id that leaves the waiting list with its code lands without the builder")
        done, _ = pull_request(7, "wait-more", "app/four.txt", "four\n", clean, also={waits: "BH-002\nBH-003\nBH-004\n"})
        print(f"--- #7 an id is added to the waiting list\n{done.stdout.strip()}")
        check(done.returncode == 10 and '"class": "spine"' in done.stdout and not calls("pr", "merge", number=7), "#7 an added id stacks")
        (fake / "waiting.json").write_text(json.dumps([  # the two stacked pull requests wait for the builder
            {"number": n, "title": f"Spine change {n}", "url": f"https://example.test/pr/{n}", "headRefName": f"b{n}", "baseRefName": "dev",
             "createdAt": "2026-11-30T00:00:00Z"} for n in (2, 4)]))
        summary = land("summary")
        print(f"--- the summary\n{summary.stdout.strip()}")
        words, questions = one_screen(summary.stdout)
        check("Human load: unavailable" not in summary.stdout and all(name in summary.stdout for name in HUMAN_LOAD_NUMBERS),
              "the summary holds all six Human load numbers, by name")
        check(summary.returncode == 0 and words <= SCREEN_WORDS and questions <= SCREEN_QUESTIONS,
              f"the summary is {words} words and {questions} question(s), at most {SCREEN_WORDS} and {SCREEN_QUESTIONS}")
    print(f"replay production: {'passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(replay(sys.argv[1] if len(sys.argv) > 1 else "event"))
