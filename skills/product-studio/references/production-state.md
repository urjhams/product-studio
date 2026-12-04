# Production state

This file explains the `production` project state: a product with real users that needs stricter rigor. Read it before any phase when `python3 scripts/studio/studio.py show state` returns `production`.

## How a project gets here

Only through the `graduate` skill, after a verdict on an event or MVP project. Nobody starts in this state. `graduate` changes the state and records the decision as `D-###`.

## What changes

| Field | Value |
|---|---|
| Merge policy | `stack_on_doubt` with spine (version 2 used `ask`; a project that ran on `ask` keeps it, and `ask` stays a valid policy) |
| Leaf doubt (`review.leaf_doubt`) | `verifier_fixer`: the verifier, then the fixer; no person |
| Spine change (an intent file, a `BH-` tagged test, an irreversible class) | stacked, one finding per message, the lens verdicts as advice, plus the revert-and-rerun status; `unpinned` asks the builder |
| Pull request for | every slice |
| CI | required |
| Guardrails | `standard`: lint, hazard bans, a debt ratchet |
| Licences | `studio.py licences` fails on `NC`, `research-only` or unwaived `copyleft` rows of `docs/ATTRIBUTION.md`; a row that `origin/<integration>` lists still counts until the change that drops it has landed |
| Isolation (`profile.isolation.sandbox`) | `required`: the Bash sandbox with `failIfUnavailable` and the network allowlist; the scaffold stops when the sandbox cannot start |
| Retro (`profile.retro`) | `sampled`: `studio.py retro --due` at session start; about 1 session in 5, friction first; one change per checkpoint (`friction.md`, The retro) |
| Constraints (`profile.constraints`) | `interview`: `CONSTRAINTS.md`, set once at setup (`setup-more.md`); a failing `block` row stops the merge, a `warn` is a note; a number with no check command stops it too |
| Review lenses | five: correctness, tests, security, scope, taste. Demo impact and validation impact are event and prototype only |
| Dependency manifests | spine as well as sensitive: a new package waits for the builder |
| Growth loop (`profile.learning`) | `on`: at most one lesson offer and one explain-back per report (`references/growth-more.md`); `studio.py learning off` stops it |

The rows for the review machinery, paid calls, the trust ramp, the retro, the release gate, the instruction audit and self-patch are in `production-more.md`: read it before a release, a retro, a model change, a paid call or a doubted change lands.

## Factory

`docs/agent/FACTORY.md` (from team-forge) holds the five answers for each task (implement, review, triage, retro, lesson) and the runner map; `team_check.py` fails a task row with an empty answer. Tickets move by five labels (`land.py labels` prints the create commands, `--apply` runs them). `ready-for-human` is the only state that reaches the builder and always carries a brief: `land.py ready-for-human <n>` refuses without one. An event has no factory file; a prototype uses only overnight runs and `land.py inbox`.

## Isolation

The scaffold of `review-loop` first checks that the Bash sandbox can start: `/usr/bin/sandbox-exec` on macOS, `bwrap` and `socat` on Linux (the bubblewrap and socat packages). In production the sandbox is `required`. When it cannot start, the scaffold exits 2 and writes nothing: the builder installs the packages and runs it again. When it can, `.claude/settings.json` gets `sandbox.enabled`, `sandbox.failIfUnavailable` and `sandbox.network.allowedDomains`, so a command never runs unconfined and reaches only GitHub, the Apple developer endpoints and the project's package registries. Credentials are injected as environment variables, never read from a file (`rules-more.md`, Isolation).

## The build phase

Spine, taste and leaf, the dependency paths, the done bar, the audit round and what this bundle does not cover: `production-build.md`, read when the project is in build or later.
