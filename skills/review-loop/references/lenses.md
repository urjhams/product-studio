# Review lenses

How each review lens works, which ones run under each plan profile, and why a verdict belongs to one commit.

## Severity and confidence

| Level | Severity meaning | Confidence meaning |
|---|---|---|
| critical | Breaks the hero flow, loses data, leaks a secret, or has a plausible exploit | n/a |
| high | Wrong behavior a user will hit | high: read every changed file and the tests, ran what could be run |
| medium | A real problem that should be fixed before merge | medium: read the diff, could not run it |
| low | A nit or suggestion | low: the diff is too large or too unfamiliar to judge |

A verdict is `fail` if any finding is medium or higher, else `pass`. A finding is `{severity, summary, path, line, fix}`.

## Lens checklists

| Lens | Checks | Usual false positives |
|---|---|---|
| correctness | Matches `BH-###` and contracts; empty, boundary and error cases; partial failure; races | Flagging style as a bug; demanding handling for a state a contract rules out |
| tests | Each touched `BH-###` has a test naming it; no orphans; no tautologies; the result of the project's test command | Calling a thin glue test an orphan when it names its behavior; failures from a missing local service |
| security | Boundary validation; secrets; authorization; output encoding; external and model data untrusted; new permissions | Test fixtures with fake keys; internal-only inputs already validated upstream |
| scope | Unasked work; options that dodge a decision; one-user abstractions; fewer lines; dead code; split candidates | A refactor the task required; a small rename forced by the change |
| taste | Screenshots against the taste board, the lock's Genre statements and the completion bar, quoting the statement failed | Personal preference not on the board; differences from simulator rendering |
| demo-impact | The `DS-##` step improved; risk to steps, fixtures, reset step, offline path | Treating a needed refactor as off-demo when it unblocks a later step |
| validation-impact | The part of the validation question or kill metric served; risk to the hero flow or to reading the metric | Treating a fix for a defect testers would hit as off-question |

## Which lenses run

| Plan profile | Agents |
|---|---|
| `max` | Every lens as its own agent, in parallel |
| `pro` | Two merged agents: one does correctness and tests, one does security and scope. Each records two verdicts, one per lens |

- Unknown profile means `pro`.
- The taste lens runs only on pull requests that touch UI.
- The demo-impact lens runs only in the event state, and the validation-impact lens only in the prototype state.
- A merged agent still records one verdict per lens with its own findings file.

## Why a verdict belongs to one commit

A verdict says "this exact code is fine". Any new commit makes it say nothing about the new code. So each verdict records the head commit it reviewed, and `land.py` ignores a verdict whose commit is not the current head. Consequences:

- The lens checks `git rev-parse HEAD` against the brief before it reviews.
- A fixer round pushes new commits, so the lenses run again on the new head.
- Nobody asks a lens to re-emit an old verdict, and no lens does.
- The round limit stops a fix and review loop that does not converge. When it is hit, the pull request is stacked for a person.

## The verifier

One fresh read-only agent per finding of medium severity or higher, in production (`profile.review.verifier` is `medium`; event and prototype have none and install no agent file). Failure it answers: a wrong finding sends the fixer to change good code (spec P1-5).

- The brief gives the lens, the finding's position in that lens's list (from 0), the finding and the head commit. The verifier tries to refute the claim from the code, then runs `python3 scripts/studio/verdict.py verify --lens <lens> --finding <n> --result confirmed|refuted --reason "<why>"`. Only the verifier agent can record it, and a hook holds that.
- The result belongs to one commit, like a verdict. A new commit has none.
- Leaf: only a confirmed finding counts toward `fix`; a lens whose findings are all refuted no longer fails, and one with no result gives `wait`. In production low findings go to the retro log, findings outside the diff to a ticket (D-004, `merge-policy.md`). The taste lens is not verified: taste is the builder's to judge.
- Spine: the result is attached to the finding as advice in the message to the person. It filters nothing.

## The doubt pass and framework sources

Both are production only (spec P1-18).

- **Doubt pass** (`profile.review.doubt` is `spine`). `lens-doubt` is a plan-time agent, not a merge lens, and is not in `review.lenses`. Failure it answers: a plan for a change `git revert` cannot undo is built on its author's reasoning alone. The team-forge lead spawns it before a slice the classifier would call spine is built: read-only, fresh context, biased to disprove. It runs CLAIM, EXTRACT, DOUBT, RECONCILE and stops after 3 cycles. Mechanical work gets none. The surviving objections go into the slice brief under "Doubt", never to the builder.
- **Framework sources** (`profile.review.sources` is `required`). Failure it answers: a framework pattern written from memory that the docs for the deployment target's version contradict. The pull request body has a "Framework sources" section: doc URL, deployment target version, access date. The correctness lens fails framework-specific code (SwiftUI, App Intents, StoreKit) whose pattern the cited or official doc contradicts (`high`), and reports an uncited framework pattern as `medium`.

## UI proof

`profile.review.ui_proof` is `off` (event), `hero` (prototype: only behaviors marked `- Hero: yes` in BEHAVIORS.md; BH-001 must say yes) or `on` (production). Failure it answers: the taste lens judging a described screen, not the screen (spec P1-21). A proof is a screenshot or short recording under `docs/agent/proof/<BH-id>/`, committed with the change, plus the test that produced it, named in the pull request body ("UI proof") or the commit message. `land.py` lists the `BH-` ids a UI change names (body, commit message or diff) and whether a proof file changed for each. A UI change that names no `BH-` id is a gap too ("name the BH- id it serves"). A taste-class change with a gap is a doubt, "no UI proof for BH-012", and never lands on its own; `land.py commit` refuses it. The taste lens opens the proof and fails a flow it can only judge from a description. How to produce the proof: `references/ui-proof.md`.

## Rules every lens follows

- Read-only in the repository, and no comments on the pull request.
- One structural problem outranks ten nits. No praise, no diff summary.
- A diff too large to review is a finding: name the split.
- Reply under 250 words: verdict line, then `path:line severity: problem. fix.`
- Enforcement: the verdict recording and the merge decision are `enforced` by scripts. What each lens looks at is `advisory`.

## Running the lenses

- **Which agents.** Read `studio.py show capabilities.budget.lens_groups` and `lens_run`. A group of one lens runs `lens-<name>`. A group of two runs the merged agent `lens-<a>-<b>`, which reads the diff once and records two verdicts. `max`: one agent per lens, in parallel. `pro`: two merged agents, one after the other. The taste, demo-impact and validation-impact lenses run as their own agents when they apply. Run only the lenses in `profile.review.lenses`: a prototype has no `tests` or `scope` lens, so skip that half of a merged agent.
- **The brief.** The pull request number, its base branch, its head commit, and for the taste lens the screenshot paths. Nothing about how the code was written, and no opinion of yours.
- **Model and effort** come from the generated agent files, which were filled from the plan profile. Do not raise them for one run.
