# Production build

The build phase of the `production` state. What the state is and what it changes: `production-state.md`.

## Spine, taste and leaf

`merge_policy.py` computes the class from the diff, which `land.py` reads with git; no label an agent sets changes it. A **spine** change touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`, `.product-studio/ideation/lock.md`), adds, edits, deletes or skips a `BH-` tagged test, or touches a spine path: the irreversible classes, such as a schema, a migration, a cache format, auth and permissions, payments, a public API (`studio.py show profile.merge.spine_paths`; `profile.merge.spine_paths` and `spine_paths` in `.product-studio/team.json` add to the list, nothing removes from it). A **taste** change touches UI and no spine. Every other change is a **leaf**. The rules and the tag convention: `../../review-loop/references/merge-policy.md`.

- The leaf-doubt rounds and revert-and-rerun are in `production-more.md`: read it before a leaf with a doubt or a spine change lands.
- A leaf with any other doubt is stacked as before: the policy not read from the base branch, changed gate files, an incomplete file list, a base other than the integration branch, a sensitive path, the size, the confidence, a lens that did not report. These guard the decision itself.
- A spine change is always stacked. Each finding on the commit is posted to the pull request as its own comment, with the lens verdict as advice: the ruling is the person's.
- A taste change lands when the taste lens passes, and the decision carries `report: before/after` for the next report. A taste fail or a new screen is stacked for the builder.

Answers: a leaf finding that reaches the person moves the review queue to them. In the version 2 eval, every one of 9 pull requests was stacked.

Unchanged in every state: work happens on a task branch, never on the default branch; pull requests target the integration branch (`dev` by default); the default branch moves only when a person approves.

## Isolation

The dependency manifests and lock files (`Package.swift`, `Package.resolved`, `package.json`, `Podfile`, ...) are spine paths here, on top of being sensitive: a new package is code from outside, and the version that ran in production cannot be taken back. `docs/ATTRIBUTION.md` is a spine path here too: the licence check reads it, so dropping a row is a pull request for the builder. Answers: spec P0-6.

## Done bar

- Every change lands through `review-loop`.
- CI is green on the default branch.
- A fresh checkout builds and starts with the commands of the README.
- Each architectural decision has an ADR.
- `scripts/check.sh` passes.
- A change to the test setup carries before and after timings, in the pull request body and a `D-`.
- A UI test is deleted only after its journey test catches a planted bug for that behavior.

Read `production-more.md`, Fast loop and E2E budget, before a test is added or retired: the two test loops, the UI-test budget and its hygiene.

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
