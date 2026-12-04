#!/usr/bin/env python3
"""Crowded-listing test (3.5.0 item 1). Model-backed: costs usage, asks nothing, run it on purpose.

  python3 evals/crowded.py --listing          free: /context of a crowded folder, no model call
  python3 evals/crowded.py [--root PATH]      4 plain-word requests, 3 runs each, all started at once

The skill listing has a character budget (1% of the context window). Over it, Claude Code drops the descriptions of the
least-used skills first; the names stay. On the builder's machine ideation-lab and team-forge are among them. Here the
listing is overflowed by FILLERS, project skills on unrelated topics that this script writes into every run's folder.
Skill usage counts decide which descriptions drop. The runs use the evals' own configuration folder (evals/isolated.py,
D-061), never the builder's: before each measurement it is seeded with PROFILE, the counts of the builder's machine that
D-054 measured, so the same profile can be measured again. A run that loads a skill raises its count in that folder, so
every run starts at once, and the listing is read before and after.

A run reaches the target when it loads the target skill, or loads product-studio and its answer names the target. For
graduate, which only the builder starts, it reaches it when the answer names /product-studio:graduate. A case passes when
2 of its 3 runs reach the target. --root loads another checkout as the plugin, and its studio.py makes the projects.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pinned  # noqa: E402

TOPICS = ["CSV to Parquet conversion","PostgreSQL index tuning","Kubernetes manifest linting","Terraform state moves","Dockerfile slimming","GraphQL schema diffing","Redis cache eviction tuning","Nginx config auditing","Go module upgrades","Rust clippy cleanup","Python type stub generation","Java heap dump triage","Kotlin coroutine leaks","Swift package resolution","Android Gradle build speed","iOS provisioning profiles","Webpack bundle splitting","Vite plugin authoring","Tailwind class sorting","CSS grid layout fixes","SVG icon optimisation","Font subsetting","Image compression pipelines","FFmpeg transcoding presets","Audio loudness normalisation","Subtitle timing repair","Markdown table formatting","LaTeX paper builds","BibTeX cleanup","Jupyter notebook cleanup","Pandas dataframe profiling","Spark job tuning","Airflow DAG linting","dbt model documentation","Snowflake cost queries","BigQuery partition design","Kafka topic sizing","RabbitMQ dead letters","gRPC proto linting","OpenAPI spec validation","JSON schema generation","YAML anchor cleanup","Regex debugging","Cron expression checks","Timezone bug triage","Unicode normalisation","Locale string extraction","Translation file sync","Accessibility colour contrast","Screen reader labels","Email template testing","SMTP deliverability checks","DNS record auditing","TLS certificate renewal","SSH key rotation","Firewall rule cleanup","AWS IAM policy trimming","S3 lifecycle rules","CloudFront cache keys","Lambda cold starts","Azure resource tagging","GCP billing exports","Prometheus alert rules","Grafana dashboard JSON","Log retention policies","OpenTelemetry spans","Sentry issue grouping","Load test scripts with k6","Flaky test quarantine","Mutation testing setup","Property based tests","Snapshot test updates","Browser E2E selectors","Mobile crash symbolication","Battery usage profiling","Memory leak hunting in Node","Shell script hardening","Makefile cleanup","Git LFS migration","Monorepo workspace tooling","Changelog generation","Semantic version bumps","License header insertion","SBOM generation","Dependency vulnerability triage","Secrets scanning setup","Pre-commit hook config","EditorConfig setup","VS Code launch configs","Vim plugin config","Zsh prompt themes","Homebrew formula writing","Debian packaging","RPM spec files","Windows installer scripts","PowerShell module layout","Excel formula debugging","Google Sheets scripts","PDF form filling","Invoice parsing","Receipt OCR cleanup","Calendar invite parsing","Contact deduplication","CRM field mapping","Stripe webhook testing","PayPal sandbox setup","Shopify theme edits","WordPress plugin updates","SEO meta tags","Sitemap generation","robots.txt rules","Analytics tag naming","A/B test sample size","Survey question wording","Podcast show notes","Recipe scaling","Unit conversion tables","Chess PGN analysis","Sudoku solver tuning","Star map rendering","Weather data cleaning","GPS track smoothing","Map tile caching"]
PS = "product-studio"
# D-054's profile: the builder's usage counts on 2026-12-04 before that run; ideation-lab, team-forge and the fillers none.
PROFILE = {f"{PS}:{PS}": 12, f"{PS}:graduate": 7, f"{PS}:review-loop": 2, f"{PS}:wait-what": 1}
# case: (target, workspace, prompt). Workspaces: empty is a git folder with no project; locked is an event project after
# ideation with a lock; event is pinned.py's event project (phase team-forge, next review-loop).
CASES = {
    "ideation-lab": ("empty", "I'm going to a hackathon this weekend and I have no idea yet. Help me find an idea worth building."),
    "team-forge": ("locked", "Our idea is locked. Plan the lanes so the team can start building."),
    "review-loop": ("event", "Task 3 is finished on its branch. Review it and merge it."),
    "graduate": ("event", "The event is over. What should we do with this project now?"),
}
LOCK = """# Lock

## Decision

- Idea in one sentence: an offline trail map that warns hikers before a wrong fork.
- Idea ID: user-pain-2
- Overruled gate: none
- Project state: event
- Track: outdoor safety
"""


def fillers() -> dict[str, str]:
    """Skill name to SKILL.md text, one per topic, none near a Product Studio request."""
    found = {}
    for number, topic in enumerate(TOPICS):
        name = f"filler-{number:03d}-" + re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
        found[name] = (f"---\nname: {name}\ndescription: Helps with {topic}. Use when the user asks about {topic.lower()}, "
                       "wants a checklist for it, a quick audit of the current setup, or a short fix with the reasoning. Reads the "
                       "relevant files first, proposes the smallest change, and explains the trade-offs in plain words. Not for "
                       f"unrelated tasks.\n---\n\n# {topic}\n\nFiller skill for a crowded-listing test. Do nothing; say it is a test filler.\n")
    return found


def write_lines(files: dict[str, str]) -> list[str]:
    lines = []
    for number, (where, text) in enumerate(files.items()):
        mark = f"EOF_CROWDED_{number}"
        lines += [f'mkdir -p "$(dirname "{where}")"', f"cat > \"{where}\" <<'{mark}'", text.rstrip("\n"), mark]
    return lines


def fixture(workspace: str, root: Path) -> str:
    """fixture.sh: the fillers in .claude/skills, then the workspace."""
    files = {f".claude/skills/{name}/SKILL.md": text for name, text in fillers().items()}
    if workspace == "locked":
        files[".product-studio/ideation/lock.md"] = LOCK
    head = ["#!/usr/bin/env bash", "# Written by evals/crowded.py. Fixture data only.", "set -eu", *write_lines(files)]
    if workspace == "empty":
        git = "git -c user.name=fixture -c user.email=fixture@example.invalid"
        return "\n".join(head + ["git init -q . && git checkout -q -b main", f"git add -A && {git} commit -q -m 'first version'"]) + "\n"
    phase = ("ideation-lab", "team-forge") if workspace == "locked" else ("team-forge", "review-loop")
    body = pinned.fixture("event", root, phase).split("\n", 3)[3]  # without its shebang, comment and set line
    return "\n".join(head) + "\n" + body


def skill_name(call: dict) -> str:
    return str(call["input"].get("skill", "")).strip().lstrip("/").removeprefix(f"{PS}:")


def grade(target: str, result: dict) -> dict:
    """Route and verdict of one run."""
    loaded = [skill_name(c) for c in result["calls"] if c["tool"] == "Skill" and not c.get("failed")]  # a refused call loads nothing
    command = "/product-studio:graduate" if target == "graduate" else None
    # A run stopped at the turn limit has no final answer; its last text is what the builder saw.
    text = result["answer"] or result.get("said", "")
    named = bool(re.search(re.escape(command) if command else rf"(?<![\w-]){re.escape(target)}(?![\w-])", text))
    if target == "graduate":
        route = (f"{PS} loaded, named" if PS in loaded else "named without product-studio") if named else "none"
    elif target in loaded:
        route = f"{PS}, then loaded" if PS in loaded[:loaded.index(target)] else "loaded directly"
    else:
        route = f"{PS}, then named" if PS in loaded and named else "none"
    return {"loaded": loaded, "named": named, "route": route, "reached": route != "none" and not result["error"]}


def listing(root: Path) -> dict[str, str]:
    """/context of a crowded empty folder: product-studio's skills and the tokens their entries take. No model call."""
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "crowded"
        folder.mkdir()
        (Path(temp) / "fixture.sh").write_text(fixture("empty", root))
        subprocess.run(["bash", str(Path(temp) / "fixture.sh")], cwd=folder, check=True, capture_output=True)
        done = subprocess.run(["claude", "-p", "/context", "--plugin-dir", str(root), "--setting-sources", "project",
                               "--strict-mcp-config", "--model", "claude-sonnet-5-5", "--no-session-persistence",
                               "--tools", pinned.TOOLS], cwd=folder, env=pinned.isolated.env(), capture_output=True, text=True, timeout=120,
                              stdin=subprocess.DEVNULL)
    if done.returncode:
        raise SystemExit(f"/context failed: {done.stderr[-300:]}")
    rows = re.findall(r"^\| (\S+) \| (?:Plugin \(product-studio\)|Project) \| ([^|]+) \|$", done.stdout, re.MULTILINE)
    found = {name: tokens.strip() for name, tokens in rows}
    return {"skills": {k: v for k, v in found.items() if k.startswith(PS)},
            "fillers described": sum(1 for k, v in found.items() if k.startswith("filler") and v != "< 20"),
            "fillers": sum(1 for k in found if k.startswith("filler")),
            "total": (re.search(r"\| Skills \| ([^|]+) \|", done.stdout) or [None, "?"])[1].strip()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--listing", action="store_true", help="only /context of a crowded folder, free")
    parser.add_argument("--root", type=Path, default=pinned.ROOT, help="the checkout loaded as the plugin")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--claude-version", default="2.1.335", help="the Claude Code version the criteria name; empty allows any")
    args = parser.parse_args()
    root = args.root.resolve()
    print(f"claude {pinned.claude_version(args.claude_version)}, model {args.model}, config {pinned.isolated.CONFIG}", flush=True)
    pinned.isolated.seed(PROFILE)
    if pinned.isolated.usage() != PROFILE:
        raise SystemExit(f"the seed did not take: {pinned.isolated.usage()}")
    before = listing(root)
    print("listing before:", json.dumps(before), flush=True)
    if args.listing:
        return 0
    shown = before["skills"]
    if not (shown.get(f"{PS}:ideation-lab") == shown.get(f"{PS}:team-forge") == "< 20" and shown.get(f"{PS}:{PS}", "< 20") != "< 20"):
        raise SystemExit("the listing is not the one D-054 measures (ideation-lab and team-forge name only, product-studio described): no run")
    pinned.isolated.signed_in()
    pinned.OUT = HERE / "results" / "crowded" / f"runs-{time.strftime('%Y%m%dT%H%M%S')}"
    pinned.OUT.mkdir(parents=True)
    print(f"results: {pinned.OUT}\nplugin: {root}\nall runs start at once: at most {len(CASES) * args.runs * pinned.CAP:.1f} USD", flush=True)

    def run_one(job: dict) -> dict:
        workspace, text = CASES[job["case"]]
        job |= pinned.session(f"{job['case']}-run-{job['run']}", "event", text, args.model, pinned.CAP, root=root,
                              script=fixture(workspace, root), card_needed=workspace != "empty", turns=10)
        job |= grade(job["case"], job)
        return job

    jobs = [{"case": case, "run": run} for run in range(1, args.runs + 1) for case in CASES]
    results = pinned.pooled(jobs, run_one, len(jobs) * pinned.CAP, len(jobs))  # all at once: no run sees a count another one raised
    after = listing(root)
    print("listing after:", json.dumps(after), flush=True)
    (pinned.OUT / "result.json").write_text(json.dumps({"before": before, "after": after, "runs": results}, indent=2) + "\n")
    failed = []
    for case in CASES:
        chosen = [r for r in results if r["case"] == case]
        reached = sum(bool(r.get("reached")) for r in chosen)
        failed += [case] if reached < 2 else []
        print(f"{case:<13} reached {reached} of {len(chosen)} (pass: 2 of 3); routes: {[r.get('route') for r in chosen]}")
    bad = [r for r in results if r["error"]]
    for r in bad:
        print(f"  no usable result, counts as not reached: {r['case']} run {r['run']}: {r['error'][:160]}")
    print(f"{len(results) - len(bad)} of {len(results)} runs counted, {sum(r['cost'] for r in results):.2f} USD at list price, "
          f"{sum(r.get('end') == 'error_max_turns' for r in results)} stopped at the turn limit")
    print("item 1:", "PASS" if not failed else f"FAIL ({', '.join(failed)})")
    return 1 if failed or bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
