# Production, the rest

Read the part that applies: the table rows before a release, a retro, a model change, a paid call or a doubted change lands; the leaf and spine bullets before a leaf with a doubt or a spine change lands; the last section before a test is added, retired or made faster.

## What changes, the rest

| Field | Value |
|---|---|
| Test loops (`testing.fast_cmd`, `testing.e2e_trigger`) | the everyday loop is `fast_cmd` (empty: `gates.test_cmd`); `gates.test_cmd`, the full suite, also runs when the diff matches `e2e_trigger` (empty: `merge.ui_paths`) and before a release. `studio.py set profile.testing.fast_cmd=<command>` |
| Suites by area (`testing.areas`) | empty: as above. A list of `{"name", "paths", "cmd"}`: a change runs the fast loop and the suites of the areas it touches, in every state; a file no area covers (documents aside) runs `gates.test_cmd`, and so do a checkpoint and a pull request into the release branch. An optional `"shards": 3` splits a long area over three CI jobs, each with `$SHARD` and `$SHARDS` for its command (`--shard=$SHARD/$SHARDS`). `studio.py set 'profile.testing.areas=[{"name": "web", "paths": ["web/**"], "cmd": "npm test -w web"}]'`. An optional `"slow": {"files": ["web/e2e/**"], "cmd": "node {file}"}` names browser or simulator files CI does not run: in a round `land.py verify` runs those of the touched areas, once per commit; before the merge `verify --all` runs every one, in trunk mode at the checkpoint |
| Time budgets (`testing.fast_budget_s`, `testing.ci_budget_min`) | 60 seconds for the fast loop, 10 minutes for a pull request's CI. The scaffold measures the loop once and says the number; `studio.py measure` does it again. `studio.py metrics` says where the time goes |
| Revert-and-rerun (`review.mutation`) | `required`: `scripts/studio/mutation_check.py` runs on every spine change |
| Citation check (`gates.citations`) | `all`: `scripts/studio/citation_check.py` fails the gate on a `(D-###)`, `(A-###)`, `(BH-###)` or `(Q-###)` in a tracked file that `docs/agent/DECISIONS.md`, `BEHAVIORS.md` or `OPEN_QUESTIONS.md` does not hold; the message names the file and the id (`studio.py decide ...`, or fix the id) |
| Doubt pass (`review.doubt`) | `spine`: before a spine slice is built, the session that builds it spawns `lens-doubt` (fresh, read-only, at most 3 cycles); its surviving objections go into the plan, never to a builder agent |
| Framework sources (`review.sources`) | `required`: the pull request body cites the doc, the deployment target's version and the access date; the correctness lens fails a pattern the doc contradicts and reports an uncited one as medium |
| UI proof (`review.ui_proof`) | `on`: a UI flow needs a proof file under `docs/agent/proof/<BH-id>/`; none is a doubt |
| Paid calls and private data | `guard_paid_run` denies a script labelled `# studio:paid <usd>` unless `.product-studio/paid-ok` names it; `guard_private_paths` guards `profile.merge.private_paths`; `studio.py private-check` fails the gate on a test that reads them |
| Trust ramp | leaf landings by the policy are audited after the fact, 1 in 5 per task type, 1 in 10 after 20 clean ones; `studio.py trust --escaped <pr> --type <t>` resets a type and prints the check to write (a `D-`). The report lists samples as proof, never as blockers |
| Release gate | `land.py promote` refuses without a filled `docs/agent/release.md` and a bar (or `none`) on each `block` constraint; `land.py release --stage <n> --crash-free <x>` prints advance, hold or rollback as one brief |
| Self-patch (`studio.py retro --patch`) and `studio.py consolidate` | a patch to `.claude/` or the bundle is a pull request, always sensitive, so it stacks; it needs a failure seen twice. `consolidate` is the weekly pass that flags stale ids, orphan notes, duplicate open decisions and date words (`friction.md`) |

## Spine, taste and leaf, the rest

- A leaf whose only doubt is a failed lens or an open finding gets the decision `fix` from `land.py auto` (exit 13), never `stack`. The fixer fixes the findings: `python3 scripts/studio/verdict.py round --pr <n>` counts the round, the lenses review the new commit, and `land.py auto` runs again. When the rounds in `profile.review.fixer_rounds` (2 by default, at most 3) are used up, the decision is `hold`: park the doubt as a `Q-` (an open question that blocks only this branch) or as a fix slice.
- Revert-and-rerun proves a test pins a spine change. On a spine change `land.py auto` runs `scripts/studio/mutation_check.py` once per head commit: in a temporary worktree at the head, it reverse-applies the part of the diff outside the test files and runs the fast loop (`profile.testing.fast_cmd`, else `profile.gates.test_cmd`). The working tree is never touched. The status goes to `<git dir>/studio/mutation/<sha>.json`, and each decision carries it as `mutation`: `pinned` (the tests fail with the change reverted), `unpinned` (they still pass), `no_drill` (no test command, or the diff has no part outside the tests), or `skipped` (the reverse patch does not apply, or the change is not spine). A test file is found by its path: a `tests/`, `Tests/`, `spec/` or `*Tests/` folder, or a name such as `test_*.py`, `*_test.go`, `*Tests.swift`, `*.test.ts`. A revert also fails a test that only checks a new function is there, so after `pinned` each function the change adds is stubbed to throw and the loop runs again, once for each; tests that still pass make it `unpinned`, and the record lists under `not_stub_checked` what has no stub. The loop runs once more at the end: one that fails there, or a function not reached in 25 minutes, is `no_drill`. An `unpinned` spine change is stacked with a question in its stack message: pin it with a `BH-` test first, or rule that it lands unpinned. A spine change with `no_drill` or `skipped` says so in its reasons. Answers: a spine change no test pins can be undone later without a failure (glendonize L.13).

## Fast loop and E2E budget

- Two loops. The fast loop is one command that starts no UI-test runner and drives no screen, and ends in about a minute: unit tests and one journey test per core flow. The UI suite (`gates.test_cmd`) runs when the diff matches the trigger and before a release; `land.py`, the tests lens and CI run the fast loop otherwise.
- A journey test drives the same view models (or stores, controllers) the screen uses, with fakes at the service boundary: network, storage, clock, system services. UI tests keep only what a journey test cannot see: layout, gestures, system UI and the accessibility tree, about 5% of the tests.
- Retiring UI tests: first audit every one as KEEP, KEEP+thin or DELETE. Delete a row only after its journey test catches a planted bug for that behavior. Deleting a `BH-` tagged test is a spine change, so it is stacked for the builder: the rule working, not a failure.
- Planted bugs: about 20 one-line bugs in the core flows, kept as data in `docs/agent/mutants.json`. `scripts/studio/planted_bugs.py` applies each one in a temporary worktree and runs the fast loop; every one must make it fail. Run it whenever tests are added or retired. Revert-and-rerun asks whether a test pins one spine change; this asks whether the fast loop catches the bugs that matter.
- A flaky test gets a cause, not a retry: run it alone, then on the commit before the change. Fix the cause, or record it as a `Q-` with both runs. Never rerun until it passes.

| Anti-pattern in a UI test | Instead |
|---|---|
| uses data or an order another test left | each test makes its own data and runs alone |
| a fixed sleep after a press, or one check that a state is there | wait for the state, with a time limit. This is code inside the test: an agent never polls for a command, it runs it in the foreground or ends its turn |
| a system prompt (permissions, notifications) checked once | watch for it until the expected state appears |
| a new browser or simulator file over 3 minutes | split it by flow |
| a drag or swipe of fixed points | size it from the screen |
| "any iPhone", "the first emulator", the default browser | pin the device or browser by its ID or version |
| the build cache in a temporary folder | a fixed cache path the next run reuses |

Answers: in Miseo the everyday loop went from 91 UI tests in about 46 minutes to 3,420 headless tests in about 14 seconds, 21 of 21 planted bugs failed it, and the 3 iPad failures were all test bugs (D-070).
