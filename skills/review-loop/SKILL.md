---
name: review-loop
description: Deliver one task from a branch to a merge decision without waiting on a person. Use in a Product Studio project when the user asks to implement, ship or land a task, review a pull request with the project's lenses, pick up their change requests on a pull request, see what is waiting for them, ask why a pull request was merged, stacked or held, promote the integration branch into the default branch, land a slice or run a checkpoint in trunk mode, set the merge policy, or install the review hooks and lens agents. A script decides the merge. What passes lands on the integration branch. What does not is stacked and labelled needs-human, with one summary. Not for choosing an idea (ideation-lab), planning lanes (team-forge), a verdict after the event (graduate), or a one-off review of a repository that has no .product-studio project.
---

# Review Loop

A coding session should never stop only because a person has not reviewed or merged yet. This skill delivers a task through local gates, a pull request and independent review lenses, then lets a script decide. When the policy is sure, the pull request lands on the integration branch. When it is not, the pull request is stacked for a person, and the session moves on to the next independent task.

Paths that start with `references/` or `templates/` are inside this skill's directory. `scripts/studio/...` and `.claude/...` are inside the project. `../product-studio/` is the sibling skill.

## Install, once per project

Needs `.product-studio/project.json` (run `product-studio` first if it is missing) and the GitHub CLI, signed in.

```sh
python3 ../product-studio/scripts/scaffold.py --dest . --module templates
python3 scripts/studio/studio.py set "profile.gates.test_cmd=<command>" "profile.gates.build_cmd=<command>" "profile.gates.format_cmd=<command> {file}"
```

What is installed, the integration branch and landing the generated files: `references/install.md`, read when installing.

Run the scaffold again after `studio.py set` changes the state, the plan or the merge policy. It never overwrites a file it did not write. If it stops with "cannot write" on a path under `.claude/`, the host protects that folder: give the builder the exact command to run in their own terminal, and do not write those files anywhere else.

**Auto mode.** Claude Code's auto mode blocks merging a pull request no person approved. The allow rule for `scripts/studio/land.py auto` is resolved before that check, so the policy script runs. The script, not the session, decides. Every other merge path stays blocked. If a merge is still refused, print the snippet in `references/merge-policy.md` for the builder to add to their own user settings. Never write user settings yourself: auto mode reads its rules from user or managed settings only, by design.

## Trunk mode: event and prototype

When `studio.py show profile.integration.mode` is `trunk`, a leaf slice needs no pull request. Review moves to the checkpoint (`profile.review.timing` is `checkpoint`).

1. **Land a slice.** On the integration branch: `scripts/studio/land.py commit -m "<message>" -- <paths>`. It runs the free gate (format, secrets, build, tests, then the smoke test), commits exactly those paths and pushes. Exit 11 means refused, with the reason: fix it, or, for a sensitive or spine path, follow the seven steps below with a pull request. A branch built in its own worktree: `scripts/studio/land.py land <branch>`, same refusals and gate.
2. **Checkpoint.** Every 3 hours at an event (and at the rehearsal), daily in a prototype, and before a submission: `scripts/studio/land.py checkpoint`. Exit 12 prints the range since the last `checkpoint-N` tag and the lenses to run. Brief each lens with that base and the head commit, no pull request number; each records its verdict on the head. Pass on the open points it prints for a lens. Run the checkpoint again: it records the findings as fix slices in `.product-studio/fix-slices.jsonl`, runs the smoke test, tags `checkpoint-N+1`, and prints the report. The report's first question asks the builder to promote, with a recommendation. Only under a delegate grant with `--scope release` does it move the default branch itself (`references/merge-policy.md`, "Trunk mode"). A builder who wants to leave the run alone turns a grant on (`studio.py delegate on`), then runs `studio.py preflight` (`references/merge-policy.md`, "The delegate grant").
3. **Promote.** Only when the builder says yes: `scripts/studio/land.py promote`. In trunk mode it is not pre-approved: its permission prompt is the approval, and it fast-forwards the default branch to the last checkpoint tag.
4. **Fix slices.** Each is a leaf slice for the next period. Land it like any other.

Send the checkpoint report as is: at most 3 questions (`../product-studio/references/human-loop.md`).

## One task, seven steps

In trunk mode these steps are for a sensitive or spine change only. A step's detail is in its own file: read it before the step.

| Step | Output | Detail |
|---|---|---|
| 1. Branch | Never work on the default branch or the integration branch. | `references/steps/1-branch.md`, read before step 1 |
| 2. Implement | code that cites a `BH-###`, a `DS-##` or a contract | `references/steps/2-implement.md`, read before step 2 |
| 3. Local gates | format, secrets, build and tests pass | `references/steps/3-local-gates.md`, read before step 3 |
| 4. Push and open the pull request | an open pull request | `references/steps/4-open-pr.md`, read before step 4 |
| 5. Review lenses | one verdict per lens for the exact head commit | `references/steps/5-review-lenses.md`, read before step 5 |
| 6. Fix | fixer rounds | `references/steps/6-fix.md`, read before step 6 |
| 7. Decide | `scripts/studio/land.py auto <n>`. Nothing else merges. | `references/steps/7-decide.md`, read before step 7 |

## Review lenses

A lens is a reviewer with one question and a fresh context. It has not seen how the code was written.

| Lens | Question | Runs |
|---|---|---|
| `correctness` | does it do what the contracts and behaviors say | always |
| `tests` | do the tests prove the behaviors it touches | `production` |
| `security` | can it be abused, can it leak | always |
| `scope` | is it as small as the task allows | `production` |
| `taste` | do the before and after screenshots meet the taste board and the completion bar | a pull request or a checkpoint range that touches UI |
| `demo-impact` | which demo step does it improve, which does it put at risk | `event` state |

- **Which agents, the brief, model and effort.** `references/lenses.md` ("Running the lenses"), read before briefing a lens.
- **Verdicts.** A lens records its own: `verdict.py record --lens <name> --verdict pass|fail --confidence high|medium|low --findings -` (the list on standard input, never a file). A verdict belongs to one commit: any new commit needs new verdicts. Only a lens agent can record one. The session that wrote the code cannot, and a hook holds that.
- **No lens agents on this host.** Then the review is a self-review. Say so, record no verdict, and let the policy stack the pull request.

Checklists, severities and false positives per lens: `references/lenses.md`.

## The merge decision

`merge_policy.py` is a pure function with a test per rule. `land.py` gathers the facts and acts on the answer.

| Policy | What `land.py auto` does |
|---|---|
| `never` | holds everything |
| `ask` | reports the decision and holds: it lands when a person says so |
| `auto_on_approve` | merges when every required lens passed, with no open finding of medium severity or higher |
| `auto_on_gates` | merges only when every condition below holds; otherwise holds |
| `stack_on_doubt` | merges when every condition holds; otherwise stacks, and the session moves on |
| `trunk_gate` | as `stack_on_doubt`; in trunk mode only a sensitive change opens a pull request |

`event` and `prototype` default to `trunk_gate`. `production` defaults to `stack_on_doubt` with spine.

**Spine, taste and leaf.** Each decision names the class of the change, computed from the diff: no label changes it. A spine change touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`, `.product-studio/ideation/lock.md`), a test tagged with a `BH-` id, or an irreversible class (a schema, a migration, a cache format, auth, payments, a permission prompt, and the paths the project or `team.json` adds). It waits for a person, except what a live delegate grant clears: it is stacked, with each finding posted as its own comment, the lens verdicts as advice. In trunk mode `land.py commit` refuses it, and the checkpoint report names it. A UI change with no spine is taste: a taste-lens pass lands it, a fail or a new screen goes to the builder, except under a live delegate grant (`references/merge-policy.md`). Every other change is a leaf. Never edit a `BH-` test to make it pass: that is a spine change.

Every condition must hold for an automatic merge:

- every required check is green; with no CI, the build and the tests passed here, on the exact head commit;
- every required lens recorded a pass on that commit, and no finding of medium severity or higher is open;
- the diff is under the size limit (400 changed lines by default);
- no sensitive path is touched: auth, payments, migrations, CI configuration, secrets, dependency manifests, infrastructure, and the hooks, settings and scripts of this loop;
- the change is not spine, and it weakens no check (a skipped or deleted test, a suppression comment, a stub, an empty catch);
- at least two lenses report high confidence;
- on a UI pull request, the taste lens passed;
- the base is the integration branch. The default branch moves only when a person approves;
- the policy was read from the base branch's `.product-studio/project.json`, the gate files in this checkout match the base branch, and the list of changed files is complete.

A failing check, a draft and untested code are a floor: nothing waives them, a person's approval included. The rest are doubts, and a person can waive a doubt. An empty list of required lenses is a doubt under every policy, and so are the last three conditions above. The table, the tuning and the sensitive paths: `references/merge-policy.md`.

## Stacks, and what waits for a person

A stacked pull request carries the label `needs-human` and a block in its body: why it was not merged, the gap against the taste board for a UI change, and the exact commands to check it out and run it.

- The next independent task branches from the integration branch. A task that needs the stacked work branches from the stacked branch and opens its pull request with that branch as base. That chain is the stack. Details: `references/stacking.md`.
- **The person's change requests.** Read them with `gh pr view <n> --comments`. Fix them, push, run the lenses again on the new commit.
- **Answers on the host.** `scripts/studio/land.py inbox` reads the builder's newest comment on each `needs-human` pull request and issue and prints what the next run does (a yes: the `approved` command for the person; a hedge: ask once more with yes or no; a change request: a fix task). It never merges on a comment. Agent comments carry `<!-- studio:agent -->`. See `product-studio/references/loop-more.md`.
- **The person's approval.** When they say in the conversation that a pull request is approved: `scripts/studio/land.py approved <n>`, bottom of the stack first. That command is deliberately not pre-approved: its permission prompt is the approval. An ask rule makes it prompt in auto mode too. The label `human-approved`, added by the person on GitHub, does the same for `land.py auto`, but only while the head is the commit that was stacked. After a later push the label holds the pull request: look again, then use `land.py approved <n>`.
- **Promoting.** Work lands on the integration branch, and people look at the default branch (`profile.merge.release_branch` when set). Before a submission or a release: `scripts/studio/land.py promote` opens the pull request from the integration branch into the default branch. It lands when the builder approves it, with `land.py approved <n>`. The integration branch is kept. In production, `promote` refuses until `docs/agent/release.md` is filled (rollback plan, flags, stages, advance and rollback numbers); at each stage `land.py release --stage <n> --crash-free <percent>` prints the answer those numbers give, as one brief for the builder. It calls no store. In trunk mode `promote` fast-forwards the default branch to the last checkpoint tag instead, and its permission prompt is the approval.

Other ways to review and to pick up comments (the GitHub Action, cloud auto-fix, `/code-review`) and which of them need what: `references/review-options.md`.

## Never

| Never | Held by | Label |
|---|---|---|
| Force-push a shared branch, or commit on one (in trunk mode, only `land.py commit` commits on the integration branch) | `guard_git` | ci-enforced |
| Merge with a failing check or untested code | the floor in `merge_policy.py` | enforced |
| Merge any other way than `land.py` | `guard_merge` and a deny rule | ci-enforced |
| Merge a pull request labelled `needs-human` without the person | `merge_policy.py`; `guard_merge` protects both labels | enforced |
| Record a verdict for code you wrote, or touch the verdict store | `guard_merge` | ci-enforced |
| Disable or edit a hook, a verdict or the policy to get a merge through | they are sensitive paths, so the change itself is stacked; `land.py` reads the policy from the base branch and compares the gate files with it under every policy | enforced |
| Approve a pull request as the agent | `guard_merge` | ci-enforced |

The hooks hold these against the direct routes, and `references/merge-policy.md` lists what they do not read.

On a host without hooks the script rules still hold whenever `land.py` is used, and the hook rules are advisory. Say so once, and move what matters into CI.

Blocked twice by the same guard: do not look for a way around it. Read `../product-studio/references/friction.md` and fix the cause.

## Reference map

| Read | When |
|---|---|
| `references/lenses.md` | before briefing a lens, and when a finding is disputed |
| `references/bug-fix.md` | the task is a bug, before changing code |
| `references/ui-proof.md` | a UI change needs a proof file (`profile.review.ui_proof` is `hero` or `on`) |
| `references/merge-policy.md` | explaining or tuning the policy, the sensitive paths, auto mode |
| `references/stacking.md` | a pull request was stacked, or a stack is being landed |
| `references/review-options.md` | the builder wants an online review lane, or comments picked up automatically |
| `templates/module.json` | to see exactly what the install writes |
