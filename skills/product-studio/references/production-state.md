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
| Constraints (`profile.constraints`) | `interview`: `CONSTRAINTS.md`, set once at setup (`references/setup.md`); a failing `block` row stops the merge, a `warn` is a note; a number with no check command stops it too |
| Review lenses | five: correctness, tests, security, scope, taste. Demo impact and validation impact are event and prototype only |
| Paid calls and private data | `guard_paid_run` denies a script labelled `# studio:paid <usd>` unless `.product-studio/paid-ok` names it; `guard_private_paths` guards `profile.merge.private_paths`; `studio.py private-check` fails the gate on a test that reads them |
| Dependency manifests | spine as well as sensitive: a new package waits for the builder |
| Trust ramp | leaf landings are audited after the fact, 1 in 5 per task type, 1 in 10 after 20 clean ones; `studio.py trust --escaped <pr> --type <t>` resets a type and prints the check to write (a `D-`). The report lists samples as proof, never as blockers |
| Retro (`profile.retro`) | `sampled`: `studio.py retro --due` at session start; about 1 session in 5, friction first; one change per checkpoint (`friction.md`, The retro) |
| Release gate | `land.py promote` refuses without a filled `docs/agent/release.md` and a bar (or `none`) on each `block` constraint; `land.py release --stage <n> --crash-free <x>` prints advance, hold or rollback as one brief |
| Instruction audit | on a model change (the `PostModelSwitch` hook, or the lead when `studio.py runs` shows a new model id), `studio.py audit-instructions` queues one brief: each installed mechanism, its `answers` and the last day its failure occurred (`never recorded` when absent), and under "propose removal" those whose failure has not recurred since the previous model. A second call for the same pair prints nothing. It removes nothing: removals go through the retro, one per checkpoint |
| Self-patch (`studio.py retro --patch`) and `studio.py consolidate` | a patch to `.claude/` or the bundle is a pull request, always sensitive, so it stacks; it needs a failure seen twice. `consolidate` is the weekly pass that flags stale ids, orphan notes, duplicate open decisions and date words (`friction.md`) |
| Growth loop (`profile.learning`) | `on`: at most one lesson offer and one explain-back per report (`references/growth-loop.md`); `studio.py learning off` stops it |

## Factory

`docs/agent/FACTORY.md` (from team-forge) holds the five answers for each task (implement, review, triage, retro, lesson) and the runner map; `team_check.py` fails a task row with an empty answer. Tickets move by five labels (`land.py labels` prints the create commands, `--apply` runs them). `ready-for-human` is the only state that reaches the builder and always carries a brief: `land.py ready-for-human <n>` refuses without one. An event has no factory file; a prototype uses only overnight runs and `land.py inbox`.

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

The scaffold of `review-loop` first checks that the Bash sandbox can start: `/usr/bin/sandbox-exec` on macOS, `bwrap` and `socat` on Linux (the bubblewrap and socat packages). In production the sandbox is `required`. When it cannot start, the scaffold exits 2 and writes nothing: the builder installs the packages and runs it again. When it can, `.claude/settings.json` gets `sandbox.enabled`, `sandbox.failIfUnavailable` and `sandbox.network.allowedDomains`, so a command never runs unconfined and reaches only GitHub, the Apple developer endpoints and the project's package registries. Credentials are injected as environment variables, never read from a file (`house-rules.md`, Isolation).

The dependency manifests and lock files (`Package.swift`, `Package.resolved`, `package.json`, `Podfile`, ...) are spine paths here, on top of being sensitive: a new package is code from outside, and the version that ran in production cannot be taken back. `docs/ATTRIBUTION.md` is a spine path here too: the licence check reads it, so dropping a row is a pull request for the builder. Answers: spec P0-6.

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

- the rest of release management: the store steps are yours, the gate is `docs/agent/release.md`
- SLOs and alerting
- database and data migrations
- on-call and incident response

The state tightens how code lands. It does not run your service.
