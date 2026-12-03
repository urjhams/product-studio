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
| Revert-and-rerun (`review.mutation`) | `required`: `scripts/studio/mutation_check.py` runs on every spine change |
| Citation check (`gates.citations`) | `all`: `scripts/studio/citation_check.py` fails the gate on a `(D-###)`, `(A-###)`, `(BH-###)` or `(Q-###)` in a tracked file that `docs/agent/DECISIONS.md`, `BEHAVIORS.md` or `OPEN_QUESTIONS.md` does not hold; the message names the file and the id (`studio.py decide ...`, or fix the id) |
| Doubt pass (`review.doubt`) | `spine`: before a spine slice is built, the lead spawns `lens-doubt` (fresh, read-only, at most 3 cycles); its surviving objections go into the slice brief, never to the builder |
| Framework sources (`review.sources`) | `required`: the pull request body cites the doc, the deployment target's version and the access date; the correctness lens fails a pattern the doc contradicts and reports an uncited one as medium |
| UI proof (`review.ui_proof`) | `on`: a UI flow needs a proof file under `docs/agent/proof/<BH-id>/`; none is a doubt |
| Pull request for | every slice |
| CI | required |
| Guardrails | `standard`: lint, hazard bans, a debt ratchet |
| Licences | `studio.py licences` fails on `NC`, `research-only` or unwaived `copyleft` rows of `docs/ATTRIBUTION.md`; a row that `origin/<integration>` lists still counts until the change that drops it has landed |
| Isolation (`profile.isolation.sandbox`) | `required`: the Bash sandbox with `failIfUnavailable` and the network allowlist; the scaffold stops when the sandbox cannot start |
| Constraints (`profile.constraints`) | `interview`: `CONSTRAINTS.md`, set once at setup (`setup-more.md`); a failing `block` row stops the merge, a `warn` is a note; a number with no check command stops it too |
| Review lenses | five: correctness, tests, security, scope, taste. Demo impact and validation impact are event and prototype only |
| Paid calls and private data | `guard_paid_run` denies a script labelled `# studio:paid <usd>` unless `.product-studio/paid-ok` names it; `guard_private_paths` guards `profile.merge.private_paths`; `studio.py private-check` fails the gate on a test that reads them |
| Dependency manifests | spine as well as sensitive: a new package waits for the builder |
| Trust ramp | leaf landings are audited after the fact, 1 in 5 per task type, 1 in 10 after 20 clean ones; `studio.py trust --escaped <pr> --type <t>` resets a type and prints the check to write (a `D-`). The report lists samples as proof, never as blockers |
| Retro (`profile.retro`) | `sampled`: `studio.py retro --due` at session start; about 1 session in 5, friction first; one change per checkpoint (`friction.md`, The retro) |
| Release gate | `land.py promote` refuses without a filled `docs/agent/release.md` and a bar (or `none`) on each `block` constraint; `land.py release --stage <n> --crash-free <x>` prints advance, hold or rollback as one brief |
| Instruction audit | on a model change (the `PostModelSwitch` hook, or the lead when `studio.py runs` shows a new model id), `studio.py audit-instructions` queues one brief: each installed mechanism, its `answers` and the last day its failure occurred (`never recorded` when absent), and under "propose removal" those whose failure has not recurred since the previous model. A second call for the same pair prints nothing. It removes nothing: removals go through the retro, one per checkpoint |
| Self-patch (`studio.py retro --patch`) and `studio.py consolidate` | a patch to `.claude/` or the bundle is a pull request, always sensitive, so it stacks; it needs a failure seen twice. `consolidate` is the weekly pass that flags stale ids, orphan notes, duplicate open decisions and date words (`friction.md`) |
| Growth loop (`profile.learning`) | `on`: at most one lesson offer and one explain-back per report (`references/growth-more.md`); `studio.py learning off` stops it |

## Factory

`docs/agent/FACTORY.md` (from team-forge) holds the five answers for each task (implement, review, triage, retro, lesson) and the runner map; `team_check.py` fails a task row with an empty answer. Tickets move by five labels (`land.py labels` prints the create commands, `--apply` runs them). `ready-for-human` is the only state that reaches the builder and always carries a brief: `land.py ready-for-human <n>` refuses without one. An event has no factory file; a prototype uses only overnight runs and `land.py inbox`.

## Isolation

The scaffold of `review-loop` first checks that the Bash sandbox can start: `/usr/bin/sandbox-exec` on macOS, `bwrap` and `socat` on Linux (the bubblewrap and socat packages). In production the sandbox is `required`. When it cannot start, the scaffold exits 2 and writes nothing: the builder installs the packages and runs it again. When it can, `.claude/settings.json` gets `sandbox.enabled`, `sandbox.failIfUnavailable` and `sandbox.network.allowedDomains`, so a command never runs unconfined and reaches only GitHub, the Apple developer endpoints and the project's package registries. Credentials are injected as environment variables, never read from a file (`rules-more.md`, Isolation).

## The build phase

Spine, taste and leaf, the dependency paths, the done bar, the audit round and what this bundle does not cover: `production-build.md`, read when the project is in build or later.
