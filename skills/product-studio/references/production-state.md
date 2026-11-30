# Production state

This file explains the `production` project state: a product with real users that needs stricter rigor. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `production`.

## How a project gets here

Only through the `graduate` skill, after a verdict on an event or MVP project. Nobody starts in this state. `graduate` changes the state and records the decision as `D-###`.

## What changes

| Field | Value |
|---|---|
| Merge policy | `stack_on_doubt` with spine (version 2 used `ask`; a project that ran on `ask` keeps it, and `ask` stays a valid policy) |
| Leaf doubt (`review.leaf_doubt`) | `verifier_fixer`: the verifier, then the fixer; no person |
| Spine change | stacked, one finding per message, the lens verdicts as advice |
| CI | required |
| Guardrails | `standard`: lint, hazard bans, a debt ratchet |
| Licences | `studio.py licences` exits non-zero while `docs/ATTRIBUTION.md` lists an `NC` or `research-only` asset |

## Spine and leaf

A **spine** change touches a path that is large-radius and hard to undo: a schema, a migration, a cache key, the auth model (`studio.py show profile.merge.spine_paths`; `profile.merge.spine_paths` and `spine_paths` in `.product-studio/team.json` add to the list, nothing removes from it). Every other change is a **leaf**.

- A leaf whose only doubt is a failed lens or an open finding gets the decision `fix` from `land.py auto` (exit 13), never `stack`. The verifier checks each finding, then the fixer fixes what holds: `python3 scripts/studio/verdict.py round --pr <n>` counts the round, the lenses review the new commit, and `land.py auto` runs again. When the rounds in `profile.review.fixer_rounds` are used up, the decision is `hold`: park the doubt as a `Q-` (an open question that blocks only this branch) or as a fix slice.
- A leaf with any other doubt is stacked as before: the policy not read from the base branch, changed gate files, an incomplete file list, a base other than the integration branch, a sensitive path, the size, the confidence, a lens that did not report. These guard the decision itself.
- A spine change is always stacked. Each finding on the commit is posted to the pull request as its own comment, with the lens verdict as advice: the ruling is the person's.

Answers: a leaf finding that reaches the person moves the review queue to them. In the version 2 eval, every one of 9 pull requests was stacked.

Unchanged in every state: work happens on a task branch, never on the default branch; pull requests target the integration branch (`dev` by default); the default branch moves only when a person approves.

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
