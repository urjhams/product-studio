# Production build

The build phase of the `production` state. What the state is and what it changes: `production-state.md`.

## Spine, taste and leaf

`merge_policy.py` computes the class from the diff, which `land.py` reads with git; no label an agent sets changes it. A **spine** change touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`, `.product-studio/ideation/lock.md`), adds, edits, deletes or skips a `BH-` tagged test, or touches a spine path: the irreversible classes, such as a schema, a migration, a cache format, auth and permissions, payments, a public API (`studio.py show profile.merge.spine_paths`; `profile.merge.spine_paths` and `spine_paths` in `.product-studio/team.json` add to the list, nothing removes from it). A **taste** change touches UI and no spine. Every other change is a **leaf**. The rules and the tag convention: `../../review-loop/references/merge-policy.md`.

- A leaf whose only doubt is a failed lens or an open finding gets the decision `fix` from `land.py auto` (exit 13), never `stack`. The verifier checks each finding (`verdict.py verify`, recorded for the commit), then the fixer fixes what is confirmed; a refuted finding counts for nothing, and a finding not yet checked gives the decision `wait` (exit 12): `python3 scripts/studio/verdict.py round --pr <n>` counts the round, the lenses review the new commit, and `land.py auto` runs again. When the rounds in `profile.review.fixer_rounds` are used up, the decision is `hold`: park the doubt as a `Q-` (an open question that blocks only this branch) or as a fix slice.
- A leaf with any other doubt is stacked as before: the policy not read from the base branch, changed gate files, an incomplete file list, a base other than the integration branch, a sensitive path, the size, the confidence, a lens that did not report. These guard the decision itself.
- A spine change is always stacked. Each finding on the commit is posted to the pull request as its own comment, with the lens verdict as advice: the ruling is the person's.
- Revert-and-rerun proves a test pins a spine change. On a spine change `land.py auto` runs `scripts/studio/mutation_check.py` once per head commit: in a temporary worktree at the head, it reverse-applies the part of the diff outside the test files and runs `profile.gates.test_cmd`. The working tree is never touched. The status goes to `<git dir>/studio/mutation/<sha>.json`, and each decision carries it as `mutation`: `pinned` (the tests fail with the change reverted), `unpinned` (they still pass), `no_drill` (no test command, or the diff has no part outside the tests), or `skipped` (the reverse patch does not apply, or the change is not spine). A test file is found by its path: a `tests/`, `Tests/`, `spec/` or `*Tests/` folder, or a name such as `test_*.py`, `*_test.go`, `*Tests.swift`, `*.test.ts`. An `unpinned` spine change is stacked with a question in its stack message: pin it with a `BH-` test first, or rule that it lands unpinned. A spine change with `no_drill` or `skipped` says so in its reasons. Answers: a spine change no test pins can be undone later without a failure (glendonize L.13).
- A taste change lands when the taste lens passes, and the decision carries `report: before/after` for the next report. A taste fail or a new screen is stacked for the builder.

Answers: a leaf finding that reaches the person moves the review queue to them. In the version 2 eval, every one of 9 pull requests was stacked.

Unchanged in every state: work happens on a task branch, never on the default branch; pull requests target the integration branch (`dev` by default); the default branch moves only when a person approves.

## Isolation

The dependency manifests and lock files (`Package.swift`, `Package.resolved`, `package.json`, `Podfile`, ...) are spine paths here, on top of being sensitive: a new package is code from outside, and the version that ran in production cannot be taken back. `docs/ATTRIBUTION.md` is a spine path here too: the licence check reads it, so dropping a row is a pull request for the builder. Answers: spec P0-6.

## Done bar

- Every change lands through `review-loop`.
- CI is green on the default branch.
- Each architectural decision has an ADR.
- `scripts/check.sh` passes.

## The audit round

A state change makes one audit round due. Run it as `../../graduate/references/audit-round.md` says:

```
python3 scripts/studio/studio.py audit
```

Fix what the audit reports, or record each accepted gap as `D-###`. The round is due once per change, not per session.

## What this bundle does not cover

This bundle does not give you a production process. Plan these yourself:

- the rest of release management: the store steps are yours, the gate is `docs/agent/release.md`
- SLOs and alerting
- database and data migrations
- on-call and incident response

The state tightens how code lands. It does not run your service.
