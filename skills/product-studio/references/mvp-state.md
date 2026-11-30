# MVP state

This file explains the `mvp` project state: a first version for real users. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `mvp`.

## Rationale

Gates are cheap when agents run them, so the MVP carries them. No real production process is required yet: no release management, SLOs or migrations. The aim is a product the first 10 customers can use, on a codebase that stays reviewable.

## What the state compiles to

| Field | Value |
|---|---|
| Merge policy | `stack_on_doubt` |
| Light hooks | on: format, verify on stop, secrets guard, git guard, merge guard |
| Review lenses | correctness, tests, security, scope, taste (no demo-impact) |
| Guardrails | `off` |
| CI | not required |
| Presentation video | none |
| Rubric | the user and the first 10 customers |

## Early planning scaffolds

- A minimal project structure, one module per lane.
- `docs/agent/CONTRACTS.md`: the interfaces between lanes, written before the lanes split.
- The light hooks above.
- The review lenses, with the taste gate on UI pull requests.
- `stack_on_doubt`: a pull request that passes its lenses cleanly lands; one with doubt stays stacked for a person to check. After a long run, a stacked pull request is better than a merge.
- A decision log in `docs/agent/DECISIONS.md`, added with `studio.py decide`.

## Branch rule

Work happens on a task branch, never on the default branch. Pull requests target the integration branch (`dev` by default). The default branch moves only when a person approves. Prefer stacked pull requests or a new branch over working on main.

When a version is ready for users, promote it: `scripts/studio/land.py promote` opens the pull request from the integration branch into the default branch, the builder approves, and `land.py approved <pr>` lands it. The integration branch is kept.

## Options rule

Ship opinionated defaults. Add a user-facing option only when real users differ in a way the spec can name, and record it as `D-###`. Otherwise the request goes to the backlog.

## Done bar

- The hero flow passes the completion bar in every state.
- The live demo passes the stranger test.
- The taste gate passed on the hero flow.
- The default branch has the version users get: the integration branch was promoted.

## Exit

When the first users have responded, or the MVP is ready for real load, run `graduate`. It reaches a verdict and may move the project to `production`.
