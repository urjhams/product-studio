# Production state

This file explains the `production` project state: a product with real users that needs stricter rigor. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `production`.

## How a project gets here

Only through the `graduate` skill, after a verdict on an event or MVP project. Nobody starts in this state. `graduate` changes the state and records the decision as `D-###`.

## What changes

| Field | Value |
|---|---|
| Merge policy | `stack_on_doubt` with spine (version 2 used `ask`; a project that ran on `ask` keeps it, and `ask` stays a valid policy) |
| Leaf doubt (`review.leaf_doubt`) | `verifier_fixer`: the verifier, then the fixer; no person |
| Verifier (`review.verifier`) | `medium`: one fresh read-only agent per finding of medium severity or higher; a leaf finding reaches the fixer only when confirmed, and on spine the result is advice |
| Spine change (an intent file, a `BH-` tagged test, an irreversible class) | stacked, one finding per message, the lens verdicts as advice, plus the revert-and-rerun status; `unpinned` asks the builder |
| Pull request for | every slice |
| CI | required |
| Guardrails | `standard`: lint, hazard bans, a debt ratchet |
| Licences | `studio.py licences` exits non-zero while `docs/ATTRIBUTION.md` lists an `NC` or `research-only` asset |
| Isolation (`profile.isolation.sandbox`) | `required`: the Bash sandbox with `failIfUnavailable` and the network allowlist; the scaffold stops when the sandbox cannot start |
| Dependency manifests | spine as well as sensitive: a new package waits for the builder |

## Spine, taste and leaf

`merge_policy.py` computes the class from the diff, which `land.py` reads with git; no label an agent sets changes it. A **spine** change touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`), adds, edits, deletes or skips a `BH-` tagged test, or touches a spine path: the irreversible classes, such as a schema, a migration, a cache format, auth and permissions, payments, a public API (`studio.py show profile.merge.spine_paths`; `profile.merge.spine_paths` and `spine_paths` in `.product-studio/team.json` add to the list, nothing removes from it). A **taste** change touches UI and no spine. Every other change is a **leaf**. The rules and the tag convention: `../../review-loop/references/merge-policy.md`.

- A leaf whose only doubt is a failed lens or an open finding gets the decision `fix` from `land.py auto` (exit 13), never `stack`. The verifier checks each finding (`verdict.py verify`, recorded for the commit), then the fixer fixes what is confirmed; a refuted finding counts for nothing, and a finding not yet checked gives the decision `wait` (exit 12): `python3 scripts/studio/verdict.py round --pr <n>` counts the round, the lenses review the new commit, and `land.py auto` runs again. When the rounds in `profile.review.fixer_rounds` are used up, the decision is `hold`: park the doubt as a `Q-` (an open question that blocks only this branch) or as a fix slice.
- A leaf with any other doubt is stacked as before: the policy not read from the base branch, changed gate files, an incomplete file list, a base other than the integration branch, a sensitive path, the size, the confidence, a lens that did not report. These guard the decision itself.
- A spine change is always stacked. Each finding on the commit is posted to the pull request as its own comment, with the lens verdict as advice: the ruling is the person's.
- Each decision carries `mutation`, the revert-and-rerun status of the head commit, read from `<git dir>/studio/mutation/<sha>.json`: `pinned` (a test fails when the change is reverted), `unpinned` (none does), or `no_drill` while no revert-and-rerun ran. An `unpinned` spine change is held (exit 11) and asks the builder: pin it with a `BH-` test first, or rule that it lands unpinned.
- A taste change lands when the taste lens passes, and the decision carries `report: before/after` for the next report. A taste fail or a new screen is stacked for the builder.

Answers: a leaf finding that reaches the person moves the review queue to them. In the version 2 eval, every one of 9 pull requests was stacked.

Unchanged in every state: work happens on a task branch, never on the default branch; pull requests target the integration branch (`dev` by default); the default branch moves only when a person approves.

## Isolation

The scaffold of `review-loop` first checks that the Bash sandbox can start: `/usr/bin/sandbox-exec` on macOS, `bwrap` and `socat` on Linux (the bubblewrap and socat packages). When it cannot, the scaffold exits 2 and writes nothing: the builder installs the packages and runs it again. When it can, `.claude/settings.json` gets `sandbox.enabled`, `sandbox.failIfUnavailable` and `sandbox.network.allowedDomains`, so a command never runs unconfined and reaches only GitHub, the Apple developer endpoints and the project's package registries. Credentials are injected as environment variables, never read from a file (`house-rules.md`, Isolation).

The dependency manifests and lock files (`Package.swift`, `Package.resolved`, `package.json`, `Podfile`, ...) are spine paths here, on top of being sensitive: a new package is code from outside, and the version that ran in production cannot be taken back. Answers: spec P0-6.

## Done bar

- Every change lands through `review-loop`.
- CI is green on the default branch.
- Each architectural decision has an ADR.
- `scripts/check.sh` passes.

## The audit round

A state change makes one audit round due. Run it through `graduate`:

```
python3 scripts/studio/studio.py audit
```

Fix what the audit reports, or record each accepted gap as `D-###`. The round is due once per change, not per session.

## What this bundle does not cover

This bundle does not give you a production process. Plan these yourself:

- release management
- SLOs and alerting
- database and data migrations
- on-call and incident response

The state tightens how code lands. It does not run your service.
