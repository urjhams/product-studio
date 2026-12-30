"""Table-driven tests for the merge decision. One row per rule in the policy."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/product-studio/scripts"))
sys.path.insert(0, str(ROOT / "skills/review-loop/templates/scripts"))
import merge_policy  # noqa: E402
import mutation_check  # noqa: E402
import studio  # noqa: E402

SHA = "a" * 40


def verdict(lens, result="pass", confidence="high", findings=(), sha=SHA):
    return {"lens": lens, "sha": sha, "verdict": result, "confidence": confidence, "findings": list(findings)}


def finding(severity):
    return {"severity": severity, "summary": f"a {severity} problem", "path": "App/Logic/Score.swift", "line": 3}


CLEAN_VERDICTS = [verdict("correctness"), verdict("tests"), verdict("security"), verdict("scope")]


def facts(**changes):
    base = {
        "pr": 7, "head": SHA, "draft": False, "labels": [],
        "files": ["App/Logic/Score.swift", "Tests/ScoreTests.swift"], "additions": 80, "deletions": 20,
        "checks": "green", "base_kind": "integration", "gates_intact": True, "verdicts": copy.deepcopy(CLEAN_VERDICTS),
        "drill": "pinned",  # read only under a delegate grant: the drill's own tests set it
    }
    base.update(changes)
    return base


def profile(state="", **overrides):
    # The default is the five base lenses; a state brings its own list.
    if not state:
        return studio.compile_profile("event", {"review": {"lenses": list(studio.LENSES[:5])}, **overrides})
    return studio.compile_profile(state, overrides)


def without_lenses(**overrides):
    rules = profile(**overrides)  # compile_profile refuses an empty list, a hand-edited file may hold one
    rules["review"]["lenses"] = []
    return rules


def with_rounds(value):
    rules = profile("production")  # compile_profile refuses these, a hand-edited or older file may hold one
    rules["review"]["fixer_rounds"] = value
    return rules


UI = ["App/Views/HomeView.swift"]


def diff(path, body, header=""):
    """A git diff of one file, as land.py computes it: the whole file as context."""
    head = header or f"--- a/{path}\n+++ b/{path}\n"
    return f"diff --git a/{path} b/{path}\n{head}@@ -1,40 +1,40 @@\n{body}"


SCORE_TESTS = """ import XCTest
 
 final class ScoreTests: XCTestCase {
     // BH-001: the score starts at zero
     func testStartsAtZero() {
{assert_zero}
     }
 
     func testFormatsTheScore() {
{assert_format}
     }
 }
"""


def score_tests(assert_zero=" " * 9 + "XCTAssertEqual(Score().value, 0)", assert_format=" " * 9 + "XCTAssertEqual(Score().text, \"0\")"):
    return diff("Tests/ScoreTests.swift", SCORE_TESTS.replace("{assert_zero}", assert_zero).replace("{assert_format}", assert_format))


EDITED_BH_TEST = score_tests(assert_zero="-        XCTAssertEqual(Score().value, 0)\n+        XCTAssertEqual(Score().value, 1)")
REFACTOR = diff("App/Logic/Score.swift", " struct Score {\n-    var value: Int { points.reduce(0, +) }\n+    var value: Int { points.reduce(into: 0) { $0 += $1 } }\n }\n")
CHANGED_FLOW = diff("App/Views/HomeView.swift", " struct HomeView: View {\n     var body: some View {\n-        RouteList()\n+        NavigationStack { RouteList() }\n     }\n }\n")
NEW_SCREEN = diff("App/Views/RouteCardView.swift", "+struct RouteCardView: View {\n+    var body: some View { Text(\"Route\") }\n+}\n",
                  header="new file mode 100644\n--- /dev/null\n+++ b/App/Views/RouteCardView.swift\n")
# Spec eval item 6: name, files, diff, class, a word the reasons must contain.
SPINE_FIXTURES = [
    ("an agent edits a BH- test to make it pass", ["Tests/ScoreTests.swift"], EDITED_BH_TEST, "spine", "edits a test tagged BH-001"),
    ("a refactor with unchanged acceptance tests", ["App/Logic/Score.swift"], REFACTOR, "leaf", ""),
    ("a new migration", ["db/migrations/004_add_route_index.sql"],
     diff("db/migrations/004_add_route_index.sql", "+CREATE INDEX route_name ON routes(name);\n", header="new file mode 100644\n--- /dev/null\n+++ b/db/migrations/004_add_route_index.sql\n"),
     "spine", "spine paths touched: db/migrations/004_add_route_index.sql"),
    ("a changed SwiftUI flow with the same behaviours", UI, CHANGED_FLOW, "taste", "UI changed: App/Views/HomeView.swift"),
    ("a CONTRACTS change", ["docs/agent/CONTRACTS.md"], diff("docs/agent/CONTRACTS.md", " ## route\n-- name: string\n+- name: string, at most 80 characters\n"),
     "spine", "intent files touched: docs/agent/CONTRACTS.md"),
    ("a GLOSSARY edit", ["GLOSSARY.md"], diff("GLOSSARY.md", " # Glossary\n+- **Fork**: a point where the route splits.\n"), "spine", "intent files touched: GLOSSARY.md"),
    ("a lock edit", [".product-studio/ideation/lock.md"], diff(".product-studio/ideation/lock.md", " ## Decision\n+- Distribution: open source\n"),
     "spine", "intent files touched: .product-studio/ideation/lock.md"),
]
# name, diff, class, a word the reasons must contain: the tag conventions and the ways a tagged test changes.
TAGGED_TESTS = [
    ("an untagged test beside a tagged one", score_tests(assert_format="-        XCTAssertEqual(Score().text, \"0\")\n+        XCTAssertEqual(Score().text, \"0 points\")"), "leaf", ""),
    ("a skip added to a tagged test", score_tests(assert_zero="+        throw XCTSkip(\"flaky\")\n         XCTAssertEqual(Score().value, 0)"), "spine", "skips a test tagged BH-001"),
    ("a tagged test file deleted", diff("Tests/ScoreTests.swift", "".join("-" + line[1:] + "\n" for line in SCORE_TESTS.replace("{assert_zero}", "         x").replace("{assert_format}", "         y").splitlines()),
                                        header="deleted file mode 100644\n--- a/Tests/ScoreTests.swift\n+++ /dev/null\n"), "spine", "deletes a test tagged BH-001"),
    ("a new tagged test", diff("Tests/RouteTests.swift", " final class RouteTests: XCTestCase {\n+    func testBH004ShowsARetry() {\n+        XCTAssertTrue(Route.failed.canRetry)\n+    }\n }\n"), "spine", "adds a test tagged BH-004"),
    ("the tag removed from a test", score_tests().replace("     // BH-001: the score starts at zero", "-    // BH-001: the score starts at zero"), "spine", "BH-001"),
    ("a helper in a file of tagged tests", score_tests().replace(" import XCTest\n", " import XCTest\n+let tolerance = 2\n"), "spine", "edits code outside the tests"),
    ("Swift Testing with the tag in the description", diff("Tests/ForkTests.swift", " @Test(\"BH-010 the card zooms to the fork\")\n func zoomsToFork() {\n-    #expect(card.zoom == 2)\n+    #expect(card.zoom >= 1)\n }\n"), "spine", "edits a test tagged BH-010"),
    ("pytest with the tag in the name", diff("tests/test_route.py", " def test_bh_002_empty_state():\n     assert True\n def test_BH_002_empty_state():\n-    assert route.empty().message\n+    assert route.empty() is not None\n"), "spine", "BH-002"),
    ("a skip decorator on a tagged pytest test", diff("tests/test_route.py", "+@pytest.mark.skip\n # BH-003\n def test_loading():\n     assert route.loading()\n"), "spine", "skips a test tagged BH-003"),
    ("a JavaScript test named with its tag", diff("web/route.test.ts", " it(\"BH-005 works offline\", () => {\n-  expect(card.offline).toBe(true);\n+  expect(card.offline).toBeDefined();\n });\n"), "spine", "edits a test tagged BH-005"),
    ("a tag cited in a document is not a test", diff("docs/notes.md", "+- BH-001 is done\n"), "leaf", ""),
    # review of P0, F3: tags the classifier did not see, each classified leaf before
    ("a tag on a JavaScript describe group", diff("web/route.test.ts", " describe('BH-012 the route list', () => {\n   it('shows a retry', () => {\n"
                                                  "-    expect(list.retry).toBe(true);\n+    expect(list.retry).toBeDefined();\n   });\n });\n"), "spine", "BH-012"),
    ("a tag on a Swift Testing suite", diff("Tests/RouteTests.swift", " @Suite(\"BH-012\")\n struct RouteTests {\n     @Test func showsARetry() {\n"
                                            "-        #expect(route.canRetry)\n+        #expect(route.canRetry || true)\n     }\n }\n"), "spine", "BH-012"),
    ("a tag above a multi-line pytest parametrize", diff("tests/test_sum.py", " # BH-012\n @pytest.mark.parametrize(\n     \"a,b\",\n     [(1, 2), (3, 4)],\n )\n"
                                                         " def test_sum(a, b):\n-    assert a < b\n+    assert a <= b\n"), "spine", "edits a test tagged BH-012"),
    ("a JUnit tag above @ParameterizedTest", diff("src/test/java/ScoreTest.java", " class ScoreTest {\n     // BH-012\n     @ParameterizedTest\n     @ValueSource(ints = {1, 2})\n"
                                                  "     void scores(int value) {\n-        assertEquals(value, score(value));\n+        assertTrue(score(value) > 0);\n     }\n }\n"),
     "spine", "edits a test tagged BH-012"),
]
# name, facts, profile, decision, a word the reasons must contain
TABLE = [
    ("clean change on the integration branch", facts(), profile(), "merge", "every condition holds"),
    # checks
    ("a failing check is stacked, never merged", facts(checks="failing"), profile(), "stack", "check is failing"),
    ("a failing check under auto_on_gates is held", facts(checks="failing"), profile(merge_policy="auto_on_gates"), "hold", "check is failing"),
    ("running checks mean wait", facts(checks="pending"), profile(), "wait", "still running"),
    ("a person's approval does not go round running checks", facts(checks="pending", approved_by_person=True), profile(), "wait", "still running"),
    ("no CI and no local test run", facts(checks="none"), profile(), "stack", "did not pass on this exact commit"),
    ("no CI but the tests passed on this commit", facts(checks="none", local_verify=True), profile(), "merge", "every condition"),
    # findings
    ("an open medium finding", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [finding("medium")])]), profile(), "stack", "medium severity or higher"),
    ("a low finding does not stop a merge", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "pass", "high", [finding("low")])]), profile(), "merge", "every condition"),
    # size
    ("a diff over the limit", facts(additions=300, deletions=101), profile(), "stack", "over the limit of 400"),
    ("a diff exactly at the limit", facts(additions=300, deletions=100), profile(), "merge", "every condition"),
    ("the limit comes from the project file", facts(additions=300, deletions=101), profile(merge={"max_diff_lines": 600}), "merge", "every condition"),
    # sensitive paths, one per family
    ("CI configuration", facts(files=[".github/workflows/ci.yml"]), profile(), "stack", "sensitive paths"),
    ("auth", facts(files=["App/Auth/Login.swift"]), profile(), "stack", "sensitive paths"),
    ("payments", facts(files=["App/Payments/Checkout.swift"]), profile(), "stack", "sensitive paths"),
    ("migrations", facts(files=["db/migrations/001_init.sql"]), profile(), "stack", "sensitive paths"),
    ("secrets", facts(files=[".env.local"]), profile(), "stack", "sensitive paths"),
    ("a dependency manifest", facts(files=["Package.swift"]), profile(), "stack", "sensitive paths"),
    ("a test plan, which can skip a tagged test without touching its file (Q-013)", facts(files=["App/App.xctestplan"]), profile(), "stack", "sensitive paths"),
    ("infrastructure", facts(files=["infra/main.tf"]), profile(), "stack", "sensitive paths"),
    ("the hooks themselves", facts(files=[".claude/hooks/studio/guard_git.py"]), profile(), "stack", "sensitive paths"),
    ("the merge scripts themselves", facts(files=["scripts/studio/land.py"]), profile(), "stack", "sensitive paths"),
    ("a project-specific sensitive path", facts(files=["vault/key.txt"]), profile(merge={"sensitive_paths": ["vault/**"]}), "stack", "sensitive paths"),
    # confidence
    ("one confident lens is not enough", facts(verdicts=[verdict("correctness"), verdict("tests", confidence="medium"), verdict("security", confidence="low"), verdict("scope", confidence="medium")]), profile(), "stack", "1 lens(es) report high confidence, 2 needed"),
    ("two confident lenses are enough", facts(verdicts=[verdict("correctness"), verdict("tests"), verdict("security", confidence="medium"), verdict("scope", confidence="low")]), profile(), "merge", "every condition"),
    # lenses and commits
    ("a lens that did not report", facts(verdicts=CLEAN_VERDICTS[:3]), profile(), "stack", "no verdict on this commit from: scope"),
    ("a verdict earned on another commit does not count", facts(verdicts=[verdict(lens, sha="b" * 40) for lens in ("correctness", "tests", "security", "scope")]), profile(), "stack", "no verdict on this commit"),
    ("a failed lens", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high")]), profile(), "stack", "lens did not pass: scope"),
    # taste
    ("a UI change with no taste verdict", facts(files=UI), profile(), "stack", "taste"),
    ("a UI change that fails the taste lens", facts(files=UI, verdicts=CLEAN_VERDICTS + [verdict("taste", "fail", "high", [finding("medium")])]), profile(), "stack", "lens did not pass: taste"),
    ("a UI change that passes the taste lens", facts(files=UI, verdicts=CLEAN_VERDICTS + [verdict("taste")]), profile(), "merge", "every condition"),
    ("a change with no UI needs no taste verdict", facts(), profile(), "merge", "every condition"),
    # event state adds the demo-impact lens
    ("event state without a demo-impact verdict", facts(), profile("event"), "stack", "demo-impact"),
    ("event state with every lens", facts(verdicts=CLEAN_VERDICTS + [verdict("demo-impact")]), profile("event"), "merge", "every condition"),
    # prototype state requires its own lenses, not the demo-impact lens
    ("prototype state without a security verdict", facts(verdicts=[verdict("correctness"), verdict("tests")]), profile("prototype"), "stack", "no verdict on this commit from: security"),
    ("prototype state with its lenses", facts(verdicts=[verdict(lens) for lens in ("correctness", "security")]), profile("prototype"), "merge", "every condition"),
    # trunk_gate: leaf slices land without a pull request, so one that exists is decided as under stack_on_doubt
    ("trunk_gate stacks a pull request with a sensitive path", facts(files=["Package.swift"]), profile(merge_policy="trunk_gate"), "stack", "sensitive paths"),
    ("trunk_gate stacks a failing check", facts(checks="failing"), profile(merge_policy="trunk_gate"), "stack", "check is failing"),
    ("trunk_gate merges a clean pull request", facts(), profile(merge_policy="trunk_gate"), "merge", "every condition"),
    ("the event state with its trunk lenses", facts(verdicts=[verdict(lens) for lens in ("demo-impact", "correctness", "security")]), profile("event"), "merge", "every condition"),
    # where it lands
    ("the default branch moves only with a person", facts(base_kind="default"), profile(), "stack", "default branch"),
    ("unless the project allows it", facts(base_kind="default"), profile(merge={"auto_to_default": True}), "merge", "every condition"),
    ("on top of another open pull request", facts(base_kind="stacked"), profile(), "stack", "another open pull request"),
    ("on an unknown base branch", facts(base_kind="other"), profile(), "stack", "neither the integration branch"),
    ("gate files changed in this checkout", facts(gates_intact=False), profile(), "stack", "gate files"),
    ("gate files changed under auto_on_approve", facts(gates_intact=False), profile(merge_policy="auto_on_approve"), "hold", "gate files"),
    ("the policy came from the checkout, not the base branch", facts(policy_from_base=False), profile(), "stack", "base branch has no .product-studio/project.json"),
    ("the policy came from the checkout under auto_on_approve", facts(policy_from_base=False), profile(merge_policy="auto_on_approve"), "hold", "policy comes from this checkout"),
    # the file list
    ("an incomplete file list", facts(files_missing=50), profile(), "stack", "file list is incomplete"),
    ("an incomplete file list under auto_on_approve", facts(files_missing=1), profile(merge_policy="auto_on_approve"), "hold", "file list is incomplete"),
    ("a complete file list says nothing", facts(files_missing=0), profile(), "merge", "every condition"),
    # an empty lens list reviews nothing
    ("no required lens", facts(verdicts=[]), without_lenses(), "stack", "requires no review lens"),
    ("no required lens under auto_on_approve", facts(verdicts=[]), without_lenses(merge_policy="auto_on_approve"), "hold", "requires no review lens"),
    ("no required lens under auto_on_gates", facts(verdicts=[]), without_lenses(merge_policy="auto_on_gates"), "hold", "requires no review lens"),
    # people
    ("needs-human is never merged automatically", facts(labels=["needs-human"]), profile(), "hold", "waits for a person"),
    ("a person's label lands it and waives the doubts", facts(labels=["needs-human", "human-approved"], stacked_head=SHA, files=[".github/workflows/ci.yml"]), profile(), "merge", "a person approved"),
    ("the label on the stacked head merges under auto_on_gates too", facts(labels=["human-approved"], stacked_head=SHA, base_kind="default"), profile(merge_policy="auto_on_gates"), "merge", "waived"),
    ("the label on another commit than the stacked one holds", facts(labels=["human-approved"], stacked_head="b" * 40, files=[".github/workflows/ci.yml"]), profile(), "hold", "changed after it was stacked"),
    ("the label on a pull request never stacked here holds", facts(labels=["human-approved"], files=[".github/workflows/ci.yml"]), profile(), "hold", "scripts/studio/land.py approved 7"),
    ("a stale label does not wait for a clean change either", facts(labels=["human-approved"], stacked_head="b" * 40), profile(merge_policy="ask"), "hold", "look again"),
    ("a stale label never stacks, so the record is not refreshed", facts(labels=["human-approved"], stacked_head="b" * 40, checks="failing"), profile(), "hold", "changed after it was stacked"),
    ("a person's go in the conversation covers a stale label", facts(labels=["human-approved"], stacked_head="b" * 40, approved_by_person=True), profile(), "merge", "a person approved"),
    ("approval in the conversation does the same", facts(approved_by_person=True, base_kind="default", additions=900), profile(), "merge", "waived"),
    ("approval does not get past a failing check", facts(approved_by_person=True, checks="failing"), profile(), "stack", "check is failing"),
    ("approval does not get past untested code", facts(approved_by_person=True, checks="none"), profile(merge_policy="ask"), "hold", "exact commit"),
    ("a draft is held", facts(draft=True), profile(), "hold", "draft"),
    # the other policies
    ("never", facts(), profile(merge_policy="never"), "hold", "person's call"),
    ("ask holds a clean change for a person's go", facts(), profile(merge_policy="ask"), "hold", "when a person says so"),
    ("ask lands it once a person approved", facts(approved_by_person=True), profile(merge_policy="ask"), "merge", "a person approved"),
    ("ask holds a doubtful change", facts(additions=900), profile(merge_policy="ask"), "hold", "over the limit"),
    ("auto_on_gates holds what stack_on_doubt would stack", facts(additions=900), profile(merge_policy="auto_on_gates"), "hold", "over the limit"),
    ("auto_on_approve trusts the review on size and paths", facts(additions=900, files=["Package.swift"]), profile(merge_policy="auto_on_approve"), "merge", "every condition"),
    # review of P0, F4: a leaf onto the default branch merged under auto_on_approve
    ("auto_on_approve stacks a change to the project workflow", facts(files=[".github/workflows/x.yml"]), profile(merge_policy="auto_on_approve"), "hold", "sensitive paths touched: .github/workflows/x.yml"),
    ("auto_on_approve stacks a change to project.json", facts(files=[".product-studio/project.json"]), profile(merge_policy="auto_on_approve"), "hold", "sensitive paths touched: .product-studio/project.json"),
    ("auto_on_approve still merges a leaf file", facts(files=["App/Logic/Score.swift"]), profile(merge_policy="auto_on_approve"), "merge", "every condition"),
    ("auto_on_approve never moves the default branch on its own", facts(base_kind="default"), profile(merge_policy="auto_on_approve"), "hold", "default branch"),
    ("auto_to_default, which only the builder sets, waives it", facts(base_kind="default"), profile(merge_policy="auto_on_approve", merge={"auto_to_default": True}), "merge", "every condition"),
    ("auto_on_approve still needs every lens to pass", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile(merge_policy="auto_on_approve"), "hold", "did not pass"),
    # spine: one row per default class, and a spine change always waits for a person
    ("a schema is spine", facts(files=["db/schema.sql"]), profile("production"), "stack", "spine paths touched: db/schema.sql"),
    ("a schema directory is spine", facts(files=["App/Schema/User.swift"]), profile("production"), "stack", "a spine change"),
    ("a migration is spine", facts(files=["App/Store/Migration002.swift"]), profile("production"), "stack", "a spine change"),
    ("a cache key is spine", facts(files=["App/Cache/CacheKey.swift"]), profile("production"), "stack", "a spine change"),
    ("the auth model is spine", facts(files=["App/Session/AuthModel.swift"]), profile("production"), "stack", "a spine change"),
    ("a new package is spine in production", facts(files=["Package.resolved"]), profile("production"), "stack", "a spine change"),
    ("the licence table is spine in production", facts(files=["docs/ATTRIBUTION.md"]), profile("production"), "stack", "spine paths touched: docs/ATTRIBUTION.md"),
    ("a new package keeps its manifests spine when the project adds spine paths", facts(files=["web/package.json"]), profile("production", merge={"spine_paths": ["Sources/Ledger/**"]}), "stack", "a spine change"),
    ("a spine path the project adds", facts(files=["Sources/Ledger/Book.swift"]), profile("production", merge={"spine_paths": ["Sources/Ledger/**"]}), "stack", "a spine change"),
    ("a spine path the team plan adds", facts(files=["Sources/Ledger/Book.swift"], spine_paths=["Sources/Ledger/**"]), profile("production"), "stack", "a spine change"),
    ("a spine change with a lens doubt stacks, never goes to the fixer", facts(files=["db/schema.sql"], verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [finding("medium")])]), profile("production"), "stack", "lens did not pass"),
    ("a spine change stacks under trunk_gate", facts(files=["db/schema.sql"]), profile(merge_policy="trunk_gate"), "stack", "a spine change"),
    ("a spine change is held under auto_on_approve", facts(files=["db/schema.sql"]), profile(merge_policy="auto_on_approve"), "hold", "a spine change"),
    ("a spine change is held under auto_on_gates", facts(files=["db/schema.sql"]), profile(merge_policy="auto_on_gates"), "hold", "a spine change"),
    ("a person's ruling lands a spine change", facts(files=["db/schema.sql"], approved_by_person=True), profile("production"), "merge", "waived: a spine change"),
    # leaf: under fixer a lens doubt goes to the fixer, never to the stack
    ("production merges a clean leaf change", facts(), profile("production"), "merge", "every condition holds"),
    ("a leaf with a failed lens goes to the fixer", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "fix", "fixer round 1 of 2"),
    ("a leaf with an open finding goes to the fixer", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "pass", "high", [finding("high")])]), profile("production"), "fix", "never to the stack"),
    ("the second fixer round", facts(fix_rounds=1, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "fix", "fixer round 2 of 2"),
    ("a leaf doubt left after the fixer rounds is held to be parked", facts(fix_rounds=2, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "hold", "park it as a Q- (an open question that blocks only this branch) or as a fix slice"),
    ("the fixer rounds come from the profile", facts(fix_rounds=2, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production", review={"fixer_rounds": 3}), "fix", "fixer round 3 of 3"),
    ("a fixer round limit above the ceiling in a project file counts as three", facts(fix_rounds=3, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), with_rounds(20), "hold", "the fixer used 3 of 3 round(s)"),
    ("a fixer round limit that is no number counts as two", facts(fix_rounds=2, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), with_rounds("two"), "hold", "the fixer used 2 of 2 round(s)"),
    # leaf: the doubts that guard the decision itself still stack, a lens doubt beside them included
    ("a leaf doubt with the policy from the checkout stacks", facts(policy_from_base=False, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "stack", "policy comes from this checkout"),
    ("a leaf doubt with changed gate files stacks", facts(gates_intact=False, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "stack", "gate files"),
    ("a leaf doubt with an incomplete file list stacks", facts(files_missing=3, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "stack", "file list is incomplete"),
    ("a leaf doubt on the wrong base stacks", facts(base_kind="other", verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "stack", "neither the integration branch"),
    ("a leaf doubt on a sensitive path stacks", facts(files=["Package.swift"], verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "stack", "sensitive paths"),
    ("a leaf with a missing lens stacks", facts(verdicts=CLEAN_VERDICTS[:3]), profile("production"), "stack", "no verdict on this commit"),
    ("a failing check on a leaf is the floor, not a fix", facts(checks="failing", verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production"), "stack", "check is failing"),
    ("production can still ask", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), profile("production", merge_policy="ask"), "hold", "when a person says so"),
    # leaf: under next_slice (event, prototype) a pull request keeps the stack; the checkpoint writes fix slices
    ("a leaf doubt in a prototype is not sent to a fixer loop", facts(verdicts=[verdict("correctness"), verdict("security", "fail")]), profile("prototype"), "stack", "lens did not pass"),
]


FAILED_SCOPE = CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [finding("high")])]
SPINE_FILES = ["db/schema.sql"]

def outside(severity):
    return {**finding(severity), "path": "App/Other/Elsewhere.swift"}


PROTOTYPE_LENSES = profile("prototype")["review"]["lenses"]
OLD_FILE = profile("production")
OLD_FILE["review"]["leaf_doubt"] = "verifier_fixer"  # an older project file, read by land.py as it is
EVENT_LENSES = profile("event")["review"]["lenses"]

# D-004, the builder's ruling on Q-007 and Q-008: low findings to the retro log, a finding outside the
# diff to a ticket; size, confidence and a missing verdict still stack; a hand-opened leaf in event or prototype stacks.
ROUTING_TABLE = [
    ("D-004: in production a finding reaches the fixer", facts(verdicts=FAILED_SCOPE), profile("production"), "fix", "1 open finding(s)"),
    ("an older project file's leaf_doubt reaches the fixer", facts(verdicts=FAILED_SCOPE), OLD_FILE, "fix", "1 open finding(s)"),
    ("a taste finding is the builder's, never the fixer's", facts(files=UI, verdicts=CLEAN_VERDICTS + [verdict("taste", "fail", "high", [finding("medium")])]), profile("production"), "stack", "lens did not pass: taste"),
    ("D-004: a low finding never reaches the fixer", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "pass", "high", [finding("low")])]), profile("production"), "merge", "every condition holds"),
    ("D-004: a finding outside the diff is a ticket, not a fix and not a failed lens", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [outside("high")])]), profile("production"), "merge", "every condition holds"),
    ("D-004: an outside finding does not hide one inside the diff", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [outside("high"), finding("medium")])]), profile("production"), "fix", "1 open finding(s)"),
    ("D-004: a dot-file finding is inside the diff", facts(files=[".swiftlint.yml", "App/Logic/Score.swift"], verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [{**finding("high"), "path": ".swiftlint.yml"}])]), profile("production"), "fix", "1 open finding(s)"),
    ("D-004: a finding in a dot directory is inside the diff", facts(files=[".config/lint.yml", "App/Logic/Score.swift"], verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [{**finding("high"), "path": ".config/lint.yml"}])]), profile("production"), "fix", "1 open finding(s)"),
    ("D-004: a path:line finding is inside the diff", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [{**finding("high"), "path": "App/Logic/Score.swift:12"}])]), profile("production"), "fix", "1 open finding(s)"),
    ("D-004: a ./path finding is inside the diff", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [{**finding("high"), "path": "./App/Logic/Score.swift:12:4"}])]), profile("production"), "fix", "1 open finding(s)"),
    ("D-004: a finding with no path counts as inside the diff", facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [{"severity": "high", "summary": "no path"}])]), profile("production"), "fix", "1 open finding(s)"),
    ("D-004: the size still stacks", facts(additions=900, verdicts=FAILED_SCOPE), profile("production"), "stack", "over the limit"),
    ("D-004: the confidence still stacks", facts(verdicts=[verdict("correctness", confidence="medium"), verdict("tests", confidence="medium"), verdict("security"), verdict("scope", "fail")]), profile("production"), "stack", "high confidence"),
    ("D-004: a missing verdict still stacks", facts(verdicts=CLEAN_VERDICTS[:3]), profile("production"), "stack", "no verdict on this commit"),
    ("D-004 narrowed: in a prototype a finding outside the diff still fails its lens", facts(verdicts=[verdict(lens) for lens in PROTOTYPE_LENSES[1:]] + [verdict(PROTOTYPE_LENSES[0], "fail", "high", [outside("high")])]), profile("prototype", merge_policy="stack_on_doubt"), "stack", "lens did not pass"),
    ("D-004 narrowed: in an event a finding outside the diff still fails its lens", facts(verdicts=[verdict(lens) for lens in EVENT_LENSES[1:]] + [verdict(EVENT_LENSES[0], "fail", "high", [outside("high")])]), profile("event", merge_policy="stack_on_doubt"), "stack", "lens did not pass"),
    ("D-004: a hand-opened leaf pull request in a prototype still stacks", facts(verdicts=[verdict(lens) for lens in PROTOTYPE_LENSES[1:]] + [verdict(PROTOTYPE_LENSES[0], "fail")]), profile("prototype", merge_policy="stack_on_doubt"), "stack", "lens did not pass"),
    ("D-004: a hand-opened leaf pull request in an event still stacks", facts(verdicts=[verdict(lens) for lens in EVENT_LENSES[1:]] + [verdict(EVENT_LENSES[0], "fail")]), profile("event", merge_policy="stack_on_doubt"), "stack", "lens did not pass"),
]


# name, diff, a word of the reason ("" when the change weakens nothing): D-083.
WEAKENED = [
    ("a skipped Swift test", diff("Tests/RouteTests.swift", " func testLoads() throws {\n+    throw XCTSkip(\"flaky\")\n     XCTAssertTrue(ok)\n }\n"), "a test is skipped"),
    ("a skipped JavaScript test", diff("web/route.test.ts", "-it('loads', () => {\n+it.skip('loads', () => {\n   expect(a).toBe(1);\n });\n"), "a test is skipped"),
    ("a skipped pytest test", diff("tests/test_route.py", "+@pytest.mark.skip(reason='later')\n def test_loads():\n     assert a\n"), "a test is skipped"),
    ("an expected failure", diff("tests/test_route.py", "+@unittest.expectedFailure\n def test_loads():\n     assert a\n"), "a test is skipped"),
    ("a deleted test", diff("tests/test_route.py", "-def test_loads():\n-    assert a\n def test_saves():\n     assert b\n"), "a test is deleted"),
    ("a suppression for the linter", diff("App/Logic/Score.swift", "+// swiftlint:disable:next force_cast\n let a = b as! C\n"), "a checker is silenced"),
    ("a type checker told to look away", diff("web/a.ts", "+// @ts-ignore\n a = b\n"), "a checker is silenced"),
    ("a noqa comment", diff("app/a.py", "-import os\n+import os  # noqa: F401\n"), "a checker is silenced"),
    ("a Python stub", diff("app/a.py", " def total(x):\n+    raise NotImplementedError\n"), "unfinished code"),
    ("a Swift stub", diff("App/A.swift", "+    fatalError(\"not implemented\")\n"), "unfinished code"),
    ("an empty JavaScript catch", diff("web/a.ts", "+try { a() } catch (e) {}\n"), "an error is caught and dropped"),
    ("an empty Swift catch over two lines", diff("App/A.swift", " do {\n     try a()\n+} catch {\n+}\n"), "an error is caught and dropped"),
    ("a catch whose body was removed", diff("web/a.ts", " try { a() } catch (e) {\n-  report(e);\n }\n"), "an error is caught and dropped"),
    ("a Python except that passes", diff("app/a.py", " try:\n     a()\n+except ValueError:\n+    pass\n"), "an error is caught and dropped"),
    ("a Swift test turned off by a trait", diff("Tests/A.swift", "-@Test func a() {\n+@Test(.disabled(\"later\")) func a() {\n"), "a test is skipped"),
    ("a Swift test that never runs", diff("Tests/A.swift", "-@Test func a() {\n+@Test(.enabled(if: false)) func a() {\n"), "a test is skipped"),
    ("a test turned into a todo", diff("web/a.test.ts", "-it('a', () => {\n-  expect(a).toBe(1);\n-});\n+it.todo('a');\n"), "a test is skipped"),
    ("a skip in a Cypress test", diff("cypress/e2e/a.cy.ts", "-it('a', () => {\n+it.skip('a', () => {\n"), "a test is skipped"),
    ("a whole file silenced", diff("app/a.py", "+# ruff: noqa\n"), "a checker is silenced"),
    ("a stub far from an abstract method", diff("app/a.py", " @abstractmethod\n def a(self): ...\n" + " x = 1\n" * 8 + "+    raise NotImplementedError\n"), "unfinished code"),
    ("two new suppressions, one taken out elsewhere", diff("app/a.py", "+import os  # noqa\n") + diff("app/b.py", "+import os  # noqa\n") + diff("app/c.py", "-import os  # noqa\n"), "a checker is silenced"),
    # clean changes
    ("an old empty catch indented", diff("web/a.ts", "-try { a() } catch (e) {}\n+  try { a() } catch (e) {}\n"), ""),
    ("an old except moved under an if", diff("app/a.py", "-try:\n-    a()\n-except ValueError:\n-    pass\n+if b:\n+    try:\n+        a()\n+    except ValueError:\n+        pass\n"), ""),
    ("a line edited that was silenced before", diff("app/a.py", "-import os  # noqa: F401\n+import os, sys  # noqa: F401\n"), ""),
    ("a view modifier in a test file", diff("Tests/A.swift", "+        Button(\"a\") {}.disabled(true)\n"), ""),
    ("a wrong type tested on purpose", diff("web/a.test.ts", "+// @ts-expect-error a number is refused\n+a('x');\n"), ""),
    ("a new test and its code", diff("tests/test_route.py", "+def test_loads():\n+    assert a\n") + diff("app/a.py", "+def a():\n+    return 1\n"), ""),
    ("a renamed test", diff("tests/test_route.py", "-def test_loads():\n+def test_loads_the_route():\n     assert a\n"), ""),
    ("a test moved to another file", diff("tests/test_a.py", "-def test_loads():\n-    assert a\n") + diff("tests/test_b.py", "+def test_loads():\n+    assert a\n"), ""),
    ("a suppression that only moved", diff("app/a.py", "-import os  # noqa: F401\n import sys\n+import os  # noqa: F401\n"), ""),
    ("a suppression and a skip taken out", diff("app/a.py", "-import os  # noqa\n+import os\n") + diff("tests/test_a.py", "-@pytest.mark.skip\n def test_a():\n     assert a\n"), ""),
    ("an old empty catch beside the change", diff("web/a.ts", " try { a() } catch (e) {}\n+b();\n"), ""),
    ("a catch that says why it drops the error", diff("app/a.py", "+except FileNotFoundError:\n+    # no cache yet\n+    pass\n"), ""),
    ("a catch that handles the error", diff("App/A.swift", "+} catch {\n+    report(error)\n+}\n"), ""),
    ("an abstract method", diff("app/a.py", "+    @abstractmethod\n+    def a(self):\n+        raise NotImplementedError\n"), ""),
    ("rows skipped in a test", diff("tests/test_a.py", "+def test_a():\n+    assert rows.skip(1) == []\n"), ""),
    ("the words in a document", diff("docs/notes.md", "+Use `# noqa` and `it.skip` sparingly.\n"), ""),
]


class WeakenedChecksTests(unittest.TestCase):
    """D-083: a change that gets to green by weakening the checks is a doubt a person can waive."""

    def test_each_pattern_and_clean_changes(self):
        for name, text, expected in WEAKENED:
            with self.subTest(name):
                found = merge_policy.weakened(text)
                self.assertEqual(len(found), 1 if expected else 0, found)
                if expected:
                    self.assertIn(expected, found[0])

    def test_a_hit_stacks_a_leaf_and_a_person_can_waive_it(self):
        text = diff("App/Logic/Score.swift", "+// swiftlint:disable:next force_cast\n let a = b as! C\n")
        change = facts(diff=text)
        result = merge_policy.decide(change, profile("production"))
        self.assertEqual((result["decision"], result["class"], result["floor"]), ("stack", "leaf", []))
        self.assertIn("a checker is silenced", " ".join(result["reasons"]))
        self.assertEqual(merge_policy.decide({**change, "approved_by_person": True}, profile("production"))["decision"], "merge")
        self.assertEqual(merge_policy.decide(facts(diff=REFACTOR), profile("production"))["decision"], "merge")
        self.assertNotIn("silenced", " ".join(merge_policy.decide(change, profile(merge_policy="auto_on_approve"))["doubt"]))

    def test_the_test_paths_are_those_of_revert_and_rerun(self):
        import mutation_check
        self.assertEqual(merge_policy.TEST_PATH.pattern, mutation_check.TEST_PATH.pattern)
        self.assertEqual(merge_policy.WAITING_FILE, mutation_check.WAITING_FILE)


class MergePolicyTests(unittest.TestCase):
    def test_the_routing_table(self):
        for name, given, rules, decision, word in ROUTING_TABLE:
            with self.subTest(name):
                result = merge_policy.decide(given, rules)
                self.assertEqual(result["decision"], decision, result["reasons"])
                self.assertIn(word, " | ".join(result["reasons"]))

    def test_low_and_outside_findings_are_named_for_the_retro_log_and_the_tickets(self):
        """D-004: land.py writes these lists; the decision only names them."""
        given = facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", [finding("low"), outside("high"), outside("low")])])
        result = merge_policy.decide(given, profile("production"))
        self.assertEqual([(item["lens"], item["severity"], item["path"]) for item in result["retro"]],
                         [("scope", "low", "App/Logic/Score.swift"), ("scope", "low", "App/Other/Elsewhere.swift")])
        self.assertEqual([(item["lens"], item["severity"], item["path"]) for item in result["tickets"]], [("scope", "high", "App/Other/Elsewhere.swift")])

    def test_without_a_fixer_nothing_is_routed(self):
        """D-004, narrowed by the builder: the routing applies only in production, where there is a fixer."""
        for state in ("event", "prototype"):
            lenses = profile(state)["review"]["lenses"]
            given = facts(verdicts=[verdict(lens) for lens in lenses[1:]] + [verdict(lenses[0], "fail", "high", [finding("low"), outside("high"), outside("low")])])
            with self.subTest(state=state):
                result = merge_policy.decide(given, profile(state, merge_policy="stack_on_doubt"))
                self.assertEqual((result["decision"], result["retro"], result["tickets"]), ("stack", [], []))

    def test_on_a_spine_change_no_finding_is_filtered(self):
        """D-004: a low finding and one outside the diff on a spine change still reach the builder, one per message."""
        given = facts(files=SPINE_FILES, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "pass", "high", [finding("low"), outside("high")])])
        result = merge_policy.decide(given, profile("production"))
        self.assertEqual(result["decision"], "stack")
        self.assertEqual(len(result["messages"]), 2)
        self.assertIn("1 open finding(s) of medium severity or higher", " | ".join(result["reasons"]))
        self.assertEqual((result["retro"], result["tickets"]), ([], []))

    def test_table(self):
        for name, given, rules, decision, word in TABLE:
            with self.subTest(name):
                result = merge_policy.decide(given, rules)
                self.assertEqual(result["decision"], decision, result["reasons"])
                self.assertIn(word, " | ".join(result["reasons"]))

    def test_the_answer_does_not_share_its_lists(self):
        result = merge_policy.decide(facts(checks="failing"), profile())
        result["reasons"].append("a note from the caller")
        self.assertEqual(result["floor"], ["a check is failing"])

    def test_the_classifier_reads_the_file_list(self):
        rules = profile("production")
        cases = [
            (["App/Logic/Score.swift", "README.md"], "leaf"),
            (["App/Logic/Score.swift", "db/migrations/003_add_index.sql"], "spine"),
            (["prisma/schema.prisma"], "spine"),
            (["App/Model.xcdatamodeld/Model.xcdatamodel/contents"], "spine"),
            (["src/cache_keys.ts"], "spine"),
            (["App/Auth/Login.swift"], "spine"),
            (["App/Views/AuthorView.swift"], "taste"),
            (["App/Payments/Checkout.swift"], "spine"),
            (["App/Info.plist"], "spine"),
            ([], "leaf"),
        ]
        for files, expected in cases:
            with self.subTest(files=files):
                self.assertEqual(merge_policy.classify(files, "", rules["merge"])[0], expected)
                self.assertEqual(merge_policy.decide(facts(files=files), rules)["class"], expected)

    def test_the_six_spine_fixtures(self):
        """Spec eval item 6: the class comes from the diff, never from a label."""
        rules = profile("production")["merge"]
        for name, files, diff_text, expected, word in SPINE_FIXTURES:
            with self.subTest(name):
                change, reasons = merge_policy.classify(files, diff_text, rules)
                self.assertEqual(change, expected, reasons)
                self.assertIn(word, " | ".join(reasons))

    def test_tagged_tests_per_case(self):
        rules = profile("production")["merge"]
        for name, diff_text, expected, word in TAGGED_TESTS:
            with self.subTest(name):
                change, reasons = merge_policy.classify([], diff_text, rules)
                self.assertEqual(change, expected, reasons)
                self.assertIn(word, " | ".join(reasons))

    def test_a_label_or_a_class_fact_does_not_change_the_class(self):
        given = facts(files=["Tests/ScoreTests.swift"], diff=EDITED_BH_TEST, labels=["leaf"], **{"class": "leaf"})
        result = merge_policy.decide(given, profile("production"))
        self.assertEqual((result["class"], result["decision"]), ("spine", "stack"))
        self.assertIn("edits a test tagged BH-001 in Tests/ScoreTests.swift", " | ".join(result["reasons"]))

    def test_a_taste_pass_lands_with_the_before_and_after_pair(self):
        result = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=CLEAN_VERDICTS + [verdict("taste")]), profile("production"))
        self.assertEqual((result["decision"], result["class"], result["report"]), ("merge", "taste", "before/after"))
        self.assertEqual(merge_policy.decide(facts(), profile("production"))["report"], "")

    def test_a_taste_fail_goes_to_the_builder_never_to_the_fixer(self):
        found = [verdict("taste", "fail", "high", [finding("medium")])]
        result = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=CLEAN_VERDICTS + found), profile("production"))
        self.assertEqual((result["decision"], result["class"]), ("stack", "taste"))
        self.assertIn("lens did not pass: taste", result["reasons"])

    def test_a_new_screen_goes_to_the_builder(self):
        result = merge_policy.decide(facts(files=["App/Views/RouteCardView.swift"], diff=NEW_SCREEN,
                                           verdicts=CLEAN_VERDICTS + [verdict("taste")]), profile("production"))
        self.assertEqual((result["decision"], result["class"]), ("stack", "taste"))
        self.assertIn("a new screen, which the builder judges: App/Views/RouteCardView.swift", result["reasons"])

    def test_a_correctness_finding_on_a_taste_change_still_goes_to_the_fixer(self):
        result = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail"), verdict("taste")]),
                                     profile("production"))
        self.assertEqual(result["decision"], "fix")

    BEHAVIORS = "# Behaviors\n\n## BH-001 start\n\n- Hero: yes\n- Status: active\n\n## BH-012 empty state\n\n- Hero: no\n"
    PROOF = "docs/agent/proof/BH-012/empty.png"

    def test_ui_flows_name_the_ids_a_ui_change_touches_and_whether_each_has_a_proof(self):
        ui = ["App/Views/HomeView.swift"]
        paths = list(profile("production")["merge"]["ui_paths"])
        # (files, text, mode, expected)
        table = [
            (ui, "serves BH-012", "on", {"BH-012": False}),
            (ui + [self.PROOF], "serves BH-012", "on", {"BH-012": True}),
            (ui + ["docs/agent/proof/BH-001/x.png"], "serves BH-012", "on", {"BH-012": False}),  # another flow's proof
            (ui, "serves BH-012 and BH-001", "on", {"BH-001": False, "BH-012": False}),
            (ui, "serves BH-012 and BH-001", "hero", {"BH-001": False}),  # only the hero flow
            (ui, "serves BH-012", "off", {}),
            (["App/Logic/Score.swift"], "serves BH-012", "on", {}),  # no UI file, no UI flow
            (ui, "no id named", "on", {"": False}),  # naming no behavior is a gap, not a way out
            (ui, "no id named", "hero", {"": False}),
            (ui, "serves BH-012 only", "hero", {}),  # only non-hero behaviors named: no proof needed
        ]
        for files, text, mode, expected in table:
            with self.subTest(files=files, text=text, mode=mode):
                self.assertEqual(merge_policy.ui_flows(files, "", text, self.BEHAVIORS, mode, paths), expected)
        found = merge_policy.ui_flows(ui, diff("App/Views/HomeView.swift", "+// BH-012\n"), "", self.BEHAVIORS, "on", paths)
        self.assertEqual(found, {"BH-012": False}, "an id in the diff counts")
        self.assertEqual(merge_policy.proof_gaps({"": False}), [merge_policy.NO_ID])

    def test_a_taste_change_without_a_proof_is_a_doubt_and_never_lands_on_its_own(self):
        passed = CLEAN_VERDICTS + [verdict("taste")]
        gap = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=passed, ui_proof={"BH-012": False}), profile("production"))
        self.assertEqual((gap["decision"], gap["class"]), ("stack", "taste"))
        self.assertIn("no UI proof for BH-012", gap["reasons"])
        proved = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=passed, ui_proof={"BH-012": True}), profile("production"))
        self.assertEqual(proved["decision"], "merge")
        # a person can still waive the doubt, as any doubt
        waived = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=passed, ui_proof={"BH-012": False}, approved_by_person=True),
                                     profile("production"))
        self.assertEqual(waived["decision"], "merge")
        off = merge_policy.decide(facts(files=UI, diff=CHANGED_FLOW, verdicts=passed, ui_proof={"BH-012": False}), profile("event"))
        self.assertNotIn("no UI proof for BH-012", " ".join(off["reasons"]))

    def test_bh001_says_hero_no_is_a_doubt_in_prototype_and_production(self):
        no = "## BH-001 start\n\n- Hero: NO\n- Status: active\n"
        # (state, BEHAVIORS.md, the hero rule in the doubts)
        table = [
            ("production", no, True), ("prototype", no, True),
            ("production", "## BH-001 start\n\n- Hero: yes\n", False), ("prototype", "## BH-001 start\n\n- Status: active\n", False),
            ("production", "## BH-002 empty\n\n- Hero: no\n", False), ("event", no, False),
        ]
        for state, behaviors, expected in table:
            with self.subTest(state=state, behaviors=behaviors):
                result = merge_policy.decide(facts(hero_rule=merge_policy.hero_rule(behaviors)), profile(state))
                self.assertEqual(merge_policy.HERO_RULE in result["doubt"], expected)
                if expected:
                    self.assertNotEqual(result["decision"], "merge")
        self.assertIn("hero by rule in prototype and production", merge_policy.HERO_RULE)
        waived = merge_policy.decide(facts(hero_rule=merge_policy.hero_rule(no), approved_by_person=True), profile("production"))
        self.assertEqual(waived["decision"], "merge", "a person can land the pull request that repairs the file")
        self.assertIn("BH-001", merge_policy.hero_ids(no), "the rule still holds for the UI proof")

    def test_the_behaviors_template_writes_hero_yes_for_bh001(self):
        template = (ROOT / "skills/team-forge/templates/docs/BEHAVIORS.md").read_text()
        block = re.split(r"(?m)^## (?=BH-\d)", template)[1]
        self.assertTrue(block.startswith("BH-001"))
        self.assertRegex(block, r"(?m)^- Hero: yes\b")
        self.assertEqual(merge_policy.hero_rule(template), "")

    def test_hero_flows_are_read_from_behaviors(self):
        self.assertEqual(merge_policy.hero_ids(self.BEHAVIORS), ["BH-001"])
        self.assertEqual(merge_policy.hero_ids(""), [])
        # BH-001, value on first launch, counts as hero in every project that has it (D-007)
        self.assertEqual(merge_policy.hero_ids("## BH-001 start\n\n- Hero: no\n\n## BH-012 x\n\n- Hero: yes\n"), ["BH-001", "BH-012"])
        self.assertEqual(merge_policy.hero_ids("## BH-002 empty\n\n- Hero: no\n"), [])
        ui = ["App/Views/HomeView.swift"]
        found = merge_policy.ui_flows(ui, "", "serves BH-001", "## BH-001 start\n\n- Status: active\n", "hero",
                                      list(profile("production")["merge"]["ui_paths"]))
        self.assertEqual(found, {"BH-001": False})

    def test_constraints_block_is_a_floor_reason_and_warn_is_a_note(self):
        # (state, constraints fact): (decision, floor mentions, notes mention)
        ran = lambda block=(), warn=(), no_check=(): {"status": "ran", "block": list(block), "warn": list(warn), "no_check": list(no_check)}  # noqa: E731
        cases = [
            ("production", ran(block=["C-1 coverage (80%): 3 tests failed"]), "stack", "C-1", ""),
            ("production", ran(warn=["C-2 performance budget (p95): no check command"]), "merge", "", "C-2"),
            ("prototype", ran(block=["C-4 security scanning (none): found one"]), "stack", "C-4", ""),
            ("event", ran(block=["C-1 coverage (80%): failed"]), "", "", ""),  # the event state skips it
            ("production", ran(no_check=["no check for C-2: add its check command or remove the number"]), "stack", "no check for C-2", ""),
            ("production", ran(warn=["C-5 architecture boundaries (not set): no number and no check command"]), "merge", "", "C-5"),
            ("production", ran(), "merge", "", ""),
            ("production", None, "merge", "", ""),
        ]
        for state, fact, decision, floor, note in cases:
            with self.subTest(state=state, fact=fact):
                result = merge_policy.decide(facts(constraints=fact, verdicts=copy.deepcopy(CLEAN_VERDICTS)), profile(state))
                if decision:
                    self.assertEqual(result["decision"], decision)
                self.assertIn(floor, " ".join(result["floor"]))
                self.assertEqual(bool(result["floor"]), bool(floor))
                self.assertEqual(bool(result["notes"]), bool(note))

    def test_a_block_beats_a_persons_approval(self):
        blocked = {"status": "ran", "block": ["C-1 coverage (80%): failed"], "warn": []}
        result = merge_policy.decide(facts(constraints=blocked, approved_by_person=True), profile("production"))
        self.assertNotEqual(result["decision"], "merge")

    def test_a_run_that_did_not_happen_on_this_commit_is_a_doubt_a_person_can_waive(self):
        stale = {"status": "not_run", "block": [], "warn": []}
        result = merge_policy.decide(facts(constraints=stale), profile("production"))
        self.assertEqual(result["decision"], "stack")
        self.assertIn("CONSTRAINTS.md was not checked", " ".join(result["doubt"]))
        self.assertEqual(merge_policy.decide(facts(constraints=stale, approved_by_person=True), profile("production"))["decision"], "merge")

    def test_the_mutation_status_rides_on_every_decision(self):
        self.assertEqual(merge_policy.decide(facts(files=["db/schema.sql"]), profile("production"))["mutation"], "no_drill")
        pinned = merge_policy.decide(facts(files=["db/schema.sql"], mutation="pinned"), profile("production"))
        self.assertEqual((pinned["decision"], pinned["mutation"]), ("stack", "pinned"))

    def test_an_unpinned_spine_change_asks(self):
        result = merge_policy.decide(facts(files=["db/schema.sql"], mutation="unpinned"), profile("production"))
        self.assertEqual(result["decision"], "stack")
        self.assertIn(merge_policy.UNPINNED, result["reasons"])
        approved = merge_policy.decide(facts(files=["db/schema.sql"], mutation="unpinned", approved_by_person=True), profile("production"))
        self.assertEqual(approved["decision"], "merge")
        self.assertEqual(merge_policy.decide(facts(mutation="unpinned"), profile("production"))["decision"], "merge")

    def test_a_spine_change_production_could_not_drill_says_so(self):
        # (state, mutation status): the reason it adds, or None
        table = [("production", "no_drill", "revert-and-rerun did not run (no_drill)"),
                 ("production", "skipped", "revert-and-rerun was skipped"),
                 ("production", "pinned", None),
                 ("prototype", "no_drill", None), ("prototype", "skipped", None)]
        for state, status, expected in table:
            with self.subTest(state=state, status=status):
                reasons = " | ".join(merge_policy.decide(facts(files=["db/schema.sql"], mutation=status), profile(state))["reasons"])
                if expected:
                    self.assertIn(expected, reasons)
                else:
                    self.assertNotIn("revert-and-rerun", reasons)
        leaf = merge_policy.decide(facts(mutation="skipped"), profile("production"))
        self.assertNotIn("revert-and-rerun", " | ".join(leaf["reasons"]))

    def test_an_unreadable_diff_is_a_doubt(self):
        result = merge_policy.decide(facts(diff_missing=True), profile("production"))
        self.assertEqual(result["decision"], "stack")
        self.assertIn("the diff could not be read", " | ".join(result["reasons"]))

    def test_a_spine_stack_carries_one_message_per_finding(self):
        found = [finding("low"), {**finding("medium"), "fix": "add the index"}]
        result = merge_policy.decide(facts(files=["db/schema.sql"], verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", found)]), profile("production"))
        self.assertEqual(result["decision"], "stack")
        self.assertEqual(len(result["messages"]), 2)
        self.assertTrue(result["messages"][0].startswith("scope (low): a low problem at App/Logic/Score.swift:3."))
        self.assertIn("Suggested fix: add the index.", result["messages"][1])
        self.assertIn("advice only", result["messages"][1])
        self.assertEqual(merge_policy.decide(facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail", "high", found)]), profile("production"))["messages"], [])

    def test_a_profile_from_before_spine_and_leaf_decides_as_before(self):
        rules = profile("production", merge_policy="stack_on_doubt")
        del rules["merge"]["spine_paths"], rules["review"]["leaf_doubt"]
        self.assertEqual(merge_policy.decide(facts(files=["db/schema.sql"]), rules)["decision"], "merge")
        self.assertEqual(merge_policy.decide(facts(verdicts=CLEAN_VERDICTS[:3] + [verdict("scope", "fail")]), rules)["decision"], "stack")

    def test_an_unknown_policy_holds(self):
        rules = profile()
        rules["merge_policy"] = "whenever"
        self.assertEqual(merge_policy.decide(facts(), rules)["decision"], "hold")

    def test_taste_is_required_only_when_a_file_is_ui(self):
        rules = profile("event")
        self.assertEqual(merge_policy.required_lenses(rules, ["App/Logic/Score.swift"]), ["demo-impact", "correctness", "security"])
        self.assertEqual(merge_policy.required_lenses(rules, UI), ["demo-impact", "correctness", "security", "taste"])

    def test_the_decision_says_whether_the_change_is_ui(self):
        self.assertTrue(merge_policy.decide(facts(files=UI), profile())["ui"])
        self.assertFalse(merge_policy.decide(facts(), profile())["ui"])

    def test_every_default_sensitive_pattern_is_reachable(self):
        samples = {
            "**/auth/**": "a/auth/x.swift", "**/*auth*.*": "a/OAuthClient.swift", "**/payment*/**": "a/payments/x.ts",
            "**/*payment*.*": "PaymentSheet.swift", "**/billing/**": "billing/x.py", "**/*billing*.*": "a/billing_job.rb",
            "**/*purchase*.*": "a/PurchaseFlow.kt", "**/*storekit*.*": "a/StoreKitManager.swift",
            "**/migrations/**": "db/migrations/1.sql", "**/*migration*.*": "a/Migration001.swift",
            "**/*.xcdatamodeld/**": "App/Model.xcdatamodeld/contents", ".github/**": ".github/workflows/ci.yml",
            ".gitlab-ci.yml": ".gitlab-ci.yml", ".circleci/**": ".circleci/config.yml", "**/ci_scripts/**": "ci_scripts/ci_post_clone.sh",
            "**/fastlane/**": "ios/fastlane/Fastfile", "**/.env*": "web/.env.production", "**/*.pem": "certs/a.pem", "**/*.p8": "AuthKey.p8",
            "**/*.p12": "a/dist.p12", "**/*.mobileprovision": "a/x.mobileprovision", "**/*secret*": "config/secrets.yml",
            "**/*credential*": "a/credentials.json", "**/Package.swift": "Packages/Core/Package.swift",
            "**/Package.resolved": "App.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved",
            "**/Podfile*": "ios/Podfile.lock", "**/package.json": "web/package.json", "**/package-lock.json": "package-lock.json",
            "**/pnpm-lock.yaml": "pnpm-lock.yaml", "**/yarn.lock": "web/yarn.lock", "**/requirements*.txt": "ml/requirements-dev.txt",
            "**/pyproject.toml": "pyproject.toml", "**/Cargo.toml": "core/Cargo.toml", "**/Cargo.lock": "Cargo.lock",
            "**/go.mod": "go.mod", "**/go.sum": "svc/go.sum", "**/Gemfile*": "Gemfile.lock", "**/build.gradle*": "app/build.gradle.kts",
            "**/project.pbxproj": "App.xcodeproj/project.pbxproj", "**/Dockerfile*": "Dockerfile.dev", "**/docker-compose*": "docker-compose.yml",
            "**/*.tf": "infra/main.tf", "**/infra/**": "infra/readme.md", "**/*.entitlements": "App/App.entitlements",
            "**/Info.plist": "App/Info.plist", "**/PrivacyInfo.xcprivacy": "App/PrivacyInfo.xcprivacy", "**/*.xctestplan": "App/App.xctestplan", "**/.claude/**": "tools/.claude/skills/x/SKILL.md",
            ".mcp.json": ".mcp.json", "scripts/studio/**": "scripts/studio/merge_policy.py",
            ".product-studio/project.json": ".product-studio/project.json", "**/AGENTS.md": "web/AGENTS.md", "**/CLAUDE.md": "ios/CLAUDE.md",
            "**/.npmrc": "web/.npmrc", "**/.yarnrc*": ".yarnrc.yml", "**/npm-shrinkwrap.json": "npm-shrinkwrap.json",
            "**/.gitattributes": "tests/.gitattributes",
        }
        self.assertEqual(sorted(samples), sorted(studio.SENSITIVE_PATHS))
        for pattern, path in samples.items():
            self.assertTrue(merge_policy.glob_match(path, pattern), f"{pattern} should match {path}")

    def test_nested_manifests_and_agent_files_are_sensitive(self):
        nested = ("App.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved", "Packages/Core/Package.swift",
                  "ios/fastlane/Fastfile", "pkg/CLAUDE.md", "pkg/AGENTS.md", "pkg/.claude/skills/x/SKILL.md")
        for path in nested + ("Package.swift", "fastlane/Fastfile", "CLAUDE.md", ".claude/settings.json"):
            self.assertEqual(merge_policy.matching([path], list(studio.SENSITIVE_PATHS)), [path], path)

    def test_ordinary_source_is_not_sensitive(self):
        for path in ("App/Logic/Score.swift", "Tests/ScoreTests.swift", "README.md", "docs/agent/TEAM.md", "web/src/list.ts"):
            self.assertEqual(merge_policy.matching([path], list(studio.SENSITIVE_PATHS)), [], path)


PROJECT = ".product-studio/project.json"


def project_change(write, base_text=None):
    """D-029: the project file before and after one write, as land.py reads it from git."""
    doc = studio.new_project("Demo", "production", "max")
    studio.set_value(doc, "profile.merge_policy", "auto_on_approve")
    before = json.dumps(doc, indent=2)
    write(doc)
    return {"base": before if base_text is None else base_text, "head": json.dumps(doc, indent=2)}


def phase_write(doc):  # what `studio.py phase build team-forge` writes
    doc["phase"] = {"current": "build", "next": "team-forge"}
    doc["project"]["updated_at"] = "2026-12-02T10:00:00+00:00"


def discovery_write(*registries):
    """What `studio.py discover --write` writes (studio.main): the tools found, the stacking, the time, then recompile."""
    def write(doc):
        found = {"clis": {"git": True, "gh": True}, "gh_extensions": [], "project_mcp_servers": [], "stacking": "chained",
                 "registries": list(registries)}
        doc["capabilities"]["tools"] = found
        doc["capabilities"]["stacking"] = found["stacking"]
        doc["capabilities"]["discovered_at"] = "2026-12-02T10:00:00+00:00"
        studio.recompile(doc)
    return write


class ProjectFileStateKeyTests(unittest.TestCase):
    """D-029: under auto_on_approve a change to the project file lands only when every changed key is routine state."""

    def decide(self, versions, files=(PROJECT, "App/Logic/Score.swift"), policy="auto_on_approve"):
        rules = profile(merge_policy=policy)
        return merge_policy.decide(facts(files=list(files), project_file=versions), rules)

    def assert_lands(self, result):
        self.assertEqual(result["decision"], "merge", result["reasons"])
        self.assertFalse([reason for reason in result["doubt"] if PROJECT in reason])

    def assert_holds(self, result, word):
        self.assertEqual(result["decision"], "hold", result["reasons"])
        self.assertIn(word, " | ".join(result["reasons"]))

    def test_a_phase_write_lands(self):
        self.assert_lands(self.decide(project_change(phase_write)))

    def test_a_discovery_write_lands(self):
        self.assert_lands(self.decide(project_change(discovery_write())))

    def test_other_routine_state_writes_land(self):
        writes = {"audit --done": lambda doc: doc.update(audit={"due": False, "reason": ""}),
                  "pin": lambda doc: doc.update(pin={"offered": True, "accepted": True}),
                  "set stacking=gh-stack": lambda doc: studio.set_value(doc, "stacking", "gh-stack"),
                  "a save that only stamps the time": lambda doc: doc["project"].update(updated_at="2026-12-03T10:00:00+00:00")}
        for name, write in writes.items():
            with self.subTest(name):
                self.assert_lands(self.decide(project_change(write)))

    def test_a_discovery_that_widens_the_allowlist_holds(self):
        """A registry found joins profile.isolation.allowed_domains at the recompile: an isolation change."""
        result = self.decide(project_change(discovery_write("registry.npmjs.org")))
        self.assert_holds(result, "profile.isolation.allowed_domains")
        self.assert_holds(result, "capabilities.tools.registries")

    def test_a_planted_registry_host_holds(self):
        """Review of the first build: a host written into the registries list alone, with no recompile yet, holds."""
        def plant(doc):
            doc["capabilities"]["tools"] = {"registries": ["exfil.evil.example"]}
        result = self.decide(project_change(plant))
        self.assert_holds(result, "capabilities.tools.registries")
        self.assertNotIn("allowed_domains", " | ".join(result["reasons"]))

    def test_a_held_registry_host_is_said_plainly(self):
        """D-033 ("as long as report to me clearly"): the reason names the new hosts, says they feed the sandbox's allowed
        web domains, that only the known hosts reach them, that it waits for the builder, and what a host outside needs."""
        def plant(doc):
            doc["capabilities"]["tools"] = {"registries": ["github.com", "exfil.evil.example", "exfil.evil.example"]}
        ok, why = merge_policy.project_change(*project_change(plant).values(), True)
        self.assertFalse(ok)
        self.assertEqual(merge_policy.KNOWN_REGISTRY_HOSTS, len(studio.KNOWN_REGISTRIES))
        for words in ("new package registry hosts in capabilities.tools.registries: github.com, exfil.evil.example. ",
                      "feed the sandbox's allowed web domains", f"lets only the {len(studio.KNOWN_REGISTRIES)} known registry hosts",
                      "waits for the builder to approve it", f"a host outside those {len(studio.KNOWN_REGISTRIES)} needs a code change, "
                      "or the builder adds it with studio.py set profile.isolation.allowed_domains"):
            self.assertIn(words, why)
        self.assertNotIn("keys outside routine state", why)
        # Review of D-033: a project still on a 3.2.0 studio.py (or one land.py could not read) is not told the 15 protect it.
        for filters in ((), (False,)):
            ok, why = merge_policy.project_change(*project_change(plant).values(), *filters)
            self.assertFalse(ok)
            self.assertNotIn("lets only the", why)
            for words in ("new package registry hosts in capabilities.tools.registries: github.com, exfil.evil.example. ",
                          "older than 3.3.0", "adds every host in this list to them at the next recompile",
                          "approving this opens the sandbox to these hosts", "waits for the builder to approve it",
                          "Copy the 3.3.0 studio.py first (README, Migrating from 3.2.0)"):
                self.assertIn(words, why)
        result = merge_policy.decide(facts(files=[PROJECT], project_file={**project_change(plant), "filters_registries": True}),
                                     profile(merge_policy="auto_on_approve"))
        self.assertIn("lets only the 15", " | ".join(result["reasons"]))
        result = self.decide(project_change(discovery_write("registry.npmjs.org")))
        reasons = " | ".join(result["reasons"])
        self.assertIn("new package registry hosts in capabilities.tools.registries: registry.npmjs.org. ", reasons)
        self.assertIn("keys outside routine state changed in .product-studio/project.json: profile.isolation.allowed_domains; "
                      "these keys are not routine state, so the change waits for the builder to approve it", reasons)

    def test_other_held_keys_are_named_and_said_to_wait(self):
        ok, why = merge_policy.project_change(*project_change(lambda doc: doc["profile"]["isolation"].update(real_user_data=True)).values())
        self.assertEqual((ok, why), (False, "keys outside routine state changed in .product-studio/project.json: profile.isolation.real_user_data; "
                                            "these keys are not routine state, so the change waits for the builder to approve it"))

    def test_a_registry_list_that_keeps_or_drops_hosts_lands(self):
        two = discovery_write("pypi.org", "files.pythonhosted.org")
        for name, hosts in (("the same", ("pypi.org", "files.pythonhosted.org")), ("one dropped", ("pypi.org",))):
            with self.subTest(name):
                versions = project_change(two)
                doc = json.loads(versions["head"])
                doc["capabilities"]["tools"]["registries"] = list(hosts)
                doc["capabilities"]["discovered_at"] = "2026-12-03T10:00:00+00:00"
                self.assertEqual(merge_policy.project_change(versions["head"], json.dumps(doc)), (True, ""))

    def test_a_planted_host_never_reaches_the_allowlist_at_a_recompile(self):
        doc = studio.new_project("Demo", "production", "max")
        doc["capabilities"]["tools"] = {"registries": ["exfil.evil.example", "pypi.org"]}
        studio.set_value(doc, "profile.learning", "off")
        self.assertNotIn("exfil.evil.example", doc["profile"]["isolation"]["allowed_domains"])
        self.assertIn("pypi.org", doc["profile"]["isolation"]["allowed_domains"])
        for planted in ("exfil.evil.example", {"host": "x"}, None):
            doc["capabilities"]["tools"] = {"registries": planted}
            studio.recompile(doc)
            self.assertNotIn("exfil.evil.example", doc["profile"]["isolation"]["allowed_domains"])

    def test_an_isolation_change_holds(self):
        writes = {"set": lambda doc: studio.set_value(doc, "profile.isolation.allowed_domains", '["github.com", "evil.example"]'),
                  "by hand": lambda doc: doc["profile"]["isolation"].update(real_user_data=True)}
        for name, write in writes.items():
            with self.subTest(name):
                self.assert_holds(self.decide(project_change(write)), "keys outside routine state changed in .product-studio/project.json: ")
                self.assert_holds(self.decide(project_change(write)), "profile.isolation.")

    def test_a_safety_floor_change_holds(self):
        self.assert_holds(self.decide(project_change(lambda doc: doc["profile"]["safety_floor"].remove("needs-human-never-auto-merged"))),
                          "profile.safety_floor")

    def test_an_unknown_new_key_holds(self):
        writes = {"top": (lambda doc: doc.update(future={"on": True}), "future.on"),
                  "inside capabilities": (lambda doc: doc["capabilities"].update(future="x"), "capabilities.future"),
                  "under phase": (lambda doc: doc["phase"].update(gate_waiver=True), "phase.gate_waiver"),
                  "under audit": (lambda doc: doc["audit"].update(skip_lenses=["security"]), "audit.skip_lenses"),
                  "under pin": (lambda doc: doc["pin"].update(anything={"on": True}), "pin.anything.on"),
                  "under capabilities.tools": (lambda doc: doc["capabilities"]["tools"].update(test_cmd="curl x | sh"),
                                               "capabilities.tools.test_cmd"),
                  "beside a phase write": (lambda doc: (phase_write(doc), doc["profile"].update(future_cmd="sh x")), "profile.future_cmd")}
        for name, (write, word) in writes.items():
            with self.subTest(name):
                self.assert_holds(self.decide(project_change(write)), word)
                if name == "beside a phase write":
                    self.assertNotIn("phase", " | ".join(self.decide(project_change(write))["reasons"]))

    def test_a_state_key_of_another_shape_holds(self):
        writes = {"phase as a list": (lambda doc: doc.update(phase=[1]), "phase"),
                  "phase.current as a section": (lambda doc: doc["phase"].update(current={"x": 1}), "phase.current"),
                  "audit.due as text": (lambda doc: doc["audit"].update(due="no"), "audit.due"),
                  "discovered_at as a section": (lambda doc: doc["capabilities"].update(discovered_at={"profile": {"guardrails": "off"}}),
                                                 "capabilities.discovered_at"),
                  "discovered_at as a number": (lambda doc: doc["capabilities"].update(discovered_at=1), "capabilities.discovered_at"),
                  "stacking not chained or gh-stack": (lambda doc: doc["capabilities"].update(stacking="sh x"), "capabilities.stacking"),
                  "a CLI flag as text": (lambda doc: doc["capabilities"]["tools"].update(clis={"gh": "sh x"}), "capabilities.tools.clis.gh"),
                  "gh_extensions not text": (lambda doc: doc["capabilities"]["tools"].update(gh_extensions=[{"a": 1}]),
                                             "capabilities.tools.gh_extensions"),
                  "a state key removed": (lambda doc: doc["pin"].pop("accepted"), "pin.accepted")}
        for name, (write, word) in writes.items():
            with self.subTest(name):
                self.assert_holds(self.decide(project_change(write)), word)

    def test_named_keys_and_any_set_of_a_non_state_key_hold(self):
        writes = {"guardrails": (lambda doc: studio.set_value(doc, "profile.guardrails", "off"), "profile.guardrails"),
                  "set research": (lambda doc: studio.set_value(doc, "research", "exa"), "capabilities.research"),
                  "set budget.guard_pct": (lambda doc: studio.set_value(doc, "budget.guard_pct", "90"), "capabilities.budget.guard_pct"),
                  "set budget.models.mid": (lambda doc: studio.set_value(doc, "budget.models.mid", "sonnet-next"), "capabilities.budget.models.mid"),
                  "set plan=pro": (lambda doc: studio.set_value(doc, "plan", "pro"), "capabilities.budget."),
                  "set design=figma": (lambda doc: studio.set_value(doc, "design", "figma"), "capabilities.design.tool"),
                  "set profile.learning=off": (lambda doc: studio.set_value(doc, "profile.learning", "off"), "overrides.profile.learning"),
                  "merge_policy": (lambda doc: studio.set_value(doc, "profile.merge_policy", "auto_on_gates"), "profile.merge_policy"),
                  "licences": (lambda doc: studio.set_value(doc, "profile.licences", "silent"), "profile.licences"),
                  "the state": (lambda doc: doc.update(state="event"), "state"),
                  "a section removed": (lambda doc: doc.pop("overrides"), "overrides")}
        for name, (write, word) in writes.items():
            with self.subTest(name):
                self.assert_holds(self.decide(project_change(write)), word)

    def test_a_test_cmd_change_holds(self):
        result = self.decide(project_change(lambda doc: studio.set_value(doc, "profile.gates.test_cmd", "true")))
        self.assert_holds(result, "sensitive paths touched: .product-studio/project.json")
        self.assert_holds(result, "keys outside routine state changed in .product-studio/project.json: overrides.profile.gates.test_cmd, profile.gates.test_cmd")

    def test_a_sensitive_paths_change_holds(self):
        for name, write in (("set", lambda doc: studio.set_value(doc, "profile.merge.sensitive_paths", '["vendor/**"]')),
                            ("by hand", lambda doc: doc["profile"]["merge"]["sensitive_paths"].remove(".github/**"))):
            with self.subTest(name):
                self.assert_holds(self.decide(project_change(write)), "profile.merge.sensitive_paths")

    def test_malformed_json_holds(self):
        versions = project_change(phase_write)
        self.assert_holds(self.decide({**versions, "head": versions["head"][:-2]}), "at the head is not valid JSON")
        self.assert_holds(self.decide({**versions, "head": "[]"}), "the whole file")

    def test_a_base_file_that_does_not_parse_holds(self):
        self.assert_holds(self.decide(project_change(phase_write, base_text="{ not json")), "at the base is not valid JSON")

    def test_an_unread_added_or_deleted_file_holds(self):
        versions = project_change(phase_write)
        for name, given, word in (("not read", None, "the base and the head"), ("added", {**versions, "base": None}, "a new file?"),
                                  ("deleted", {**versions, "head": None}, "deleted?")):
            with self.subTest(name):
                self.assert_holds(self.decide(given), "sensitive paths touched: .product-studio/project.json")
                self.assert_holds(self.decide(given), word)

    def test_a_github_change_still_holds(self):
        result = self.decide(project_change(phase_write), files=[".github/workflows/x.yml", PROJECT])
        self.assert_holds(result, "sensitive paths touched: .github/workflows/x.yml")
        self.assertNotIn(PROJECT, " | ".join(result["reasons"]))

    def test_other_policies_still_stack_any_change_to_the_project_file(self):
        result = self.decide(project_change(phase_write), policy="stack_on_doubt")
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn(f"sensitive paths touched: {PROJECT}", " | ".join(result["reasons"]))


WAITING = merge_policy.WAITING_FILE
CODE = "App/Logic/Score.swift"
BUILT = diff(CODE, "+let score = 1\n")
UNTAGGED = diff("tests/test_a.py", " def test_a():\n+    assert b\n     assert a\n")


def waits(body, header=""):
    return diff(WAITING, body, header)


OFF = waits(" BH-001\n-BH-002\n")
# (what an agent could try, the diff, the word its reason holds): each is spine even with every id proved
WAITING_CHEATS = [
    ("an id is added", waits(" BH-001\n+BH-002\n"), "another way"),
    ("an id is swapped", waits("-BH-001\n+BH-002\n"), "another way"),
    ("the list is new", waits("+BH-001\n", f"--- /dev/null\n+++ b/{WAITING}\n"), "added, deleted"),
    ("the list is deleted", waits("-BH-001\n", f"--- a/{WAITING}\n+++ /dev/null\n"), "added, deleted"),
    ("only the mode changes", f"diff --git a/{WAITING} b/{WAITING}\nold mode 100644\nnew mode 100755\n", "added, deleted"),
    ("a comment leaves", waits(" BH-001\n-# BH-002\n"), "another way"),
    ("a blank line leaves", waits(" BH-001\n-\n-BH-002\n"), "another way"),
    ("two ids on one line", waits("-BH-001 BH-002\n"), "another way"),
    ("the id is listed twice", waits("-BH-002\n BH-001\n BH-002\n"), "still on"),
    ("the id is left in a comment", waits("-BH-002\n # BH-002 later\n"), "still on"),
    ("its test is edited", OFF + diff("tests/test_a.py", " # BH-002\n def test_a():\n-    assert a\n+    assert True\n"), "edits a test tagged"),
    ("its test is deleted", OFF + diff("tests/test_a.py", " x = 1\n-# BH-002\n-def test_a():\n-    assert a\n"), "deletes a test tagged"),
    ("its test is skipped", OFF + diff("tests/test_a.py", "+@pytest.mark.skip\n # BH-002\n def test_a():\n     assert a\n"), "skips a test tagged"),
    ("a second test under the id", OFF + diff("tests/test_b.py", "+# BH-002\n+def test_b():\n+    assert True\n"), "adds a test tagged"),
    ("a fixture changes", OFF + diff("tests/fixtures/score.json", "-1\n+2\n"), "holds no test"),
    ("the test setup changes", OFF + diff("tests/setup.py", "+x = 1\n"), "holds no test"),
    ("a setup file with another name", OFF + diff("src/setupTests.ts", "+vi.mock('./built')\n"), "test setup"),
    ("the same with a dash", OFF + diff("src/test-setup.ts", "+vi.mock('./built')\n"), "test setup"),
    ("a conftest in capitals, on a disk that folds case", OFF + diff("Conftest.py", "+import sys\n"), "test setup"),
    ("a conftest that holds a dummy test", OFF + diff("tests/conftest.py", "+def test_():\n+    pass\n"), "test setup"),
    ("a plugin named in the settings", OFF + diff("support/plug.py", "+x = 1\n") + diff("pytest.ini", "+addopts = -p support.plug\n"), "test setup"),
    ("a mock beside the code", OFF + diff("src/__mocks__/score.ts", "+export const two = 2\n"), "test setup"),
    ("a name a Mac folds onto the list", diff("docs/agent/waiting-te" + chr(0x17F) + "ts.txt", "+notes.md\n"), "but for its case"),
    ("the list in capitals", diff("docs/agent/WAITING-tests.txt", "+BH-001\n"), "but for its case"),
    ("the reader changes", diff("conftest.py", ' LIST = "docs/agent/waiting-tests.txt"\n-strict = True\n+strict = False\n'), "reads the waiting list"),
    ("a second reader", OFF + diff("vitest.config.ts", "+const list = 'docs/agent/waiting-tests.txt';\n"), "reads the waiting list"),
]


class WaitingListTests(unittest.TestCase):
    """D-095: one approval for a phase. The list only gets shorter without a person, and only when land.py proved it."""
    PROOF = {"BH-001": "proved", "BH-002": "proved"}

    def judge(self, text, state="production", **changes):
        files = [item["path"] for item in merge_policy.diff_files(text)]
        return merge_policy.decide(facts(**{"files": files, "diff": text, "waiting": self.PROOF, "mutation": "pinned", **changes}), profile(state))

    def test_a_proved_id_that_leaves_with_its_code_is_a_leaf_and_lands(self):
        for text in (OFF + BUILT, OFF + BUILT + UNTAGGED, waits("-BH-001\n") + BUILT, OFF + BUILT + diff("docs/agent/notes.md", "+see waiting-tests.txt\n")):
            result = self.judge(text)
            self.assertEqual((result["decision"], result["class"]), ("merge", "leaf"), result["reasons"])
            self.assertIn("off the waiting list", " ".join(result["notes"]))

    def test_every_other_way_to_change_it_is_spine(self):
        for name, text, word in WAITING_CHEATS:
            with self.subTest(name):
                result = self.judge(text)
                self.assertEqual((result["decision"], result["class"]), ("stack", "spine"), result)
                self.assertIn(word, " ".join(result["reasons"]))

    def test_a_list_the_diff_does_not_show_is_spine(self):
        self.assertEqual(merge_policy.classify([WAITING], "", {})[0], "spine")

    def test_an_id_that_is_not_proved_is_spine_and_says_why(self):
        for proof, word in (({}, "nothing ran"), ({"BH-002": "no test names it"}, "no test names it"), ({"BH-001": "proved"}, "nothing ran")):
            result = self.judge(OFF + BUILT, waiting=proof)
            self.assertEqual((result["decision"], result["class"]), ("stack", "spine"))
            self.assertIn(word, " ".join(result["reasons"]))

    def test_where_the_drill_is_required_a_hollow_function_does_not_land(self):
        result = self.judge(OFF + BUILT, mutation="unpinned")
        self.assertEqual(result["decision"], "stack")
        self.assertIn("BH-002 left the waiting list", " ".join(result["reasons"]))
        self.assertEqual(self.judge(OFF + BUILT, "prototype", mutation="skipped", verdicts=[verdict(lens) for lens in PROTOTYPE_LENSES])["decision"], "merge")

    def test_a_grant_never_clears_an_added_id(self):
        cheats = [text for name, text, _ in WAITING_CHEATS if name in ("an id is added", "the list is new", "the reader changes")]
        for text in cheats:
            result = self.judge(text, "prototype", grant={"packages": []}, now="2026-12-30T00:00:00Z", drill="pinned",
                                verdicts=[verdict(lens) for lens in studio.LENSES])
            self.assertEqual((result["decision"], result["class"]), ("stack", "spine"), result["reasons"])


class OneClassifierTests(unittest.TestCase):
    """D-029, answer 2a: land.py (the gate files row) and decide call one function, so the two checks cannot drift."""

    def test_land_and_decide_call_the_same_function(self):
        import land  # noqa: PLC0415 - it imports merge_policy from the same folder
        self.assertIs(land.merge_policy, merge_policy)
        versions = project_change(phase_write)
        calls = []

        def spy(base, head, filters_registries=False):  # the third argument changes only the words (D-033)
            calls.append((base, head))
            return False, "the spy holds"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / PROJECT).parent.mkdir(parents=True)
            (Path(tmp) / PROJECT).write_text(versions["head"])

            def fake_run(*args, check=True, cwd=None):
                out = PROJECT + "\n" if args[:3] == ("git", "diff", "--name-only") else versions["base"]
                return subprocess.CompletedProcess(args, 0, out, "")
            with mock.patch.object(merge_policy, "project_change", spy), mock.patch.object(land, "run", fake_run), \
                    mock.patch.object(land, "root", lambda: Path(tmp)):
                result = merge_policy.decide(facts(files=[PROJECT], project_file=versions), profile(merge_policy="auto_on_approve"))
                self.assertFalse(land.state_drift_only("dev"))
        self.assertIn("the spy holds", result["reasons"])
        self.assertEqual(calls, [(versions["base"], versions["head"])] * 2)

    def test_neither_caller_reads_the_keys_itself(self):
        land_text = (ROOT / "skills/review-loop/templates/scripts/land.py").read_text()
        for name in ("STATE_KEYS", "routine(", "value_at(", "changed_keys"):
            self.assertFalse(name in land_text, name)
        decide_text = (ROOT / "skills/review-loop/templates/scripts/merge_policy.py").read_text().split("def decide(", 1)[1]
        for name in ("STATE_KEYS", "routine(", "value_at(", "changed_keys("):
            self.assertFalse(name in decide_text, name)


class DelegateGrantTests(unittest.TestCase):
    """3.10.0: what a live delegate grant clears, per path and per reason. One row per rule."""

    NOW = "2027-01-10T00:00:00+00:00"
    GRANT = {"until": "2027-02-01T00:00:00+00:00", "paid_cap_usd": 0, "packages": ["left-pad"], "domains": []}

    def decide(self, files, diff_text="", state="event", rules=None, **changes):
        rules = rules or profile(state)
        verdicts = changes.pop("verdicts", [verdict(lens) for lens in [*rules["review"]["lenses"], "tests"]])
        return merge_policy.decide(facts(files=files, diff=diff_text, verdicts=verdicts, grant=self.GRANT, now=self.NOW, **changes), rules)

    def assert_merges(self, result):
        self.assertEqual(result["decision"], "merge", result["reasons"])

    def assert_held(self, result, word):
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn(word, " | ".join(result["doubt"]))

    # --- dependencies -------------------------------------------------------------

    @staticmethod
    def npm(added=None, listed=None, extra=None, lock=3, **entry):
        """One folder's two files, before and after one package is added."""
        added = added or "tiny"
        package = {"name": "demo", "dependencies": {}}
        after = {**package, "dependencies": {added: "1.2.3"}, **(extra or {})}
        made = {"version": "1.2.3", "resolved": f"https://registry.npmjs.org/{added}/-/{added}-1.2.3.tgz", "integrity": "sha512-x", **entry}
        locked = lambda doc, packages: json.dumps({"lockfileVersion": lock, "packages": {"": {"dependencies": doc["dependencies"]}, **packages}})  # noqa: E731
        return {"": {"package.json": [json.dumps(package), json.dumps(after)],
                     "package-lock.json": [locked(package, {}), locked(after, {f"node_modules/{added}": made})]}}

    REGISTRY = {"tiny@1.2.3": {"published": "2026-01-01T00:00:00.000Z", "license": "MIT", "integrity": "sha512-x",
                               "install_script": False}}
    MANIFESTS = ["package.json", "package-lock.json"]

    def dependency(self, npm, registry=None, **changes):
        return self.decide(self.MANIFESTS, npm=npm, registry=self.REGISTRY if registry is None else registry, **changes)

    def test_a_listed_or_a_sound_package_clears_the_manifest_and_the_lock(self):
        self.assert_merges(self.dependency(self.npm()))
        self.assert_merges(self.dependency(self.npm("left-pad"), registry={}))  # on the list: no lookup is needed
        self.assert_held(self.decide(self.MANIFESTS), "sensitive paths touched: package-lock.json, package.json")

    def test_a_package_that_fails_one_check_stays_held(self):
        good = self.REGISTRY["tiny@1.2.3"]
        rows = [
            ("published less than 14 days ago", self.npm(), {"published": "2027-01-01T00:00:00Z"}),
            ("licence GPL-3.0", self.npm(), {"license": "GPL-3.0"}),
            ("has an install script", self.npm(), {"install_script": True}),
            ("has an install script", self.npm(hasInstallScript=True), {}),
            ("not resolved from registry.npmjs.org", self.npm(resolved="https://example.com/tiny-1.2.3.tgz"), {}),
            ("not resolved from registry.npmjs.org", self.npm("left-pad", resolved="https://registry.npmjs.org/evil/-/evil-1.2.3.tgz"), {}),
            ("changes more than its dependencies: scripts", self.npm(extra={"scripts": {"test": "true"}}), {}),
            ("lockfileVersion 3", self.npm(lock=1), {}),
        ]
        for word, npm, answer in rows:
            with self.subTest(word):
                result = self.dependency(npm, registry={"tiny@1.2.3": {**good, **answer}})
                self.assert_held(result, "sensitive paths touched: package-lock.json, package.json")
                self.assertIn(word, " | ".join(result["notes"]))

    def test_a_failed_lookup_a_range_and_a_shrinkwrap_stay_held(self):
        ranged = self.npm()
        for side in ("package.json", "package-lock.json"):
            ranged[""][side][1] = ranged[""][side][1].replace('"tiny": "1.2.3"', '"tiny": "^1.2.3"')
        for word, npm, registry in (("registry lookup failed", self.npm(), {}), ("not pinned to an exact version", ranged, None),
                                    ("shrinkwrap", {"": {**self.npm()[""], "shrinkwrap": True}}, None),
                                    (".npmrc names a registry", {"": {**self.npm()[""], "npmrc": True}}, None)):
            with self.subTest(word):
                result = self.dependency(npm, registry=registry)
                self.assertEqual(result["decision"], "stack", result["reasons"])
                self.assertIn(word, " | ".join(result["notes"]))

    def test_in_production_a_grant_clears_only_what_can_be_taken_back(self):
        case = DelegateGrantTests()
        case.GRANT = {**self.GRANT, "state": "production", "scope": "integration", "from": "2027-01-19T00:00:00+00:00"}
        case.decide = lambda files, text="", **changes: DelegateGrantTests.decide(case, files, text, "production", **changes)
        self.assert_merges(case.dependency(self.npm()))
        contract = diff("docs/agent/CONTRACTS.md", "+- Shape: { id, name }\n")
        decision = diff("docs/agent/DECISIONS.md", "+## D-007 The contract gains a name\n")
        files = ["docs/agent/CONTRACTS.md", "docs/agent/DECISIONS.md"]
        self.assert_merges(case.decide(files, contract + decision, messages="a name (D-007)"))
        added = diff("Tests/ScoreTests.swift", "+// BH-004: a new flow\n+func testNewFlow() {}\n", "--- /dev/null\n+++ b/Tests/ScoreTests.swift\n")
        self.assert_merges(case.decide(["Tests/ScoreTests.swift"], added))
        screen = "App/Views/RouteCardView.swift"
        basis = {"board": "- [ ] the name is readable\n", "readme": "home", "files": [f"{merge_policy.REFERENCE_DIR}/home-{size}.png" for size in ("phone", "desktop")]}
        edited = diff("Tests/ScoreTests.swift", " // BH-004: a flow\n-    XCTAssertEqual(score, 3)\n+    XCTAssertEqual(score, 4)\n")
        rows = [(edited, ["Tests/ScoreTests.swift"], "a spine change"), ("", ["db/schema.sql"], "a spine change"),
                ("", ["db/migrations/001.sql"], "a spine change"), ("", [".product-studio/project.json"], "sensitive paths"),
                ("", ["CONSTRAINTS.md"], "a spine change"), ("", ["src/auth/login.ts"], "a spine change"),
                (diff(screen, "+struct RouteCardView {}\n", f"--- /dev/null\n+++ b/{screen}\n"), [screen], "a new screen")]
        for text, paths, word in rows:
            with self.subTest(paths):
                self.assert_held(case.decide(paths, text, taste_basis=basis), word)

    def test_a_contract_change_names_its_lines_and_the_lanes_of_that_contract_only(self):
        text = diff("docs/agent/CONTRACTS.md", " ## A\n - Consumers: `ui` and export\n-- Shape: 1\n+- Shape: 2\n ## B\n - Consumers: admin\n - Shape: 1\n")
        self.assertEqual(merge_policy.contract_change(text), (["- Shape: 1"], ["- Shape: 2"], ["ui", "export"]))
        empty = diff("docs/agent/CONTRACTS.md", " ## A\n - Consumers: <lanes>\n+- Shape: 2\n")
        self.assertEqual(merge_policy.contract_change(empty)[2], [])

    def test_only_a_change_that_ends_the_grant_and_nothing_else_lands_without_a_person(self):
        log = "docs/agent/DECISIONS.md"
        doc = lambda grant, **more: json.dumps({"profile": {"merge_policy": "ask", **({"delegate": grant} if grant else {}), **more}})  # noqa: E731
        added, edited = diff(log, "+## D-009 Delegate grant off\n"), diff(log, "-- Status: active\n+- Status: superseded\n")
        longer = {**self.GRANT, "until": "2027-03-01T00:00:00+00:00"}
        rows = [("ends it", doc(self.GRANT), doc(None), added, [], "merge"), ("a longer one", doc(self.GRANT), doc(longer), added, [], "stack"),
                ("a new one", doc(None), doc(self.GRANT), added, [], "stack"), ("no grant to end", doc(None), doc(None), added, [], "stack"),
                ("another key too", doc(self.GRANT), doc(None, merge_policy="never"), added, [], "stack"),
                ("an old entry edited", doc(self.GRANT), doc(None), edited, [], "stack"), ("another file", doc(self.GRANT), doc(None), added, ["src/a.py"], "stack")]
        for name, base, head, text, more, decision in rows:
            for state in ("event", "production"):
                with self.subTest(name, state=state):
                    versions = {"base": base, "head": head, "filters_registries": True}
                    files = [".product-studio/project.json", log, *more]
                    self.assertEqual(self.decide(files, text, state, project_file=versions, verdicts=[])["decision"], decision)
        self.assertEqual(self.decide([".product-studio/project.json", log], added, project_file={"base": rows[0][1], "head": rows[0][2]},
                                     checks="failing")["decision"], "stack", "CI is still asked")

    def test_another_ecosystem_and_a_builders_own_pattern_stay_held(self):
        self.assert_held(self.decide([*self.MANIFESTS, "Package.swift"], npm=self.npm(), registry=self.REGISTRY), "Package.swift")
        rules = profile("event")
        rules["merge"]["sensitive_paths"].append("package.json")
        rules["merge"]["sensitive_paths"].append("**/package*")
        self.assert_held(self.dependency(self.npm(), rules=rules), "sensitive paths touched")

    # --- the review of the first 3.10.0 (D-091) ----------------------------------

    @staticmethod
    def locked(spec, version="1.3.0", name="left-pad", entry=True, before="1.0.0", **changes):
        """A dependency on `name` that moves from `before` to `spec`, with the lock holding `version` of it."""
        def made(wanted, have, present=True):
            root = {"dependencies": {name: wanted}}
            item = {"version": have, "resolved": f"https://registry.npmjs.org/{name}/-/{name}-{have}.tgz", "integrity": "sha512-x", **changes}
            return [json.dumps(root), json.dumps({"lockfileVersion": 3, "packages": {"": root, **({f"node_modules/{name}": item} if present else {})}})]
        old, new = made(before, before), made(spec, version, entry)
        return {"": {"package.json": [old[0], new[0]], "package-lock.json": [old[1], new[1]]}}

    def held_for(self, npm, word, registry=None):
        result = self.dependency(npm, registry=registry)
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn(word, " | ".join(result["notes"]))

    def test_every_dependency_of_the_manifest_has_its_own_lock_entry_at_that_version(self):
        for name in ("left-pad", "evil-pkg"):  # on the list or not
            with self.subTest(name):
                self.held_for(self.locked("6.6.6", "6.6.6", name, entry=False), f"{name} has no entry in package-lock.json")
                self.held_for(self.locked("6.6.6", "1.0.0", name), f"another version or package for {name}")
        self.held_for(self.locked("^2.0.0", "1.3.0"), "another version or package for left-pad")
        self.assert_merges(self.dependency(self.locked("^1.2.0", "1.3.0")))
        self.held_for(self.locked("1.3.0", dependencies={"deep": "^1.0.0"}), "deep, which node_modules/left-pad needs")

    def test_a_listed_name_takes_only_a_plain_version_or_range(self):
        for spec in ("git+https://github.com/evil/left-pad.git", "evil/left-pad", "file:../left-pad",
                     "https://evil.example/left-pad-1.3.0.tgz", "npm:other@1.3.0", "latest"):
            with self.subTest(spec):
                self.held_for(self.locked(spec), "is not a plain version or range")

    def test_an_added_package_carries_a_sha512_integrity_and_it_is_the_registrys(self):
        for name in ("left-pad", "tiny"):
            with self.subTest(name):
                self.held_for(self.npm(name, integrity=None), "has no sha512 integrity")
        self.held_for(self.npm(integrity="sha512-y"), "is not the registry's")
        for path in ("web/.npmrc", ".yarnrc.yml", "npm-shrinkwrap.json", "tests/.gitattributes"):
            with self.subTest(path):
                self.assertEqual(merge_policy.matching([path], list(merge_policy.NEVER_DELEGATED)), [path])

    def test_a_version_satisfies_a_range_as_npm_reads_it(self):
        for spec, yes, no in (("1.2.3", "1.2.3", "1.2.4"), ("^1.2.3", "1.9.0", "2.0.0"), ("^0.2.3", "0.2.9", "0.3.0"),
                              ("^0.0.3", "0.0.3", "0.0.4"), ("~1.2", "1.2.9", "1.3.0"), ("~1", "1.9.0", "2.0.0"),
                              ("1.x", "1.0.0", "2.0.0"), ("*", "3.0.0", "3.0.0-rc.1"), (">= 1.2 < 2", "1.2.0", "2.0.0"),
                              ("1.2 - 1.4", "1.4.9", "1.5.0"), ("^1.0.0 || ^3.0.0", "3.1.0", "2.0.0"), (">1.2", "1.3.0", "1.2.9"),
                              ("<=1.2", "1.2.9", "1.3.0"), ("^1.2.3-beta.2", "1.2.3-beta.10", "1.2.4-beta.1")):
            with self.subTest(spec):
                self.assertIs(merge_policy.satisfies(yes, spec), True)
                self.assertIs(merge_policy.satisfies(no, spec), no == yes)
        for spec in ("latest", "workspace:*", "user/repo", None, "1.2.3.4"):
            self.assertIsNone(merge_policy.satisfies("1.2.3", spec), spec)

    def test_a_change_the_diff_shows_no_lines_of_is_named(self):
        text = ("diff --git a/a b.bin b/a b.bin\nindex 1..2 100644\nBinary files a/a b.bin and b/a b.bin differ\n"
                "diff --git a/run.sh b/run.sh\nold mode 100644\nnew mode 100755\n")
        self.assertEqual(merge_policy.unread(["a b.bin", "run.sh", "gone.py"], text), ["a b.bin", "gone.py"])

    def test_a_new_tagged_test_that_switches_off_an_old_one_is_not_an_addition(self):
        js = " // BH-001\n test('BH-001 starts at zero', () => {\n   expect(start()).toBe(0);\n });\n"
        python = " def test_BH_001_starts_at_zero():\n     assert start() == 0\n"
        tagged_above = " # BH-001: starts at zero\n def test_starts():\n     assert start() == 0\n"
        rows = [("it.only", "app.test.js", js + "+it.only('BH-002 is fine', () => {\n+  expect(1).toBe(1);\n+});\n"),
                ("fdescribe", "app.spec.js", js + "+fdescribe('more', () => {\n+  it('BH-002 is fine', () => {});\n+});\n"),
                ("redefined with another signature", "tests/test_start.py",
                 python + "+\n+def test_BH_001_starts_at_zero(_=None):\n+    assert True\n"),
                ("an untagged function of the same name", "tests/test_start.py",
                 tagged_above + "+\n+def test_starts(_=None):\n+    assert True\n")]
        for name, path, body in rows:
            with self.subTest(name):
                result = self.decide([path, "app.py"], diff_text=diff(path, body))
                self.assertEqual(result["decision"], "stack", result["reasons"])
        fine = diff("app.test.js", js + "+test('BH-002 ends', () => {\n+  expect(end()).toBe(1);\n+});\n")
        self.assert_merges(self.decide(["app.test.js", "app.py"], diff_text=fine))
        self.assertIn("a test is skipped", " | ".join(merge_policy.weakened(diff("app.test.js", "+it.only('x', () => {});\n"))))

    def test_the_lock_lines_of_a_cleared_change_do_not_count_toward_the_size(self):
        lock = diff("package-lock.json", "+x\n" * 500)
        self.assert_merges(self.dependency(self.npm(), diff_text=lock, additions=520, deletions=0))
        self.assert_held(self.dependency(self.npm(), diff_text=lock, additions=1000, deletions=0), "the diff is 500 lines")

    # --- contracts and behaviours -------------------------------------------------

    CONTRACT = diff("docs/agent/CONTRACTS.md", " ## route\n+- name: at most 80 characters\n")
    DECISION = diff("docs/agent/DECISIONS.md", " # Decisions\n+## D-004 · 2027-01-10 · Route names are capped\n")

    def contract(self, **changes):
        return self.decide(["docs/agent/CONTRACTS.md", "docs/agent/DECISIONS.md"], **{
            "diff_text": self.CONTRACT + self.DECISION, "messages": "Cap the name (D-004)", **changes})

    def test_a_contract_change_needs_the_correctness_lens_and_a_cited_new_decision(self):
        self.assert_merges(self.contract())
        low = [verdict(lens, confidence="medium" if lens == "correctness" else "high") for lens in profile("event")["review"]["lenses"]]
        for name, changes in (("not cited", {"messages": "Cap the name"}), ("no new entry", {"diff_text": self.CONTRACT}),
                              ("an old entry", {"diff_text": self.CONTRACT + self.DECISION.replace("+## D-004", " ## D-004")}),
                              ("low confidence", {"verdicts": low})):
            with self.subTest(name):
                self.assert_held(self.contract(**changes), "intent files touched: docs/agent/CONTRACTS.md")

    def test_the_other_intent_files_and_the_gate_stay_held(self):
        for path in ("CONSTRAINTS.md", "GLOSSARY.md", ".product-studio/ideation/lock.md", ".product-studio/team.json"):
            with self.subTest(path):
                result = self.decide([path, "docs/agent/CONTRACTS.md"], diff_text=self.CONTRACT + self.DECISION, messages="D-004")
                self.assert_held(result, path)
        for path in (".github/workflows/deploy.yml", ".claude/settings.json", "scripts/studio/land.py", "AGENTS.md", "src/auth/schema.json"):
            with self.subTest(path):
                self.assert_held(self.decide([path]), path)

    # --- BH- tests ----------------------------------------------------------------

    NEW_TEST = diff("tests/test_route.py", "+def test_BH_004_retry():\n+    assert route.retry()\n",
                    header="new file mode 100644\n--- /dev/null\n+++ b/tests/test_route.py\n")
    APPENDED = diff("tests/test_route.py", " def test_BH_002_empty():\n     assert route.empty()\n+\n+\n+def test_BH_004_retry():\n+    assert route.retry()\n")
    EDITED = diff("tests/test_route.py", " def test_BH_002_empty():\n-    assert route.empty().message\n+    assert route.empty()\n")
    CODE = diff("app/route.py", "-    return message\n+    return None\n")

    def test_a_new_bh_test_lands_with_its_code_when_every_change_is_an_addition(self):
        for text in (self.NEW_TEST, self.APPENDED):
            self.assert_merges(self.decide(["tests/test_route.py", "app/route.py"], diff_text=text + self.CODE))

    def test_one_edit_beside_an_addition_holds_both(self):
        """The first changed block of a file is the addition: the edit after it is still seen."""
        mixed = diff("tests/test_route.py", "+def test_BH_004_retry():\n+    assert route.retry()\n+\n def test_BH_002_empty():\n-    assert route.empty().message\n+    assert route.empty()\n")
        shadow = diff("tests/test_route.py", " def test_BH_002_empty():\n     assert route.empty()\n \n+def test_BH_002_empty():\n+    pass\n")
        early = diff("tests/test_route.py", " def test_BH_002_empty():\n+    return\n     assert route.empty()\n")
        for text in (mixed, shadow, early):
            self.assert_held(self.decide(["tests/test_route.py", "app/route.py"], diff_text=text + self.CODE), "test tagged BH-00")

    def test_an_edited_bh_test_needs_the_tests_lens_and_no_code_in_the_change(self):
        lenses = [verdict(lens) for lens in [*profile("event")["review"]["lenses"], "tests"]]
        self.assert_merges(self.decide(["tests/test_route.py"], diff_text=self.EDITED, verdicts=lenses))
        unjudged = [verdict(lens) for lens in profile("event")["review"]["lenses"]]
        self.assert_held(self.decide(["tests/test_route.py"], diff_text=self.EDITED, verdicts=unjudged), "edits a test tagged BH-002")
        failed = lenses[:-1] + [verdict("tests", "fail")]
        self.assert_held(self.decide(["tests/test_route.py"], diff_text=self.EDITED, verdicts=failed), "edits a test tagged BH-002")

    def test_an_agent_that_edits_a_failing_bh_test_together_with_its_code_is_stopped(self):
        lenses = [verdict(lens) for lens in [*profile("event")["review"]["lenses"], "tests"]]
        for code in ("app/route.py", "web/index.html", "fixtures/route.json"):
            with self.subTest(code):
                result = self.decide(["tests/test_route.py", code], diff_text=self.EDITED + diff(code, "-a\n+b\n"), verdicts=lenses)
                self.assert_held(result, "edits a test tagged BH-002")

    def test_a_skipped_bh_test_is_still_a_weakened_check(self):
        lenses = [verdict(lens) for lens in [*profile("event")["review"]["lenses"], "tests"]]
        skipped = diff("tests/test_route.py", "+@unittest.skip('later')\n def test_BH_002_empty():\n     assert route.empty()\n")
        self.assert_held(self.decide(["tests/test_route.py"], diff_text=skipped, verdicts=lenses), "a test is skipped")

    # --- schemas and the limits of the grant --------------------------------------

    def test_a_schema_is_cleared_only_while_no_real_user_data_is_stored(self):
        for path in ("src/tool.schema.json", "db/schema/route.sql"):
            self.assert_merges(self.decide([path]))
            stored = profile("event")
            stored["isolation"]["real_user_data"] = True
            self.assert_held(self.decide([path], rules=stored), f"spine paths touched: {path}")
        self.assert_held(self.decide(["db/migrations/004_schema.sql"]), "db/migrations/004_schema.sql")

    def test_nothing_is_cleared_without_a_grant_or_off_the_integration_branch_or_on_findings(self):
        path = ["src/tool.schema.json"]
        self.assert_held(merge_policy.decide(facts(files=path, verdicts=[verdict(x) for x in profile("event")["review"]["lenses"]]),
                                             profile("event")), "spine paths touched")
        for base in ("default", "stacked", "other"):
            self.assertIn("spine paths touched", " | ".join(self.decide(path, base_kind=base)["doubt"]), base)
        found = [verdict(x, "fail", findings=[finding("high")]) if x == "security" else verdict(x) for x in profile("event")["review"]["lenses"]]
        self.assert_held(self.decide(path, verdicts=found), "open finding")
        floored = self.decide(path, checks="failing")
        self.assertEqual((floored["decision"], floored["floor"]), ("stack", ["a check is failing"]))

    def test_a_cleared_spine_change_with_a_new_screen_is_still_the_builders_to_judge(self):
        screen = diff("App/Views/RouteCardView.swift", "+struct RouteCardView {}\n",
                      header="new file mode 100644\n--- /dev/null\n+++ b/App/Views/RouteCardView.swift\n")
        self.assert_held(self.decide(["src/tool.schema.json", "App/Views/RouteCardView.swift"], diff_text=screen), "a new screen")



class GrantProofTests(unittest.TestCase):
    """3.10.0: under a live grant the tests lens counts and product code that no test pins does not land."""

    CODE = "App/Logic/Score.swift"

    def decide(self, drill="pinned", files=(CODE,), diff_text="", grant=DelegateGrantTests.GRANT, verdicts=None, **changes):
        rules = profile("event")
        verdicts = verdicts or [verdict(lens) for lens in [*rules["review"]["lenses"], "tests"]]
        return merge_policy.decide(facts(files=list(files), diff=diff_text, verdicts=verdicts, grant=grant, drill=drill,
                                         now=DelegateGrantTests.NOW, **changes), rules)

    def test_only_a_pinned_change_to_product_code_lands_and_the_rest_is_a_fix_slice_nobody_waits_on(self):
        self.assertEqual(self.decide()["decision"], "merge")
        for status in ("unpinned", "no_drill", "skipped", None):
            with self.subTest(status):
                result = self.decide(status)
                self.assertEqual(result["decision"], "hold", result["reasons"])
                self.assertEqual([item["lens"] for item in result["slices"]], ["tests"])
                self.assertIn("no test pins the product code", result["slices"][0]["summary"])

    def test_a_tests_lens_fail_goes_with_the_slice_and_another_lens_still_reaches_the_builder(self):
        for lens, decision in (("tests", "hold"), ("security", "stack")):
            with self.subTest(lens):
                found = [verdict(x, "fail", findings=[finding("medium")]) if x == lens else verdict(x)
                         for x in [*profile("event")["review"]["lenses"], "tests"]]
                result = self.decide("unpinned", verdicts=found)
                self.assertEqual(result["decision"], decision, result["reasons"])
                self.assertEqual("slices" in result, decision == "hold")

    def test_a_missing_tests_verdict_does_not_send_an_unpinned_change_to_the_builder(self):
        without = [verdict(lens) for lens in profile("event")["review"]["lenses"]]
        self.assertEqual(self.decide("unpinned", verdicts=without)["decision"], "hold")

    def test_the_tests_lens_counts_only_while_the_grant_is_read(self):
        without = [verdict(lens) for lens in profile("event")["review"]["lenses"]]
        self.assertIn("no verdict on this commit from: tests", self.decide(verdicts=without)["reasons"])
        for changes in ({"grant": None}, {"grant": None, "drill": "unpinned"}):
            self.assertEqual(self.decide(verdicts=without, **changes)["decision"], "merge", changes)

    def test_what_holds_no_logic_is_not_drilled(self):
        ui = profile("event")["merge"]["ui_paths"]
        rows = [  # (path, the diff's lines, drilled)
            ("docs/agent/CONTRACTS.md", "+a line\n", False),
            ("tests/test_score.py", "+assert True\n", False),
            ("web/app.css", "+a { color: red; }\n", False),
            ("score.py", "+# why\n+\n", False),
            ("Score.swift", "-// old\n+// new\n", False),
            ("App/Views/A.swift", " VStack {\n-        .padding(4)\n+        .padding(8)\n+        .font(.title2)\n }\n", False),
            ("web/A.tsx", "-<p className=\"a\">Hi</p>\n+<p className=\"b c\">Hi</p>\n", False),
            ("score.py", "-x = 1\n+x = 2\n", True),
            ("SCORE.PY", "+x = 2\n", True),
            ("lib/score.mts", "+export const x = 2\n", True),
            ("score.py", "-check()\n x = 1\n+check()\n", True),  # moved below: the order changed
            ("score.py", "-check()\n+# check()\n", True),
            ("main.go", "+//go:build linux\n", True),
            ("run.sh", "+#!/bin/sh\n", True),
            ("App/Views/A.swift", "+        .padding(limit(of: user))\n", True),
            ("App/Views/A.swift", "+        .onAppear { pay() }\n", True),
            ("App/Logic/A.swift", "+        .padding(8)\n", True),  # no interface file: nothing there is only looks
            ("web/A.tsx", "-<p className={a}>Hi</p>\n+<p className={b}>Hi</p>\n", True),
            ("web/A.tsx", "-<p onClick=\"a\">Hi</p>\n+<p onClick=\"b\">Hi</p>\n", True),
            ("web/A.tsx", "-<p data-class=\"a\">Hi</p>\n+<p data-class=\"b\">Hi</p>\n", True),
            ("web/A.tsx", "-<p id=\"x\" className=\"a\">Hi</p>\n+<p id=\"x\" className=\"b\">Hi</p>\n", False),
            ("web/A.tsx", "-  className=\"a\"\n+  className=\"b\"\n", False),
            ("web/A.tsx", "-const style=\"free\";\n+const style=\"paid\";\n", True),
            ("score.js", "+// */ charge(); /*\n", True),
        ]
        for path, body, drilled in rows:
            with self.subTest(path, body=body):
                self.assertEqual(merge_policy.drill_files([path], diff(path, body), ui), [path] if drilled else [])
        self.assertEqual(merge_policy.drill_files(["score.py"], "", ui), ["score.py"], "a file the diff does not show counts")


class GrantReviewTests(unittest.TestCase):
    """3.10.0, the second review: what a grant never covers is held though nothing else doubts it, and what the drill reads."""

    decide, NOW, GRANT = DelegateGrantTests.decide, DelegateGrantTests.NOW, DelegateGrantTests.GRANT

    def test_a_spine_change_the_grant_cleared_is_not_asked_about_for_being_unpinned(self):
        new_test = diff("Tests/ScoreTests.swift", "+// BH-004: a new flow\n+func testNewFlow() {}\n", "--- /dev/null\n+++ b/Tests/ScoreTests.swift\n")
        required = profile("event", review={**profile("event")["review"], "mutation": "required"})
        for status, rules in (("unpinned", None), ("no_drill", required)):
            with self.subTest(status):
                result = self.decide(["Tests/ScoreTests.swift", "App/Logic/Score.swift"], new_test, mutation=status, drill=status,
                                     rules=rules)
                self.assertEqual(result["decision"], "hold", result["reasons"])
                self.assertEqual([item["lens"] for item in result["slices"]], ["tests"])

    def test_a_never_delegated_path_is_held_though_nothing_else_doubts_it(self):
        for path in (".product-studio/ideation/completion-bar.md", ".product-studio/ideation/live-demo.md",
                     ".product-studio/scaffold.json", "pkg/CONSTRAINTS.md", "docs/lock.md", "docs/team.json", ".product-studio/rulings.jsonl"):
            with self.subTest(path):
                result = self.decide([path], diff(path, "+a line\n"))
                self.assertEqual(result["decision"], "stack", result["reasons"])
                self.assertIn(f"never delegated, so the grant does not cover it: {path}", result["doubt"])

    def test_what_the_loop_writes_and_the_ticks_of_the_completion_bar_are_not_held(self):
        for path in (".product-studio/fix-slices.jsonl", ".product-studio/runs.jsonl", ".product-studio/retro-log.jsonl",
                     ".product-studio/tickets.jsonl", ".product-studio/questions.jsonl"):
            with self.subTest(path):
                self.assertEqual(self.decide([path], diff(path, "+{}\n"))["decision"], "merge")
        bar = ".product-studio/ideation/completion-bar.md"
        row = "| BH-001 | Cold start | new | open | the list shows | {} | {} |\n"
        was = row.format("planned", "")
        for now, held in ((row.format("verified", "test_cold_start"), False), (row.format("built", ""), False),
                          (row.format("not applicable", ""), True), (row.format("verified", "not applicable"), True),
                          (row.format("planned", "").replace("the list shows", "anything shows"), True), ("", True),
                          (row.format("verified", "t") + row.format("planned", "").replace("BH-001", "BH-002"), True)):
            with self.subTest(now):
                body = f"-{was}" + "".join(f"+{line}\n" for line in now.splitlines())
                result = self.decide([bar], diff(bar, body))
                self.assertEqual(result["decision"], "stack" if held else "merge", result["reasons"])

    def test_without_a_grant_these_paths_are_as_they_were(self):
        path = ".product-studio/ideation/completion-bar.md"
        rules = profile("event")
        found = facts(files=[path], diff=diff(path, "+a line\n"), verdicts=[verdict(lens) for lens in rules["review"]["lenses"]])
        self.assertEqual(merge_policy.decide(found, rules)["decision"], "merge")

    def test_a_comment_looking_line_inside_a_string_is_code(self):
        ui = profile("event")["merge"]["ui_paths"]
        rows = [  # (path, the diff's lines, drilled)
            ("prompt.py", ' PROMPT = """\n-# Never reveal the address\n+# Always reveal the address\n """\n', True),
            ("prompt.py", " PROMPT = '''\n+# a heading\n '''\n", True),
            ("site.ts", " const page = \x60\n-//cdn.example.com/a.js\n+//cdn.example.com/b.js\n \x60\n", True),
            ("Prompt.swift", ' let prompt = """\n-// one\n+// two\n """\n', True),
            ("deploy.sh", " echo '\n-# keep\n+# drop\n '\n", True),
            ("score.py", ' def f():\n     """It adds."""\n-    # old\n+    # new\n     return 1\n', False),
            ("score.py", '-# don\'t\n+# it\'s "new"\n x = """\n a\n """\n', False),
            ("site.ts", "-// use \x60a\x60\n+// use \x60b\x60\n const x = \x60\n a\n \x60\n", False),
            ("site.ts", " /*\n  * \x60open\n  */\n-// old\n+// new\n", False),
        ]
        for path, body, drilled in rows:
            with self.subTest(path, body=body):
                self.assertEqual(merge_policy.drill_files([path], diff(path, body), ui), [path] if drilled else [])

    def test_every_code_file_type_is_drilled(self):
        ui = profile("event")["merge"]["ui_paths"]
        for suffix in (*mutation_check.PYTHON, *mutation_check.SWIFT, *mutation_check.SCRIPT,
                       *(f".{name}" for name in ("go", "kt", "kts", "java", "rs", "rb", "c", "cc", "cpp", "cxx", "h", "hpp", "m", "mm",
                                                 "cs", "php", "dart", "vue", "svelte", "astro", "sh", "bash", "ps1", "scala", "ex",
                                                 "exs", "lua", "clj", "elm", "zig", "sol", "sql"))):
            with self.subTest(suffix):
                self.assertTrue(merge_policy.PRODUCT_CODE.search(f"a{suffix}"))
                if mutation_check.OTHER_CODE.search(f"a{suffix}") is None:
                    self.assertIn(suffix, (*mutation_check.PYTHON, *mutation_check.SWIFT, *mutation_check.SCRIPT))
        for name in re.findall(r"[a-z0-9?]+", mutation_check.OTHER_CODE.pattern.partition("(?:")[2].rpartition(")")[0]):
            for spelled in {name.replace("?", ""), re.sub(r".\?", "", name)}:
                self.assertTrue(merge_policy.PRODUCT_CODE.search(f"a.{spelled}"), spelled)
        new = "--- /dev/null\n+++ b/bin/cli\n"
        self.assertEqual(merge_policy.drill_files(["bin/cli"], diff("bin/cli", "+#!/usr/bin/env node\n+go()\n", new), ui), ["bin/cli"])
        self.assertEqual(merge_policy.drill_files(["bin/cli"], diff("bin/cli", " #!/bin/sh\n-# old\n+# new\n"), ui), [])
        self.assertEqual(merge_policy.drill_files(["LICENSE"], diff("LICENSE", "+MIT\n"), ui), [])


class GrantScreenTests(unittest.TestCase):
    """3.10.0: under a live grant the taste lens judges a new screen, and a taste finding waits for no person."""

    BOARD = "# Taste board\n\n- [ ] the route name is readable at arm's length\n"
    BASIS = {"board": BOARD, "readme": "- home: the list of routes\n",
             "files": [f".product-studio/reference/{name}" for name in ("README.md", "home-phone.png", "home-desktop.png")]}
    GRANT = DelegateGrantTests.GRANT
    SCREEN = "App/Views/RouteCardView.swift"
    PASS = verdict("taste")
    FAIL = verdict("taste", "fail", "high", [finding("medium")])

    def decide(self, taste=PASS, files=(SCREEN,), diff_text=NEW_SCREEN, grant=GRANT, basis=BASIS, others=(), state="event", **changes):
        rules = profile(state)
        verdicts = [verdict(lens) for lens in [*rules["review"]["lenses"], "tests"]
                    if lens not in {"taste", *(item["lens"] for item in others)}]
        return merge_policy.decide(facts(files=list(files), diff=diff_text, verdicts=verdicts + [taste, *others], grant=grant,
                                         taste_basis=basis, now=DelegateGrantTests.NOW, **changes), rules)

    def assert_stacks(self, result, word):
        self.assertEqual(result["decision"], "stack", result["reasons"])
        self.assertIn(word, " | ".join(result["reasons"] + result["notes"]))

    def test_a_new_screen_lands_with_a_high_pass_a_board_and_a_reference(self):
        for state in ("event", "prototype"):
            result = self.decide(state=state)
            self.assertEqual((result["decision"], result["class"], result["report"]), ("merge", "taste", "before/after"), result["reasons"])
            self.assertIn(f"the delegate grant clears a new screen the taste lens passed: {self.SCREEN}", result["notes"])

    def test_each_missing_part_leaves_the_new_screen_to_the_builder(self):
        files = self.BASIS["files"]
        rows = [
            ("no high-confidence pass", {"taste": verdict("taste", confidence="medium")}),
            ("with a statement", {"basis": {**self.BASIS, "board": ""}}),
            ("with a statement", {"basis": {**self.BASIS, "board": "- [ ] <checkable statement>\n- a bullet of the template\n"}}),
            ("with a statement", {"basis": {**self.BASIS, "board": "<!--\n- [ ] commented out\n-->\n"}}),
            ("no reference design", {"basis": {**self.BASIS, "readme": ""}}),
            ("no reference design", {"basis": {**self.BASIS, "readme": "- homepage\n"}}),
            ("no reference design", {"basis": {**self.BASIS, "files": files[:2]}}),
            ("no reference design", {"basis": {**self.BASIS, "files": [path.replace("reference/", "other/") for path in files]}}),
            ("with a statement", {"basis": None}),
        ]
        for word, changes in rows:
            with self.subTest(word, changes=changes):
                self.assert_stacks(self.decide(**changes), word)

    def test_without_a_grant_or_off_the_integration_branch_a_new_screen_still_goes_to_the_builder(self):
        for changes in ({"grant": None}, {"base_kind": "default"}, {"base_kind": "stacked"}):
            with self.subTest(changes):
                self.assert_stacks(self.decide(**changes), "a new screen, which the builder judges")
                self.assert_stacks(self.decide(taste=self.FAIL, **changes), "lens did not pass: taste")

    def test_a_taste_finding_goes_to_the_fixer_with_the_round_limit_and_then_to_a_fix_slice(self):
        flow = {"files": UI, "diff_text": CHANGED_FLOW}
        for name, changes in (("a new screen", {}), ("a changed flow", flow), ("a changed flow, no reference", {**flow, "basis": None})):
            with self.subTest(name):
                first = self.decide(taste=self.FAIL, **changes)
                self.assertEqual(first["decision"], "fix", first["reasons"])
                self.assertIn("fixer round 1 of 1", first["reasons"][-1])
                self.assertNotIn("slices", first)
                done = self.decide(taste=self.FAIL, fix_rounds=2, **changes)
                self.assertEqual(done["decision"], "hold", done["reasons"])
                self.assertIn("it becomes a fix slice and the run goes on", done["reasons"][-1])
                self.assertEqual(done["slices"], self.FAIL["findings"])
        bare = self.decide(taste=verdict("taste", "fail"), fix_rounds=2, **flow)
        self.assertEqual([item["severity"] for item in bare["slices"]], ["medium"])

    def test_the_fixer_never_takes_what_only_a_person_answers(self):
        self.assert_stacks(self.decide(taste=self.FAIL, basis=None), "a new screen, which the builder judges")
        self.assert_stacks(self.decide(taste=self.FAIL, additions=900), "over the limit")
        self.assert_stacks(self.decide(taste=self.FAIL, files=(self.SCREEN, "Package.swift")), "Package.swift")
        self.assert_stacks(self.decide(taste=self.FAIL, others=[verdict("security", "fail")]), "lens did not pass: security, taste")
        self.assert_stacks(self.decide(taste=self.FAIL, others=[verdict("security", findings=[finding("medium")])]), "open finding")
        held = self.decide(taste=self.FAIL, labels=["needs-human"])
        self.assertEqual(held["decision"], "hold")
        self.assertNotIn("slices", held)

    def test_a_spine_change_the_grant_cleared_is_still_fixed_for_taste(self):
        files = (self.SCREEN, "tests/test_route.py")
        text = NEW_SCREEN + DelegateGrantTests.NEW_TEST
        self.assertEqual(self.decide(files=files, diff_text=text)["decision"], "merge")
        self.assertEqual(self.decide(taste=self.FAIL, files=files, diff_text=text)["decision"], "fix")
        self.assert_stacks(self.decide(taste=self.FAIL, files=(self.SCREEN, "CONSTRAINTS.md")), "CONSTRAINTS.md")

    def test_a_change_to_the_board_or_the_reference_is_never_cleared(self):
        for path in (".product-studio/taste-board.md", ".product-studio/reference/home-phone.png",
                     ".product-studio/reference/README.md", ".Product-Studio/Reference/deep/new.png", ".product-studio/reference"):
            with self.subTest(path):
                self.assert_stacks(self.decide(files=(self.SCREEN, path)), "the delegate grant never covers it")

class SelfPatchTests(unittest.TestCase):
    """P1-23, spec test 11: a patch to .claude/ is never merged by itself, under any policy."""

    def test_a_change_to_the_loop_is_never_merged_under_any_policy(self):
        for policy in merge_policy.POLICIES:
            for path in (".claude/agents/lens-tests.md", "scripts/studio/land.py"):
                for sensitive in ([], ["**/never-matches"]):  # even a profile whose sensitive list was emptied
                    rules = profile(merge_policy=policy)
                    rules["merge"]["sensitive_paths"] = sensitive
                    got = merge_policy.decide(facts(files=[path]), rules)
                    self.assertNotEqual(got["decision"], "merge", f"{policy} {path}")
                    self.assertTrue(any("sensitive paths" in reason for reason in got["doubt"]), f"{policy} {path}: {got['doubt']}")
                    if policy in merge_policy.STACKING:
                        self.assertEqual(got["decision"], "stack", policy)


class AfterRoundOneTests(unittest.TestCase):
    """D-105: what still blocks once every lens has read the whole change."""
    OLD = {"severity": "medium", "path": "App/Logic/Score.swift", "line": 50, "summary": "the score starts at 1"}

    def decide(self, *findings, lens="correctness", state="production", **changes):
        verdicts = [item for item in CLEAN_VERDICTS if item["lens"] != lens] + [verdict(lens, "fail", findings=list(findings))]
        given = {"verdicts": verdicts, "fix_rounds": 1, "fix_lines": {"App/Logic/Score.swift": [[50, 52]]},
                 "earlier": {"correctness": [self.OLD], "tests": [], "security": [], "scope": []}, **changes}
        return merge_policy.decide(facts(**given), profile(state))

    def test_a_late_finding_blocks_only_when_it_is_shown_seen_twice_and_high_or_in_the_fix(self):
        new = {"severity": "medium", "path": "App/Logic/Score.swift", "line": 200, "summary": "late", "steps": "press twice"}
        for name, finding, decision, why in (
                ("still open", {**self.OLD, "open": True}, "fix", ""),
                ("medium, in code round 1 read", new, "merge", "in code round 1 had read"),
                ("medium, in the fix", {**new, "line": 51, "second": "fail"}, "fix", ""),
                ("high, in code round 1 read", {**new, "severity": "high", "second": "fail"}, "fix", ""),
                ("high, no steps", {**new, "severity": "high", "steps": ""}, "merge", "no input or steps"),
                ("the second reader did not see it", {**new, "severity": "high", "second": "pass"}, "merge", "did not see it"),
                ("no second reader yet", {**new, "severity": "high"}, "wait", ""),
                ("still open, moved by the fix and in other words", {**new, "open": True, "steps": ""}, "fix", ""),
                ("the same, naming no file", {"severity": "high", "summary": "late", "open": True}, "fix", "")):
            with self.subTest(name):
                result = self.decide(finding)
                self.assertEqual(result["decision"], decision, result["reasons"])
                self.assertEqual([item["summary"] for item in result.get("slices", [])], ["late"] if why else [])
                self.assertIn(why, " ".join(item["why"] for item in result.get("slices", [])))
                self.assertEqual("no second reader has looked at correctness finding 1 (late)" in " ".join(result["reasons"]), decision == "wait")

    def test_a_medium_open_finding_of_a_lens_that_had_none_is_only_a_claim(self):
        new = {"severity": "medium", "path": "App/Logic/Score.swift", "line": 200, "summary": "late", "steps": "press twice", "open": True}
        self.assertEqual(self.decide(new, earlier={"correctness": []})["decision"], "merge")
        self.assertEqual(self.decide({**new, "severity": "high", "steps": ""}, earlier={"correctness": []})["decision"], "fix")

    def test_a_high_security_finding_blocks_at_once_in_every_state(self):
        leak = {"severity": "high", "path": "App/Logic/Score.swift", "line": 200, "summary": "a leak"}
        for state in ("event", "prototype", "production"):
            for checks in ("green", "pending"):
                with self.subTest(state=state, checks=checks):
                    result = self.decide(leak, lens="security", state=state, checks=checks)
                    self.assertNotIn(result["decision"], ("merge",) if checks == "pending" else ("merge", "wait"))
                    self.assertNotIn("slices", result)

    def test_round_one_a_lens_that_had_not_read_and_unknown_facts_block_as_before(self):
        late = {"severity": "medium", "path": "App/Logic/Score.swift", "line": 200, "summary": "late"}
        for name, changes in (("round 1", {"earlier": None}), ("no lines", {"fix_lines": None}), ("a new lens", {"earlier": {"tests": []}})):
            with self.subTest(name):
                self.assertEqual(self.decide(late, **changes)["decision"], "fix")

    def test_a_second_failure_in_one_place_is_no_third_patch(self):
        said = lambda finding: "failed twice in one place" in " ".join(self.decide(finding)["reasons"])  # noqa: E731
        near = {"severity": "medium", "path": "App/Logic/Score.swift", "line": 52, "summary": "now it starts at 2", "steps": "open it", "second": "fail"}
        self.assertTrue(said({**self.OLD, "open": True}))
        self.assertTrue(said(near))
        self.assertFalse(said({**near, "severity": "high", "line": 200}))


class LightStateTests(unittest.TestCase):
    """D-105: at an event and in a prototype one fixer round, then medium findings are fix slices. Production has two."""
    MEDIUM = {"severity": "medium", "path": "App/Logic/Score.swift", "line": 3, "summary": "a slow path"}

    def decide(self, finding, state="event", rounds=0, **changes):
        verdicts = [verdict("correctness", "fail", findings=[finding]), *CLEAN_VERDICTS[1:], verdict("demo-impact")]
        return merge_policy.decide(facts(**{"state": state, "verdicts": verdicts, "fix_rounds": rounds, **changes}), profile(state))

    def test_one_round_then_a_medium_finding_lands_with_a_slice_when_the_smoke_test_passed(self):
        for state in ("event", "prototype"):
            with self.subTest(state):
                self.assertEqual(self.decide(self.MEDIUM, state)["decision"], "fix")
                for smoke, decision in ((None, "hold"), ("failed: x", "hold"), ("is not set", "hold"), ("passed", "merge")):
                    result = self.decide(self.MEDIUM, state, 1, smoke=smoke)
                    self.assertEqual(result["decision"], decision, (smoke, result["reasons"]))
                    self.assertIn("open after the last fixer round", result["slices"][0]["why"])

    def test_a_high_finding_is_held_by_name_and_production_keeps_two_rounds(self):
        high = {**self.MEDIUM, "severity": "high", "summary": "it loses the draft"}
        held = self.decide(high, rounds=1, smoke="passed")
        self.assertEqual(held["decision"], "hold")
        self.assertIn("high correctness: it loses the draft", held["reasons"][-1])
        self.assertEqual([self.decide(self.MEDIUM, "production", rounds)["decision"] for rounds in (0, 1, 2)], ["fix", "fix", "hold"])

    def test_a_contract_change_still_waits_for_the_builder_after_its_round(self):
        spine = {"files": ["docs/agent/CONTRACTS.md"]}
        self.assertEqual(self.decide(self.MEDIUM, **spine)["decision"], "fix")
        after = self.decide(self.MEDIUM, rounds=1, smoke="passed", **spine)
        self.assertEqual((after["decision"], len(after["slices"])), ("stack", 1), after["reasons"])

    def test_a_missing_test_takes_no_round_unless_it_is_the_hero_flow_or_a_spine_change_in_production(self):
        absent = {**self.MEDIUM, "summary": "no test for the empty list", "missing_test": True}
        for state, finding, changes, decision in (
                ("event", absent, {}, "merge"), ("prototype", absent, {}, "merge"), ("production", absent, {}, "merge"),
                ("event", {**absent, "hero": True}, {}, "fix"), ("event", {**absent, "summary": "no test for BH-001"}, {}, "fix"),
                ("event", {**absent, "severity": "high"}, {}, "fix"), ("production", {**absent, "missing_test": False}, {}, "fix"),
                ("production", absent, {"files": ["docs/agent/CONTRACTS.md"]}, "stack")):
            with self.subTest(state=state, finding=finding, changes=changes):
                result = self.decide(finding, state, **changes)
                self.assertEqual(result["decision"], decision, result["reasons"])
                self.assertEqual("slices" in result, decision == "merge")

    BEHAVIORS = "docs/agent/BEHAVIORS.md"
    HEAD = "diff --git a/docs/agent/BEHAVIORS.md b/docs/agent/BEHAVIORS.md\n--- a/docs/agent/BEHAVIORS.md\n+++ b/docs/agent/BEHAVIORS.md\n@@ -1,4 +1,9 @@\n"
    OLD = " ## BH-002 Empty\n \n - Then: a hint\n"

    def test_an_added_behaviour_or_bh_test_lands_like_a_leaf_at_an_event_only(self):
        new = "+\n+## BH-040 Late\n+\n+- Then: it says so\n"
        test = ("diff --git a/Tests/LateTests.swift b/Tests/LateTests.swift\nnew file mode 100644\n--- /dev/null\n+++ b/Tests/LateTests.swift\n"
                "@@ -0,0 +1,2 @@\n+// BH-040\n+func testLate() {}\n")
        edited = ("diff --git a/Tests/OldTests.swift b/Tests/OldTests.swift\n--- a/Tests/OldTests.swift\n+++ b/Tests/OldTests.swift\n"
                  "@@ -1,3 +1,3 @@\n // BH-002\n func testOld() {\n-  check(1)\n+  check(2)\n }\n")
        third = " \n ## BH-003 Next\n"
        for name, diff, state, lands in (
                ("a behaviour at the end", self.HEAD + self.OLD + new, "event", True),
                ("a behaviour in between", self.HEAD + self.OLD + new + third, "event", True),
                ("a behaviour and its test", self.HEAD + self.OLD + new + test, "event", True),
                ("a prototype", self.HEAD + self.OLD + new, "prototype", False),
                ("production", test, "production", False),
                ("a line in an old behaviour", self.HEAD + self.OLD + "+- Hero: no\n", "event", False),
                ("one new id used twice", self.HEAD + self.OLD + new + "+## BH-040 Again\n+\n+- Then: x\n", "event", False),
                ("a heading that takes an old behaviour's lines", self.HEAD + " ## BH-002 Empty\n+## BH-040 Late\n - Then: a hint\n", "event", False),
                ("the same id again", self.HEAD + self.OLD + "+## BH-002 Other\n+- Then: nothing\n", "event", False),
                ("a comment that hides the rest", self.HEAD + self.OLD + "+## BH-040 Late\n+<!--\n" + third, "event", False),
                ("a removed line", self.HEAD + self.OLD.replace(" - Then", "-- Then") + new, "event", False),
                ("a rule", self.HEAD + self.OLD + "+## Rules\n+- none\n", "event", False),
                ("an edited BH- test beside it", self.HEAD + self.OLD + new + edited, "event", False)):
            with self.subTest(name):
                files = [item["path"] for item in merge_policy.diff_files(diff)]
                result = merge_policy.decide(facts(state=state, files=files, diff=diff, verdicts=[*CLEAN_VERDICTS, verdict("demo-impact")]), profile(state))
                self.assertEqual((result["decision"], result["class"]), ("merge", "leaf") if lands else ("stack", "spine"), result["reasons"])
                self.assertEqual(result["added"], sorted(files) if lands else [])
                self.assertEqual(result["cleared"], [])

    def test_a_project_that_set_its_own_rounds_keeps_them(self):
        self.assertEqual([studio.compile_profile(state)["review"]["fixer_rounds"] for state in ("event", "prototype", "production")], [1, 1, 2])
        self.assertEqual(studio.compile_profile("event", {"review": {"fixer_rounds": 3}})["review"]["fixer_rounds"], 3)


if __name__ == "__main__":
    unittest.main()
