# Production, the rest

Read the part that applies: the table rows before a release, a retro, a model change, a paid call or a doubted change lands; the leaf and spine bullets before a leaf with a doubt or a spine change lands.

## What changes, the rest

| Field | Value |
|---|---|
| Revert-and-rerun (`review.mutation`) | `required`: `scripts/studio/mutation_check.py` runs on every spine change |
| Citation check (`gates.citations`) | `all`: `scripts/studio/citation_check.py` fails the gate on a `(D-###)`, `(A-###)`, `(BH-###)` or `(Q-###)` in a tracked file that `docs/agent/DECISIONS.md`, `BEHAVIORS.md` or `OPEN_QUESTIONS.md` does not hold; the message names the file and the id (`studio.py decide ...`, or fix the id) |
| Doubt pass (`review.doubt`) | `spine`: before a spine slice is built, the session that builds it spawns `lens-doubt` (fresh, read-only, at most 3 cycles); its surviving objections go into the plan, never to a builder agent |
| Framework sources (`review.sources`) | `required`: the pull request body cites the doc, the deployment target's version and the access date; the correctness lens fails a pattern the doc contradicts and reports an uncited one as medium |
| UI proof (`review.ui_proof`) | `on`: a UI flow needs a proof file under `docs/agent/proof/<BH-id>/`; none is a doubt |
| Paid calls and private data | `guard_paid_run` denies a script labelled `# studio:paid <usd>` unless `.product-studio/paid-ok` names it; `guard_private_paths` guards `profile.merge.private_paths`; `studio.py private-check` fails the gate on a test that reads them |
| Trust ramp | leaf landings are audited after the fact, 1 in 5 per task type, 1 in 10 after 20 clean ones; `studio.py trust --escaped <pr> --type <t>` resets a type and prints the check to write (a `D-`). The report lists samples as proof, never as blockers |
| Release gate | `land.py promote` refuses without a filled `docs/agent/release.md` and a bar (or `none`) on each `block` constraint; `land.py release --stage <n> --crash-free <x>` prints advance, hold or rollback as one brief |
| Self-patch (`studio.py retro --patch`) and `studio.py consolidate` | a patch to `.claude/` or the bundle is a pull request, always sensitive, so it stacks; it needs a failure seen twice. `consolidate` is the weekly pass that flags stale ids, orphan notes, duplicate open decisions and date words (`friction.md`) |

## Spine, taste and leaf, the rest

- A leaf whose only doubt is a failed lens or an open finding gets the decision `fix` from `land.py auto` (exit 13), never `stack`. The fixer fixes the findings: `python3 scripts/studio/verdict.py round --pr <n>` counts the round, the lenses review the new commit, and `land.py auto` runs again. When the rounds in `profile.review.fixer_rounds` are used up, the decision is `hold`: park the doubt as a `Q-` (an open question that blocks only this branch) or as a fix slice.
- Revert-and-rerun proves a test pins a spine change. On a spine change `land.py auto` runs `scripts/studio/mutation_check.py` once per head commit: in a temporary worktree at the head, it reverse-applies the part of the diff outside the test files and runs `profile.gates.test_cmd`. The working tree is never touched. The status goes to `<git dir>/studio/mutation/<sha>.json`, and each decision carries it as `mutation`: `pinned` (the tests fail with the change reverted), `unpinned` (they still pass), `no_drill` (no test command, or the diff has no part outside the tests), or `skipped` (the reverse patch does not apply, or the change is not spine). A test file is found by its path: a `tests/`, `Tests/`, `spec/` or `*Tests/` folder, or a name such as `test_*.py`, `*_test.go`, `*Tests.swift`, `*.test.ts`. An `unpinned` spine change is stacked with a question in its stack message: pin it with a `BH-` test first, or rule that it lands unpinned. A spine change with `no_drill` or `skipped` says so in its reasons. Answers: a spine change no test pins can be undone later without a failure (glendonize L.13).
