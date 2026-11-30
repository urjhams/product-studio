# Production state

This file explains the `production` project state: a product with real users that needs stricter rigor. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `production`.

## How a project gets here

Only through the `graduate` skill, after a verdict on an event or MVP project. Nobody starts in this state. `graduate` changes the state and records the decision as `D-###`.

## What changes

| Field | Value |
|---|---|
| Merge policy | `ask` |
| CI | required |
| Guardrails | `standard`: lint, hazard bans, a debt ratchet |
| Licences | `studio.py licences` exits non-zero while `docs/ATTRIBUTION.md` lists an `NC` or `research-only` asset |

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
