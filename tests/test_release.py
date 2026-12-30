"""Version 3.13.0: the manifests agree, the results document covers the stack, the schema id stays."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
import studio  # noqa: E402

MANIFESTS = (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", ".codex-plugin/plugin.json")
GATE = ".github/workflows/gate.yml"
TEMPLATE = ROOT / "skills/graduate/templates/studio-gate.yml"
WRITTEN = ".github/workflows/studio-gate.yml"


def read(rel: str) -> str:
    return (ROOT / rel).read_text()


def gate_problems(text: str, fetches: bool = False) -> list[str]:
    """What breaks the D-019 rules in a workflow: an action not pinned by a 40-hex SHA, no top-level
    permissions of contents read alone or a job with permissions of its own, a job with no timeout-minutes, a checkout that
    leaves the job token in .git/config (D-024)."""
    problems = [f"not pinned by a full commit SHA: {use}"
                for use in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", text, re.M) if not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", use)]
    if not re.search(r"^permissions:\n  contents: read\n(?!  )", text, re.M):
        problems.append("permissions is not contents: read alone")
    problems += [f"a job sets its own permissions: {line.strip()}" for line in re.findall(r"^ +permissions:.*", text, re.M)]
    # A workflow that fetches a branch after checkout (studio-gate.yml, D-023) keeps the token for that fetch.
    if not fetches and text.count("persist-credentials: false") != len(re.findall(r"uses: actions/checkout@", text)):
        problems.append("a checkout does not say persist-credentials: false")
    jobs = text.split("\njobs:\n", 1)[-1]
    for name, body in re.findall(r"^  (\w[\w-]*):\n((?:(?:    .*)?\n)*)", jobs + "\n", re.M):
        if not re.search(r"^    timeout-minutes: \d+$", body, re.M):
            problems.append(f"job {name} has no timeout-minutes")
    return problems


class ReleaseTest(unittest.TestCase):
    def test_all_three_manifests_say_3_13_0(self):
        versions = {}
        for rel in MANIFESTS:
            doc = json.loads(read(rel))
            versions[rel] = doc.get("version") or doc["plugins"][0]["version"]
        self.assertEqual(set(versions.values()), {"3.13.0"}, versions)

    def test_the_project_file_schema_id_is_still_version_2(self):
        # A version 2 project file must keep loading.
        self.assertEqual(studio.VERSION, "product-studio/v2")

    def test_results_names_every_layer_of_the_plan(self):
        layers = re.findall(r"^\| (\d\d[a-z]?) \| `v3/", read("docs/v3/plan.md"), re.M)
        results = read("docs/v3/results.md")
        self.assertIn("15a", layers)
        self.assertGreaterEqual(len(layers), 38)
        for layer in layers:
            self.assertRegex(results, re.compile(rf"^\| {layer} \| ", re.M), f"layer {layer} has no row in results.md")

    def test_results_names_every_layer_of_v3_1_to_v3_4(self):
        # D-032: the plan's rows for the later orders, each with a row in results.md. D-036: and the rows of 3.3.1, whose
        # branch is `v3.3.1` itself. D-047: and those of 3.4, on the branch `v3.4`. D-068: and those of 3.6, on `v3.6-<nn>-<name>`.
        layers = re.findall(r"^\| (3\.\d+(?:\.\d)?-\d\d[a-z]?) \| `v3\.\d+(?:/|\.\d`|`|-)", read("docs/v3/plan.md"), re.M)
        results = read("docs/v3/results.md")
        for layer in ("3.1-15", "3.2-01", "3.2-02b", "3.3-01", "3.3-09", "3.3-11", "3.3-12", "3.3.1-01", "3.3.1-02", "3.3.1-03",
                      "3.4-01", "3.4-09", "3.4-10", "3.5-01", "3.5-06", "3.6-01", "3.6-06"):
            self.assertIn(layer, layers)
        for layer in layers:
            self.assertRegex(results, re.compile(rf"^\| {re.escape(layer)} \| ", re.M), f"layer {layer} has no row in results.md")
        # D-071, D-073, D-076: rows whose branch the pattern above does not match (feat/..., release-...).
        for layer in ("3.6-07", "3.7-01", "3.7-02", "3.8-01", "3.8-02", "3.8.1-01", "3.8.1-02", "3.9-01", "3.9-08", "3.10-01", "3.10-08"):
            self.assertRegex(read("docs/v3/plan.md"), re.compile(rf"^\| {re.escape(layer)} \| ", re.M))
            self.assertRegex(results, re.compile(rf"^\| {re.escape(layer)} \| ", re.M), f"layer {layer} has no row in results.md")

    def test_results_lists_every_open_question_with_its_settling_act(self):
        questions = re.findall(r"^## (Q-\d+)", read("docs/v3/OPEN_QUESTIONS.md"), re.M)
        results = read("docs/v3/results.md")
        self.assertGreaterEqual(len(questions), 33)
        for q in questions:
            self.assertRegex(results, re.compile(rf"^### {q} ", re.M), f"{q} is missing from results.md")
        self.assertEqual(results.count("**Settling act:**"), len(questions))

    def test_results_says_what_was_not_verified(self):
        results = read("docs/v3/results.md")
        self.assertNotRegex(results, r"PLACEHOLDER|GATE_LINE")
        for words in ("No model-backed eval ran", "real GitHub", "real sandbox", "simulator", "model switch",
                      "product-studio/v2", "evals/run.py triggers"):
            self.assertIn(words, results)

    def test_the_plan_records_layer_15a(self):
        plan = read("docs/v3/plan.md")
        self.assertIn("| 15a | `v3/15a-p0-review-fixes`", plan)
        self.assertRegex(plan, r"- 2026-11-30, at 035ef54 \(layer 15a")

    def test_the_documents_use_the_prototype_name(self):
        self.assertNotIn("It is an MVP", read("docs/dry-run.md"))
        self.assertIn("land.py checkpoint", read("docs/dry-run.md"))
        self.assertIn("replay prototype", read("evals/README.md"))
        self.assertIn("(3.0.0, now 3.13.0)", read("README.md"))

    def test_the_gate_pins_its_actions_reads_only_and_times_out_every_job(self):
        # D-019: the CI gate; the YAML is read with regular expressions, no YAML dependency.
        self.assertEqual(gate_problems(read(GATE)), [])

    def test_the_gate_never_runs_on_pull_request_target(self):
        # D-024: that trigger runs fork code with a privileged token.
        self.assertNotIn("pull_request_target", read(GATE))

    def test_the_gate_check_fails_each_broken_shape(self):
        good = read(GATE)
        sha = "3d3c42e5aac5ba805825da76410c181273ba90b1"
        cases = (
            ("an action pinned by tag", good.replace(sha + " # v7.0.1", "v7", 1), "not pinned"),
            ("an action pinned by a short sha", good.replace(sha, sha[:12], 1), "not pinned"),
            ("no permissions", good.replace("permissions:\n  contents: read\n", ""), "contents: read"),
            ("write permission", good.replace("contents: read", "contents: write"), "contents: read"),
            ("a job with write permission", good.replace("    timeout-minutes: 25\n", "    timeout-minutes: 25\n    permissions:\n      contents: write\n"), "its own permissions"),
            ("a job with write-all", good.replace("    timeout-minutes: 25\n", "    timeout-minutes: 25\n    permissions: write-all\n"), "write-all"),
            ("a checkout that keeps the token", good.replace("          persist-credentials: false\n", "", 1), "persist-credentials"),
            ("a job with no timeout", good.replace("    timeout-minutes: 25\n", ""), "floor"),
        )
        for name, text, words in cases:
            with self.subTest(name):
                self.assertNotEqual(text, good)
                problems = gate_problems(text)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(words, problems[0])

    def test_the_readme_lists_what_a_3_0_0_lock_must_add(self):
        readme = read("README.md")
        self.assertIn("## Migrating from 3.0.0", readme)
        self.assertLess(readme.index("## Migrating from 3.0.0"), readme.index("## Development"))
        section = readme[readme.index("## Migrating from 3.0.0"):readme.index("## Development")]
        for field in ("BH-012", "Return reason", "Deletion test", "First value within", "AI tier", "No AI component.",
                      "Embeds", "Hero: yes", "Licence exception"):
            self.assertIn(field, section)

    def test_the_readme_lists_what_a_3_12_0_project_must_change(self):
        # D-106: an old grant changed its meaning, and a compiled file must be saved once before a grant.
        readme = read("README.md")
        section = readme[readme.index("## Migrating from 3.12.0"):readme.index("## Migrating from 3.11.0")]
        for words in ("claude plugin update product-studio@urjhams", "no longer promotes", "--scope release", "smoke_cmd", "`INV-` id",
                      "Run the review-loop install again", "set state=<the project's state>", "as one pull request for the builder",
                      "team_check.py --invariants", "To stay on 3.12.0"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_11_0_project_must_change(self):
        # D-104: the default scope of a grant changed, and a running grant did not.
        readme = read("README.md")
        section = readme[readme.index("## Migrating from 3.11.0"):readme.index("## Migrating from 3.10.0")]
        for words in ("claude plugin update product-studio@urjhams", "--scope release", "keeps promoting", "judges open the default branch",
                      "Run the review-loop install again", "as one pull request for the builder", "To stay on 3.11.0", "live_cmd"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_10_0_project_must_change(self):
        # D-102: what 3.11.0 changes by itself, what is turned on by hand, and how a running project stays on 3.10.0.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.10.0"), readme.index("## Migrating from 3.9.0"))
        section = readme[readme.index("## Migrating from 3.10.0"):readme.index("## Migrating from 3.9.0")]
        for words in ("claude plugin update product-studio@urjhams", "A slow fast loop is a doubt in `production`", "set profile.lead.effort=high",
                      "CLAUDE_CODE_SUBAGENT_EFFORT", "2.1.315", "`heavy.py` is new", "Run the review-loop install again", "studio-gate.yml",
                      "as one pull request for the builder", "To stay on 3.10.0", "A project without the review-loop install"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_9_0_project_must_change(self):
        # D-091: what 3.10.0 changes in a project with no grant (D-090), before the 3.8.1 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.9.0"), readme.index("## Migrating from 3.8.1"))
        section = readme[readme.index("## Migrating from 3.9.0"):readme.index("## Migrating from 3.8.1")]
        for words in ("claude plugin update product-studio@urjhams", "land.py land <branch>", "baseRef", "CLAUDE_CODE_SUBAGENT_MODEL",
                      "2.1.251", "Run the review-loop install again", "`guard_merge.py`", "as one pull request for the builder",
                      "A project without the review-loop install"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_8_1_project_must_change(self):
        # D-086: two lock lines (D-077, D-080) and a new doubt (D-083) reach an older project, before the 3.8.0 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.8.1"), readme.index("## Migrating from 3.8.0"))
        section = readme[readme.index("## Migrating from 3.8.1"):readme.index("## Migrating from 3.8.0")]
        for words in ("claude plugin update product-studio@urjhams", "- Judges see it:", "- Measured by:", "weakens the checks is stacked",
                      "guard test", "constraints init --force", "Run the review-loop install again", "`merge_policy.py`",
                      "as one pull request for the builder", "A project without the review-loop install"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_8_0_project_must_change(self):
        # D-076: the two fixes (D-074, D-075) reach a project only with a new install, before the 3.7.0 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.8.0"), readme.index("## Migrating from 3.7.0"))
        section = readme[readme.index("## Migrating from 3.8.0"):readme.index("## Migrating from 3.7.0")]
        for words in ("claude plugin update product-studio@urjhams", "The auto-land rate can fall", "a whole number from 0 to 3",
                      "only lowers the project's limit", "Run the review-loop install again", "`verdict.py`",
                      "as one pull request for the builder", "A project without the review-loop install"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_7_0_project_must_change(self):
        # D-073: merge.release_branch (D-072), before the 3.6.0 section, with the order that keeps the old copy from merging alone.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.7.0"), readme.index("## Migrating from 3.6.0"))
        section = readme[readme.index("## Migrating from 3.7.0"):readme.index("## Migrating from 3.6.0")]
        for words in ("claude plugin update product-studio@urjhams", "Nothing changes when the key is empty",
                      "A project without the review-loop install",
                      # The release review: what moves the branch outside trunk mode, the edited copies, the use without land.py.
                      "scripts/studio/land.py approved <n>", "docs/agent/release.md", "by hand before step 2", "the session card"):
            self.assertIn(words, section)
        steps = ("Run the review-loop install again", 'studio.py set "profile.merge.release_branch=main"', "as one pull request for the builder",
                 "Promote once", "Only then change the default branch on GitHub", "git remote set-head origin -a")
        places = [section.index(words) for words in steps]
        self.assertEqual(places, sorted(places), "the order of the steps")

    def test_the_readme_lists_what_a_3_6_0_project_must_change(self):
        # D-071: the 3.7.0 changes a project meets (D-070), before the 3.5.1 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.6.0"), readme.index("## Migrating from 3.5.1"))
        section = readme[readme.index("## Migrating from 3.6.0"):readme.index("## Migrating from 3.5.1")]
        for words in ("claude plugin update product-studio@urjhams", "profile.testing.fast_cmd", "profile.testing.e2e_trigger",
                      "Event and prototype projects change nothing", "planted_bugs.py", "never edits", "Run the review-loop install again",
                      "set profile.testing.fast_cmd=", "A project without the review-loop install"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_5_1_project_must_change(self):
        # D-068: the 3.6.0 changes a project meets, before the 3.5.0 section; the verifier's removal said plainly.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.5.1"), readme.index("## Migrating from 3.5.0"))
        section = readme[readme.index("## Migrating from 3.5.1"):readme.index("## Migrating from 3.5.0")]
        for words in ("claude plugin update product-studio@urjhams", "14 mechanisms are removed", "goes straight to the fixer",
                      "no verifier able to refute it first", "costs a fixer round instead of merging", "Nothing that stacked before now merges",
                      "lens-doubt stays, now of kind safety", "review-loop step 2", "keeps it", "exits 2", "set plan=pro|max",
                      "Measure first", "at any depth", "leading `//`", "Run the review-loop install again", "scaffold.py --dest .",
                      "set state=<the project's state>", "sensitive path", "A project without the review-loop install"):
            self.assertIn(words, section)
        removed = re.search(r"`\.claude/agents/\{([^}]*)\}\.md`", section).group(1).split(",")
        self.assertIn("verifier", removed)
        self.assertNotIn("lens-doubt", removed)

    def test_the_release_checklist_ends_with_the_back_merge_into_dev(self):
        # D-068: the release merges into main never came back to dev, which was 8 merge commits behind by 3.6.0.
        readme = read("README.md")
        checklist = readme[readme.index("### Releasing"):readme.index("## Version 1")]
        steps = re.findall(r"^\d+\. (.*)$", checklist, re.M)
        self.assertGreaterEqual(len(steps), 8)
        for words in ("three manifests", "RELEASED_STUDIO", "tests/test_release.py", "D- entry", "reviewer agent", "3.12 and 3.9",
                      "release pull request from `dev` into `main`", "annotated tag"):
            self.assertTrue(any(words in step for step in steps[:-1]), words)
        self.assertIn("a pull request from `main` into `dev`", steps[-1])
        self.assertIn("never falls behind `main`", steps[-1])

    def test_the_readme_says_a_3_5_0_project_has_nothing_to_do(self):
        # D-062: 3.5.1 changes only how the evals run, before the 3.4.1 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.5.0"), readme.index("## Migrating from 3.4.1"))
        section = readme[readme.index("## Migrating from 3.5.0"):readme.index("## Migrating from 3.4.1")]
        for words in ("changes nothing a project meets", "claude plugin update product-studio@urjhams",
                      "a 3.5.0 project has nothing to do", "D-061"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_4_1_project_must_change(self):
        # D-060: the 3.5.0 changes a project meets, before the 3.4.0 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.4.1"), readme.index("## Migrating from 3.4.0"))
        section = readme[readme.index("## Migrating from 3.4.1"):readme.index("## Migrating from 3.4.0")]
        for words in ("adds no field", "ADRs after the event", "/product-studio:graduate", "Design tool: none.", "Run the review-loop install again",
                      "scaffold.py --dest .", "python3 scripts/studio/studio.py pin", "Do it after the install", "sensitive path",
                      "A pinned project without the review-loop install", "A 3.4.1 project that is not pinned has nothing to do",
                      "follows the next sections as well"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_4_0_project_must_change(self):
        # D-053: the 3.4.1 changes a project meets, before the 3.3.1 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.4.0"), readme.index("## Migrating from 3.3.1"))
        section = readme[readme.index("## Migrating from 3.4.0"):readme.index("## Migrating from 3.3.1")]
        for words in ("adds no field", "/product-studio:graduate", "in its first line", "ADRs", "Run the review-loop install again",
                      "scaffold.py --dest .", "python3 scripts/studio/studio.py pin", "Do it after the install", "sensitive path",
                      "A pinned project without the review-loop install", "A 3.4.0 project that is not pinned has nothing to do",
                      "pinned or not, follows the next section"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_3_1_project_must_change(self):
        # D-047: the 3.4.0 changes a project meets, before the 3.3.0 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.3.1"), readme.index("## Migrating from 3.3.0"))
        section = readme[readme.index("## Migrating from 3.3.1"):readme.index("## Migrating from 3.3.0")]
        for words in ("adds no field", "/product-studio:graduate", "audit-round.md", "Run the review-loop install again", "scaffold.py --dest .",
                      "scripts/studio/studio.py", "python3 scripts/studio/studio.py pin", "Do it after the install", "no skill routing table",
                      "AGENTS.md", "sensitive path", "A project without the review-loop install",
                      "cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py", "then the next one"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_3_0_project_must_change(self):
        # D-036: the 3.3.1 changes a project meets, before the 3.2.0 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.3.0"), readme.index("## Migrating from 3.2.0"))
        section = readme[readme.index("## Migrating from 3.3.0"):readme.index("## Migrating from 3.2.0")]
        for words in ("run the review-loop install again", "scaffold.py --dest . --module templates", "D-034", "D-035",
                      "byte for byte the 3.3.0 file", "scripts/studio/land.py", "lands as a pull request for the builder",
                      "a released copy", "--uninstall", "classic token", "No access", "could not check all of it",
                      "Read-only", "only the token's page", "then the next one"):
            self.assertIn(words, section)

    def test_the_readme_lists_what_a_3_2_0_project_must_change(self):
        # D-032: the 3.3.0 changes a project meets, before the 3.1.0 section.
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.2.0"), readme.index("## Migrating from 3.1.0"))
        section = readme[readme.index("## Migrating from 3.2.0"):readme.index("## Migrating from 3.1.0")]
        for words in ("studio-gate.yml", "git show origin/<integration>:.product-studio/project.json", "ci-gate",
                      "edits nothing while a workflow exists", "auto_on_approve", ".github/**", "routine state",
                      "profile.isolation", "profile.safety_floor", "profile.guardrails", "capabilities.research",
                      "a key added later", "does not parse", "project_change", "no-admin-bypass", "gh pr merge --admin",
                      "Do not allow bypassing the above settings", "Administration permission", "changes only the bundle",
                      "cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py",
                      "matches, byte for byte, a released copy", "the 3.2.0 copy still adds a host", "$'--admin'",
                      "scripts/studio/land.py protection"):
            self.assertIn(words, section)
        # D-032 asserted here that the module never installs studio.py, so the `cp` step was the only refresh. D-034: the
        # install replaces a released copy and keeps an edited one, and `cp` stays the step for an edited copy. The copy is
        # still not one of the module's files, so an uninstall never removes it (test_modules.StudioCopyTests).
        module = json.loads(read("skills/review-loop/templates/module.json"))
        self.assertEqual(module["studio_py"], "../../product-studio/scripts/studio.py")
        self.assertNotIn("scripts/studio/studio.py", [entry["dst"] for entry in module["files"]])
        self.assertIn("A copy that matches no release was edited: the install keeps it", section)
        self.assertIn("It keeps a 2.0.0 copy and prints one line that names it", section)
        older = readme[readme.index("## Migrating from 3.1.0"):readme.index("## Migrating from 3.0.0")]
        self.assertNotIn("auto_on_approve", older)
        self.assertNotIn("git show", older)

    def test_the_readme_lists_what_a_3_1_0_project_must_change(self):
        readme = read("README.md")
        self.assertLess(readme.index("## Migrating from 3.1.0"), readme.index("## Migrating from 3.0.0"))
        section = readme[readme.index("## Migrating from 3.1.0"):readme.index("## Migrating from 3.0.0")]
        for words in ("Licence exception", "Piper", "EUPL, OSL and SSPL", "SPDX", "leverage-map.md", "Spike, Result", "not run yet",
                      "studio-gate.yml"):
            self.assertIn(words, section)

    def test_the_spike_result_is_written_in_the_leverage_map_and_never_in_the_lock(self):
        # D-024: lock.md is an intent file; a lock keeps what was written at lock.
        self.assertIn("- Result: not run yet", read("skills/ideation-lab/templates/lock.md"))
        self.assertIn("Spike, Result", read("README.md"))
        self.assertIn("leverage-map.md, Spike, Result", read("skills/ideation-lab/templates/lock.md"))
        self.assertIn("Its result goes in `leverage-map.md`, never in lock.md.", read("skills/team-forge/references/steps/2-plan-the-lanes.md"))
        self.assertIn("| Result | not run yet |", read("skills/ideation-lab/templates/leverage-map.md"))
        self.assertIn("lock.md keeps", read("skills/ideation-lab/templates/leverage-map.md"))


class ProjectGateTest(unittest.TestCase):
    """D-023: a production project with no CI gets a workflow that fetches the integration branch and runs the gate."""

    def project(self, state: str = "production", branch: str = "") -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.assertEqual(self.studio(root, "init", "Demo", "--state", state, "--plan", "pro").returncode, 0)
        if branch:
            self.assertEqual(self.studio(root, "set", f"profile.merge.integration_branch={branch}").returncode, 0)
        return root

    @staticmethod
    def studio(root: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ROOT / "skills/product-studio/scripts/studio.py"), "--dir", str(root), *args],
                              capture_output=True, text=True)

    def ci_gate(self, root: Path) -> subprocess.CompletedProcess:
        return self.studio(root, "ci-gate", "--template", str(TEMPLATE))

    def test_production_with_no_ci_writes_the_workflow_for_the_projects_integration_branch(self):
        for branch in ("dev", "develop", "release/next"):
            with self.subTest(branch):
                root = self.project(branch=branch if branch != "dev" else "")
                done = self.ci_gate(root)
                self.assertEqual(done.returncode, 0, done.stderr)
                text = (root / WRITTEN).read_text()
                self.assertEqual(gate_problems(text, fetches=True), [])
                self.assertNotIn("{{INTEGRATION_BRANCH}}", text)
                self.assertNotIn("{{RUNS_ON}}", text)
                self.assertIn(f'branches: ["{branch}"]', text)
                self.assertIn(f'"+refs/heads/{branch}:refs/remotes/origin/{branch}"', text)
                self.assertIn("python3 scripts/studio/studio.py licences", text)
                self.assertIn("studio-gate required for " + branch, done.stdout)
                self.assertTrue(text.index("git fetch") < text.index("studio.py licences") < text.index("bash -ec"))
                self.assertEqual(sorted(p.name for p in (root / ".github/workflows").iterdir()), ["studio-gate.yml"])

    def test_a_swift_project_runs_on_macos_and_any_other_on_ubuntu(self):
        for name, runs_on in (("Package.swift", "macos-latest"), ("package.json", "ubuntu-latest")):
            with self.subTest(name):
                root = self.project()
                (root / name).write_text("{}")
                self.assertEqual(self.ci_gate(root).returncode, 0)
                self.assertIn(f"runs-on: {runs_on}\n", (root / WRITTEN).read_text())

    def test_it_writes_nothing_where_a_workflow_or_another_ci_exists_and_prints_the_steps(self):
        cases = (
            ("a .yml workflow", ".github/workflows/ci.yml", "a workflow exists (ci.yml)"),
            ("a .yaml workflow", ".github/workflows/build.yaml", "a workflow exists (build.yaml)"),
            ("an empty workflows folder", ".github/workflows/", "CI is github-actions"),
            ("gitlab", ".gitlab-ci.yml", "CI is other"),
            ("jenkins", "Jenkinsfile", "CI is other"),
        )
        for name, path, said in cases:
            with self.subTest(name):
                root = self.project()
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                if path.endswith("/"):
                    (root / path).mkdir(parents=True)
                else:
                    (root / path).write_text("mine: true\n")
                before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
                done = self.ci_gate(root)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(said, done.stdout)
                self.assertIn("Nothing written and nothing edited", done.stdout)
                self.assertIn("actions/checkout@", done.stdout)
                self.assertIn("studio.py licences", done.stdout)
                self.assertIn('"+refs/heads/dev:refs/remotes/origin/dev"', done.stdout)
                self.assertEqual(("carry their three commands" in done.stdout), said == "CI is other")
                self.assertEqual(sorted(str(p.relative_to(root)) for p in root.rglob("*")), before)
                if not path.endswith("/"):
                    self.assertEqual((root / path).read_text(), "mine: true\n")

    def test_event_and_prototype_get_nothing(self):
        for state in ("event", "prototype"):
            with self.subTest(state):
                root = self.project(state)
                done = self.ci_gate(root)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(f"the state is {state}", done.stdout)
                self.assertFalse((root / ".github").exists())

    def test_a_second_run_changes_nothing(self):
        root = self.project()
        self.ci_gate(root)
        first = (root / WRITTEN).read_text()
        again = self.ci_gate(root)
        self.assertEqual(again.returncode, 0)
        self.assertIn("a workflow exists (studio-gate.yml)", again.stdout)
        self.assertEqual((root / WRITTEN).read_text(), first)
        (root / WRITTEN).write_text("edited by the builder\n")
        self.ci_gate(root)
        self.assertEqual((root / WRITTEN).read_text(), "edited by the builder\n")

    def gate_in_a_scratch_repository(self, remote_test_cmd: str | None, checkout_test_cmd: str) -> subprocess.CompletedProcess:
        """D-027: the workflow's own text, run with bash in a checkout whose project.json differs from the bare remote's."""
        root = self.project()
        self.assertEqual(self.ci_gate(root).returncode, 0)
        remote = root.parent / (root.name + "-remote.git")
        self.addCleanup(shutil.rmtree, remote, True)
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(root)]
        for args in (["init", "-q", "-b", "main"], ["remote", "add", "origin", str(remote)]):
            subprocess.run(git + args, check=True, capture_output=True)
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        if remote_test_cmd is None:
            (root / ".product-studio/project.json").rename(root / "project.json.moved")
        else:
            self.assertEqual(self.studio(root, "set", f"profile.gates.test_cmd={remote_test_cmd}").returncode, 0)
        for args in (["add", "-A"], ["commit", "-q", "-m", "base"], ["push", "-q", "origin", "HEAD:refs/heads/dev"]):
            subprocess.run(git + args, check=True, capture_output=True)
        if remote_test_cmd is None:
            (root / "project.json.moved").rename(root / ".product-studio/project.json")
        self.assertEqual(self.studio(root, "set", f"profile.gates.test_cmd={checkout_test_cmd}").returncode, 0)
        self.assertEqual(self.studio(root, "set", "profile.licences=silent").returncode, 0)
        text = (root / WRITTEN).read_text()
        first = text.split("\n\n  area:")[0]  # the job `fast`
        steps = {s.split("\n", 1)[0]: textwrap.dedent(s.split("run: |\n", 1)[1]) for s in first.split("- name: ")[1:] if "run: |\n" in s}
        for name in ("Fetch the integration branch", "Pick the suites", "The project gate"):
            step = next(v for k, v in steps.items() if k.startswith(name))
            done = subprocess.run(["bash", "-e", "-c", step], cwd=root, capture_output=True, text=True,
                                  env={**os.environ, "GITHUB_OUTPUT": str(root / "output"), "BASE": "dev", "DEFAULT": "main", "BEFORE": ""})
            if name == "Fetch the integration branch" and done.returncode == 0:
                # licences reads the same file: the checkout's silent is gone, the branch's own value is back.
                self.assertNotEqual(self.studio(root, "show", "profile.licences").stdout.strip(), "silent")
            if done.returncode:
                break
        return done

    def test_the_gate_runs_the_commands_of_the_fetched_branch_not_those_of_the_checkout(self):
        for name, remote, checkout, code, said in (
            ("the pull request sets the test command to true", "echo remote-failed; exit 3", "true", 3, "remote-failed"),
            ("both say a passing command", "echo remote-ran", "echo remote-ran", 0, "remote-ran"),
            ("the pull request sets a failing command, the branch passes", "echo remote-ran", "exit 4", 0, "remote-ran"),
            ("the branch has no project file yet", None, "true", 1, "has no .product-studio/project.json"),
        ):
            with self.subTest(name):
                done = self.gate_in_a_scratch_repository(remote, checkout)
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertIn(said, done.stdout)

    def test_the_gate_runs_the_fast_loop_on_pull_requests_and_the_full_suite_by_hand(self):
        # D-070: an older studio.py copy has no testing field, so its error is swallowed and the full suite runs.
        text = TEMPLATE.read_text()
        self.assertIn("workflow_dispatch:", text)
        self.assertIn("show profile.testing.fast_cmd 2>/dev/null || true", text)
        self.assertIn('then bash -ec "$tests"; else bash -ec "${fast:-$tests}"; fi', text)

    def test_each_touched_area_has_its_own_job_and_studio_gate_is_red_unless_all_passed(self):
        text = TEMPLATE.read_text()
        self.assertEqual(re.findall(r"^  ([a-z-]+):$", text.split("\njobs:\n")[1], re.M), ["fast", "area", "studio-gate"])
        self.assertLess(text.index("id: pick"), text.index('bash -ec "$build"'), "picked before the pull request's code runs")
        self.assertIn("needs: [fast, area]\n    if: always()", text)
        self.assertIn("group: studio-gate-${{ github.event.pull_request.number || github.run_id }}\n  cancel-in-progress: true", text, "a branch's run is never cancelled")
        self.assertIn("SHARDS: ${{ matrix.suite.shards }}", text)
        step = textwrap.dedent(text.rsplit("run: |\n", 1)[1])
        for fast, area, code in (("success", "success", 0), ("success", "skipped", 0), ("success", "failure", 1), ("failure", "skipped", 1),
                                 ("success", "cancelled", 1), ("cancelled", "skipped", 1)):
            done = subprocess.run(["bash", "-e", "-c", step], env={**os.environ, "FAST": fast, "AREA": area}, capture_output=True)
            self.assertEqual(done.returncode, code, (fast, area))

    def test_a_draft_runs_the_fast_loop_alone_and_never_reports_the_required_check(self):
        text = TEMPLATE.read_text()
        self.assertIn("types: [opened, synchronize, reopened, ready_for_review]", text)
        self.assertIn("name: ${{ github.event.pull_request.draft && 'studio-gate, draft (fast loop only)' || 'studio-gate' }}", text)
        self.assertLess(text.index('if [ "$DRAFT" = true ]'), text.index("land.py suites"))

    def test_a_remembered_pass_is_an_exact_hit_and_is_saved_only_after_the_suite_passed(self):
        area = TEMPLATE.read_text().split("\n  area:\n")[1].split("\n  studio-gate:\n")[0]
        self.assertNotIn("restore-keys", area)
        self.assertEqual(area.count("key: studio-pass-${{ matrix.suite.key }}-${{ steps.image.outputs.name }}"), 2)
        suite, save = area.index('bash -ec "$SUITE"'), area.index("actions/cache/save@")
        self.assertTrue(area.index("actions/cache/restore@") < suite < area.index("> .studio-pass") < save)
        self.assertNotRegex(area, r"always\(\)|failure\(\)|continue-on-error", "a failed suite ends the job before the save")
        self.assertEqual(area.count("steps.passed.outputs.cache-hit != 'true'"), 2)

    def test_the_printed_steps_keep_licences_before_the_pull_requests_own_commands(self):
        root = self.project()
        (root / ".github/workflows").mkdir(parents=True)
        (root / ".github/workflows/ci.yml").write_text("mine: true\n")
        steps = self.ci_gate(root).stdout
        self.assertTrue(steps.index("git fetch") < steps.index("studio.py licences") < steps.index("bash -ec"))
        self.assertIn("first steps of a job", steps)

    def test_an_unreadable_template_or_an_unwritable_folder_is_one_line_and_exit_2(self):
        root = self.project()
        missing = self.studio(root, "ci-gate", "--template", str(root / "nope.yml"))
        self.assertEqual(missing.returncode, 2)
        self.assertIn("error: ci-gate: cannot read the template", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)
        (root / ".github").write_text("a file\n")
        blocked = self.ci_gate(root)
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("error: ci-gate: cannot write", blocked.stderr)
        self.assertNotIn("Traceback", blocked.stderr)
        self.assertEqual((root / ".github").read_text(), "a file\n")

    def test_a_branch_name_that_is_not_plain_is_refused_before_anything_is_written(self):
        root = self.project()
        (root / ".product-studio/project.json").write_text(
            (root / ".product-studio/project.json").read_text().replace('"integration_branch": "dev"', '"integration_branch": "dev\\"; rm -rf ~; \\""'))
        done = self.ci_gate(root)
        self.assertEqual(done.returncode, 2)
        self.assertIn("not a plain branch name", done.stderr)
        self.assertFalse((root / ".github").exists())


if __name__ == "__main__":
    unittest.main()
