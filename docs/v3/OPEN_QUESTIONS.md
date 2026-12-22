# Open questions of the v3 build

A `Q-` is something the spec did not answer or the run could not do. Each one says what was chosen for now and the act that would settle it. Dated history: a settled entry is marked, not deleted.

## Q-001 The model-backed ideation flows were not run (2026-11-30, at c575844)

- **Question:** spec §8.2 makes "the ideation flows in `evals/flows/ideation-*` pass" the gate of order 0. Each run is a paid model session (ceilings in `evals/run.py`: 40 USD for `ideation-max`, 25 USD for `ideation-pro`).
- **Chosen for now:** the flows and their graders are updated with the stack; the gate that ran is the unit suite, the validator and the anchoring test. No paid run was started without the builder.
- **Settling act:** the builder runs `python3 evals/run.py flow ideation-pro` (then `ideation-max`) and reads the summary.
- **Since:** 2026-12-03: `flow ideation-pro` ran on 3.4 with the builder's yes, 15 of 15 graders (D-046). `ideation-max` was not run.

## Q-002 The installer for other hosts does not copy `commands/` (2026-11-30, layer 05)

- **Question:** `scripts/install.py` copies only `skills/*`, so on Codex, OpenCode and other hosts `commands/wait-what.md` is not installed, and the reference-map row in the product-studio SKILL.md names a file that is only in the bundle checkout.
- **Chosen for now:** the command stays a plugin command at the bundle root, as decided. The SKILL.md row says where it lives. The installer is unchanged (smallest change).
- **Settling act:** the builder decides whether to move the text into `skills/product-studio/references/` (reachable everywhere) with the command pointing at it, or to teach the installer to copy `commands/`.

## Q-003 Which leverage-map rows need a licence class (2026-11-30, layer 07)

- **Question:** the slice says a row without a class fails. A `build` row has no outside licence, so should it need one?
- **Chosen for now:** only `borrow` rows are checked and listed in `docs/ATTRIBUTION.md`. `ideation.py attribution` also fails on a borrowed row with no source or "what was changed" (write "not verified" or "unchanged").
- **Settling act:** the builder says whether built components that embed borrowed data (for example a trained model) must be listed too.

## Q-004 Which six lenses production runs (2026-11-30, layer 08)

- **Question:** the slice gives production "all six" lenses. Production compiles five (correctness, tests, security, scope, taste); the other two in `LENSES` are demo-impact and validation-impact, which belong to the event and the prototype.
- **Chosen for now:** production keeps its five lenses, unchanged.
- **Settling act:** the builder names the sixth lens for production, or confirms the five.
- Settled 2026-12-01 by the builder: see D-003.

## Q-005 The checkpoint promotes without a person (2026-11-30, layer 08)

- **Question:** version 2 moved the default branch only when a person approved a promotion pull request. The slice asks for promotion at each checkpoint and 0 pull requests in the replay.
- **Chosen for now:** in trunk mode `land.py checkpoint` fast-forwards the default branch to the new `checkpoint-N` tag, never back and never by force, and only after one batch review and a passing smoke test. Findings of any severity become fix slices and do not hold the promotion. `land.py promote` moves the default branch only to the last tag. `pr` mode is unchanged.
- **Settling act:** the builder confirms, or asks for a high or critical finding to hold the promotion.
- Settled 2026-11-30 by the orchestrator: CV-7 holds in trunk mode; the checkpoint asks, `land.py promote` moves the branch with the person's approval.

## Q-006 Production's merge policy stays `ask` (2026-11-30, layer 08)

- **Question:** the slice's table gives production `stack_on_doubt` with spine, replacing `ask`; the layer's instructions say production keeps `pr` and `per_pr`.
- **Chosen for now:** production keeps `ask`. The spine arrives in layer 09, and the policy change belongs with it.
- **Settling act:** layer 09 (spine and leaf) changes the production policy, or the builder keeps `ask`.
- Settled 2026-11-30 by layer 09: production defaults to `stack_on_doubt` with spine; `ask` stays valid, and a production project that ran on `ask` keeps it on load.

## Q-007 Which leaf doubts go to the fixer (2026-11-30, layer 09)

- **Question:** the slice sends "a leaf doubt" to the verifier and the fixer, and names the structural doubts that still stack (policy source, gate files, file list, base, sensitive path). It does not say where the size limit, too few confident lenses, or a lens that did not report belong.
- **Chosen for now:** only a failed lens or an open finding goes to `fix`, and only under the stacking policies (`stack_on_doubt`, `trunk_gate`). Any other doubt on a leaf stacks as before, a lens doubt beside it included.
- **Settling act:** the builder says which of size, confidence and a missing verdict a fixer round may answer.
- Settled 2026-12-01 by the builder: see D-004.

## Q-008 A leaf pull request in event and prototype (2026-11-30, layer 09)

- **Question:** with `review.leaf_doubt` `next_slice`, "nothing stacks" and the finding becomes a fix slice. In trunk mode leaf work lands through `land.py commit` and the checkpoint already writes fix slices, but a leaf pull request can still be opened by hand.
- **Chosen for now:** such a pull request is decided as before: a lens doubt stacks it. Merging it with its findings written as fix slices would land a failed lens without a person.
- **Settling act:** the builder says whether a leaf pull request in these states merges and writes its findings as fix slices.
- Settled 2026-12-01 by the builder: see D-004.

## Q-009 What the auto-land rate counts (2026-11-30, layer 10)

- **Question:** the report prints an auto-land rate, but no store records a landing. Trunk-mode commits carry no verdict, and a stacked pull request that a person later lands has still stacked.
- **Chosen for now:** rate = (commits with a verdict folder - those whose head has a stacked record) / commits with a verdict folder. Layer 14's run trace should replace it with a count of landings.
- **Settling act:** layer 14 writes a landing record, or the builder names the denominator they want.
- **Settled (2026-11-30, layer 14):** the rate is leaf runs with outcome `landed` over all leaf runs in `.product-studio/runs.jsonl`, `n/a` with none.

## Q-010 When a report says BLOCKED (2026-11-30, layer 10)

- **Question:** the slice names the statuses but not their rules.
- **Chosen for now:** BLOCKED when an interrupt question is open and unruled; ISSUES when a pull request waits or a question is queued; PASS otherwise.
- **Settling act:** the builder reads one real report and says whether a failing verdict should also block.

## Q-011 What "an unpinned spine change asks" does (2026-11-30, layer 12)

- **Question:** the slice says an `unpinned` spine change asks, and that the mutation status is `no_drill` until layer 17 computes it. It does not say where the status comes from or what asking does to the decision.
- **Chosen for now:** `land.py` reads the status from `<git dir>/studio/mutation/<sha>.json` (the store the merge guard protects), `no_drill` when none is there. An `unpinned` spine change gets the decision `hold` (exit 11) under every policy, with the question as its last reason: pin it with a `BH-` test first, or land it unpinned. A person's approval still lands it.
- **Settling act:** layer 17 writes the status where `land.py` reads it, or the builder says asking should be a queued question in the report instead of a hold.
- **Settled (2026-11-30, layer 17):** `mutation_check.py` writes the status to `<git dir>/studio/mutation/<sha>.json`, where `land.py` reads it. Asking is now a question in the stack message: an `unpinned` spine change is a doubt and stacks under `stack_on_doubt`, instead of the hold.

## Q-012 Shared code beside a tagged test (2026-11-30, layer 12)

- **Question:** the slice makes a change to a `BH-` tagged test spine. It does not say what a change to setup, a helper or a file-wide skip in the same file is.
- **Chosen for now:** spine. A changed line outside every test, in a file that holds a tagged test, counts, because it changes what the tagged tests check. An untagged test beside a tagged one stays leaf. `land.py` passes each changed file whole, so the classifier sees the whole file.
- **Settling act:** the builder reads the first stacked change of this kind and says whether shared test code should be leaf.
- Still open after layer 15a (review of P0, F3): a snapshot, a fixture or a helper in another file than the tagged test can change what it checks, and the classifier does not see it. A tag that no recognised test owns now makes the whole file spine, which also catches a source file that cites a `BH-` id in a comment.

## Q-013 Skips the classifier cannot see (2026-11-30, layer 12)

- **Question:** a tagged test can also be skipped outside its file: in a test plan (`.xctestplan`), a CI filter, or a test runner's configuration. Deletion of user data, an irreversible class, has no path of its own either.
- **Chosen for now:** the classifier reads test files only. CI configuration is a sensitive path, so it stacks anyway; a test plan does not. Deletion of user data is left to the project's `spine_paths`.
- **Settling act:** the builder names the test plan and data-deletion paths of the first production project, and they join the defaults.
- Partly settled 2026-11-30 by layer 13: `**/*.xctestplan` is a sensitive path, so a test plan change stacks like CI configuration. A runner's own configuration and data-deletion paths stay open.

## Q-014 `.env.example` and the `Read(**/.env.*)` deny rule (2026-11-30, layer 13)

- **Question:** the slice keeps `.env.example` readable, but the decided rule `Read(**/.env.*)` matches it, and in Claude Code a deny rule wins over every allow rule, so no rule can exempt it.
- **Chosen for now:** the decided rules, unchanged (the conservative side: the Read tool cannot open `.env.example` either). `guard_secrets` exempts `.env.example` and `.env.sample`, so `cat .env.example` through Bash works.
- **Settling act:** the builder chooses between keeping the wide rule and naming the real files instead (`.env.local`, `.env.production`, ...), or Claude Code documents a negated pattern in permission rules.
- Settled 2026-12-01 by the builder: see D-001.

## Q-015 Is the sandbox on in every state? (2026-11-30, layer 15a)

- **Question:** the review of P0 (F6) read `.env` and `~/.ssh` past `guard_secrets` eight ways. Layer 15a closes those eight, but a guard on the command text cannot be complete: a variable, a script file or a program that builds the path at run time gets past it. Only the sandbox holds, and an event, or a prototype without real user data, runs with no sandbox.
- **Chosen for now:** the bounded fix of the slice, and the limit stated in the hook's docstring and in `house-rules.md`. `profile.isolation.sandbox` keeps its defaults per state.
- **Settling act:** the builder decides whether the sandbox is on in every state.
- Settled 2026-12-01 by the builder: see D-002.

## Q-016 `land.py auto` checks the gate files with the code it checks (2026-11-30, layer 15a)

- **Question:** suspected by the review of P0, not verified: in pull request mode `land.py auto` computes `gates_intact` with the local `land.py`, so a session that edits `scripts/studio/` controls its own check. In Claude Code the merge guard hook protects those files; on other hosts nothing does.
- **Chosen for now:** recorded only, no change.
- **Settling act:** run the loop eval on a host without hooks.
- Settled 2026-12-01 by the builder: see D-005.

## Q-017 Trunk mode takes the name of the integration branch from the checkout (2026-11-30, layer 15a)

- **Question:** since layer 15a `land.py commit`, `checkpoint` and `promote` read the project file from `origin/<integration>`, but the name of that branch comes from the checkout's project file. A session that names another branch and pushes a project file of its own there could make a checkpoint on it, which `promote` would accept.
- **Chosen for now:** unchanged. `promote` in trunk mode is an ask rule, so the builder's permission prompt still stands between such a checkpoint and the default branch.
- **Settling act:** the builder decides whether the trunk commands read the branch name from the default branch's project file instead.
- Settled 2026-11-30 in layer 15a by the orchestrator: the project file on `origin/<integration>` must name that same branch as `merge.integration_branch`, and the integration branch is never the default branch, or the trunk commands refuse.

## Q-018 Verifier: unchecked findings, the taste lens and the severity cut (2026-11-30, layer 16)

- **Question:** the slice does not say what a leaf finding with no verifier result yet becomes, whether the taste lens's findings are verified, or what `review.verifier: medium` filters on.
- **Chosen for now:** a finding with no result gives the decision `wait` (exit 12) with the findings named, never `fix` and never `stack`; the taste lens is not verified (a taste fail still goes to the builder); `medium` is the lowest severity checked, matching the severity at which a lens fails.
- **Settling act:** the builder reads the first production run's trace and says whether an unchecked finding should instead fall through to the fixer, and whether taste findings need a verifier.
- Settled 2026-12-07: the verifier was removed in the removal review (D-065); a finding of medium or higher inside the diff goes to the fixer.

## Q-019 What counts as a test file for revert-and-rerun (2026-11-30, layer 17)

- **Question:** the slice says the non-test part of a spine diff is reverted, but not how a test file is told apart.
- **Chosen for now:** by path only: a `tests/`, `Tests/`, `test/`, `__tests__/`, `spec/` or `*Tests/` folder, or a name such as `test_*.py`, `*_test.*`, `*Test(s).swift|kt|java`, `*.test.*`, `*.spec.*`. Everything else is reverted, fixtures and intent files included, so a change to `BEHAVIORS.md` alone comes out `unpinned` and asks.
- **Settling act:** the builder reads the first production `unpinned` or `no_drill` record and says whether a project needs its own test paths (a `profile.merge` list) or whether intent files should be left out of the revert.

## Q-020 What the citation check scans and what counts as a citation (2026-11-30, layer 18)

- **Question:** the slice says "every id in every tracked source file" and names the form `(D-012)`, but not whether prose is scanned, or whether an id with other punctuation counts.
- **Chosen for now:** every tracked file except `.md` files (prose and the registers themselves) and binary files. Only a single id in parentheses is read: `(D-012)`, `(A-002)`, `(BH-004)`, `(Q-003)`; `BH-004` in a test name or comment without parentheses is not. A `D-` or `A-` resolves to a `## <id>` heading in `DECISIONS.md`, a `BH-` in `BEHAVIORS.md`, a `Q-` in `OPEN_QUESTIONS.md`, all under `docs/agent/`. A superseded or closed entry still resolves.
- **Settling act:** the builder reads the first production run where the check fails and says whether markdown files, lists such as `(D-001, D-002)`, or closed entries should be treated differently.

## Q-021 Who keeps the slice fields current (2026-11-30, layer 19)

- **Question:** the slice names `gate_failures`, `status`, `feature` and `riskiest` but not who writes them, how a task names its slice, or whether a lane at the stacked cap fails or warns.
- **Chosen for now:** the lead edits them in `team.json`. A task cites a slice by its `id` as a whole word. A lane with 5 or more stacked pull requests fails the check. Active slices are counted per builder agent (the owner lane's `agent`, else its name).
- **Settling act:** the builder reads the first production run with slices and says whether `land.py` or `studio.py run` should count gate failures itself.

## Q-022 What the constraint defaults are and what an unchecked row means (2026-11-30, layer 20)

- **Question:** the slice gives no numbers for the defaults, no check command per stack, and does not say whether a row with no check command may block.
- **Chosen for now:** coverage 80% of new lines (block, checked only for Python with pytest-cov, a total and not a new-line figure), performance budget (iOS: launch under 2 s, memory under 200 MB, under 1% dropped frames; else p95 under 300 ms; warn), accessibility no critical WCAG 2.2 AA violation (warn, pa11y-ci when the project lists it), security no high-severity vulnerability or leaked secret (block, `npm audit` or gitleaks when found), architecture boundaries (warn). Every other check command is left empty. An unchecked row is a note in the merge facts, never a pass and never a block. A `Q-` parked for an unanswered question blocks `slice-0`, which no slice carries, because `park` needs a block target and a quality bar should not stop work.
- **Settling act:** the builder reads the first production `CONSTRAINTS.md` and says which numbers, commands and on_fail values they want as the defaults, and whether an unchecked `block` row should stop a merge.

## Q-023 How a comment is told from a hedge, and who is the builder (2026-11-30, layer 21)

- **Question:** the slice says a hedged comment is asked once more and a change request is a fix task, but not how the two differ, or how the agent's own comments are told from the builder's when both use one GitHub account.
- **Chosen for now:** only "yes", "approve", "go", "ship it", "lgtm" and similar, said alone, are approved (the `studio.py` words). A plain no, or a comment holding a change word (change, fix, rename, remove, add, use, make, should, must, needs, instead, wrong, revert, do not), is a change request. Everything else, and anything with a question mark, is hedged. A comment containing `<!-- studio:agent -->` or the stack block is the agent's; only a builder comment newer than every agent comment is read. An approved issue prints a `studio.py rule` command, not a merge command.
- **Settling act:** the builder reads the first production `land.py inbox` output that sorted a comment wrongly and says which words should move.

## Q-024 Glossary note rule (2026-11-30, layer 21)

- **Question:** the slice says a brief that uses a capitalised term the glossary does not hold prints a note, but not which capitals count.
- **Chosen for now:** a run of capitalised words that does not start a sentence and is not a glossary term (case-insensitive, whole phrase). Product and file names (GitHub, Xcode) also print a note; it never fails. `studio.py ask` and `land.py` print it the same way.
- **Settling act:** the builder reads the first brief with a note they did not want and says whether a stop list is needed.

## Q-025 What counts as a brief, and whether a missing FACTORY.md fails (2026-11-30, layer 22)

- **Question:** the slice says an item moved to `ready-for-human` must carry the four parts, but not where they are read, and says `team_check.py` fails an empty answer, not a missing file.
- **Chosen for now:** the four parts are read from the pull request or issue body, in the shape `land.py` prints: `Decision:`, `Recommend:`, `Proof:`, and `If yes:` with `If no:` or `Options:`; a value of `n/a` counts as missing. Only `land.py ready-for-human <n>` is refused; a label added by hand in GitHub is not caught. A missing FACTORY.md does not fail, and an event project is never checked; a cell that starts with `<` counts as empty.
- **Settling act:** the builder reads the first production `ready-for-human` item and says whether the brief may live in a comment, and whether a missing FACTORY.md should fail.

## Q-026 Where the doubt pass is switched on, and how the lens reads the doc (2026-11-30, layer 23)

- **Question:** the slice adds `review.sources` and says `lens-doubt` is production only, but names no field that installs and switches on the doubt pass, and the correctness lens has no way to read a doc.
- **Chosen for now:** a second profile field, `review.doubt` (`off | spine`, production `spine`), installs `lens-doubt.md` and tells the lead to spawn it. The correctness lenses get the `WebFetch` tool, and read the cited or official doc only when `review.sources` is `required`. "Spine" at plan time is the classifier's rule applied to the paths the plan names; there is no diff yet, so the lead judges it.
- **Settling act:** the builder reads the first production doubt reply and the first sources finding and says whether the field is wanted, whether the lens should fetch, and whether the lead should run a script for the spine test.
- Partly settled 2026-12-07: the doubt lens was removed in the removal review (D-065). The sources half stays open.
- Open again 2026-12-08: the doubt lens is restored, as safety (D-064 and D-065 addenda), so the doubt half is open too and the settling act stands. The lead is gone: the session that builds a spine task spawns it (review-loop step 2).

## Q-027 Which behaviors a UI change touches, and how the hero flow is marked (2026-11-30, layer 24)

- **Question:** the slice says `land.py` lists the `BH-` ids of the UI flows the diff touches, but not where a UI file names its flow, nor how BEHAVIORS.md marks the hero flow.
- **Chosen for now:** the ids a UI change names: every `BH-###` in the pull request body, the commit message (for `land.py commit`) or the diff. A UI change that names none had no gap (see Settled). The hero flow is a `- Hero: yes` line in a behavior's block. A proof is any file under `docs/agent/proof/<BH-id>/` changed in the range; the named test is judged by the taste lens, not by `land.py`.
- **Settled (orchestrator, 2026-11-30):** a UI change that names no `BH-` id is a doubt in `hero` and `on`, and `land.py commit` refuses it: "a UI change that names no behaviour: its proof cannot be checked; name the BH- id it serves". In `hero`, naming only non-hero behaviors needs no proof.
- **Settling act:** the builder reads the first prototype or production UI change and says whether an unnamed UI change should be a doubt, and whether a proof needs a stricter check than its path.

## Q-028 What a repeat is, and what "three skips in a row" means (2026-11-30, layer 28)

- **Question:** §3.6 gives `/wait-what` +1 and says the weights count only repeat confusion on the same concept, and the eval asks that a concept with many first-time questions and no repeats gives no offer, while `/wait-what` on 3 decisions gives one. It does not say what a repeat is, nor how a skipped lesson is told from a declined offer.
- **Chosen for now:** a `wait-what` counts only when the same concept was unclear on two or more decisions in its window; then every `wait-what` counts +1, and a second one on the same decision is the second clarification (+1). Questions on one decision only, or one question per concept, score 0. A skip is a decline: after three declines in a row (no `lesson` between), the report asks once whether to stop the offers and then offers nothing until a lesson is logged. The explain-back prompt is attached to the first spine question the report shows, so the summary shows it in production only and the checkpoint report on a stacked spine change. Silencing skips only the silenced concept; the next gap may still be offered.
- **Settling act:** the builder reads the first real lesson offer (or its absence) after a week of signals and says whether it came too early, too late, or on the wrong concept.

## Q-029 Task type, the sampled landing, and where the release plan is read from (2026-11-30, layer 29)

- **Question:** the slice names a task type but not where it comes from, which landings count as sampled, nor whether the release plan is read from the checkout or from the integration branch.
- **Chosen for now:** the type is a `type:<name>` label on the pull request, written to `runs.jsonl` by `land.py auto`; no label means the type `general`. A landing is sampled when its count since the last reset is a multiple of 5 (up to 20) and of 10 after that; the report lists the last three per type. `docs/agent/release.md` is read from the checkout, so a plan the builder has not merged still passes. Production is `profile.review.leaf_doubt == verifier_fixer`, as in `summary`.
- **Settling act:** the builder labels a few pull requests, reads the first report with a sample and says whether the types and the sampling are useful, and whether the release plan should be read from `origin/<integration>` instead.

## Q-030 What a session is, what a checkpoint is, and where CODING_STANDARDS.md installs (2026-11-30, layer 30)

- **Question:** the slice says "a session counter" and "one change per checkpoint" without saying what is counted, and the standards file is wanted by the lenses without saying in which states it exists.
- **Chosen for now:** one `retro --due` call is one session, run once at session start in production. Sessions fall in windows of five; the first session after new friction is logged, else the fifth, carries the retro, so at most one retro per window. A checkpoint is that window (production) or `graduate` (event, prototype). `--done` needs a retro open in the window, an active `D-` whose `--why` is filled, and refuses a second change in the same checkpoint. The counter lives in `.product-studio/retro.json`, git-ignored. `CODING_STANDARDS.md` installs in every state with the team module (a standards file is not production machinery); the lenses read it only when it exists. A `Commit:` line is added to new `D-` entries; old entries are not rewritten.
- **Settling act:** the builder runs a week of production sessions, then says whether 1 in 5 felt right and whether a prototype wants the standards file at all.

## Q-031 Who can write the paid-run marker, and what a refused spend does to the ledger (2026-12-01, layer 33)

- **Question:** the slice says the builder creates `.product-studio/paid-ok` and the hook never does. Nothing stops an agent from writing it through a Bash redirect, and the guard sees only the script a command names, not one that script starts. Separately, `studio.py spend` is told to append and then compare: should a refused spend stay in the ledger?
- **Chosen for now:** the Write and Edit tools ask before touching the marker (a permission rule); a Bash write to it is not blocked. A spend that would pass the cap is refused before anything is written, so the ledger holds only money that was allowed. The guard denies any command with a word that names a labelled script, even an `echo`.
- **Settled (2026-12-01, orchestrator review):** the marker half. `guard_paid_run` denies any Bash command that names the marker, and the generated settings deny Write and Edit on it. The ledger half stays as chosen.
- **Settling act:** the builder says whether a refused spend should leave a row marked refused.

## Q-032 What counts as a recorded slice, and the tokens per role (2026-12-01, layer 35)

- **Question:** the slice does not say which trace lines are slices, nor how to charge tokens to a role when the trace holds one token count per run.
- **Chosen for now:** a slice is a trace line with a model per role and an outcome (lines of `studio.py run`; the landing lines of `land.py` carry no models); lines with the same slice id merge. Rework rounds come from `rework_rounds` when that line has it. A row's tokens are the whole slice's tokens for each role in it. A model counts as tied when its landed count is within the margin of the best model of its role, whatever the sample sizes.
- **Settling act:** the builder runs `bench` on the first 30 real slices and says whether the rows mean what they expected, and whether `land.py` should write the models too.

## Q-033 The trigger eval did not run after two skill descriptions changed (2026-12-01, layer 36)

- **Question:** `git diff c575844..HEAD -- skills/*/SKILL.md` shows two changed descriptions: `product-studio` (`mvp` became `prototype`) and `review-loop` (it now names trunk mode, landing a slice and a checkpoint). A changed description needs the trigger eval. It is a paid model run, so it was not started.
- **Chosen for now:** the descriptions stay as the layers wrote them, and the context budget holds (always loaded 1481 of 1500 tokens).
- **Settling act:** the builder runs `python3 evals/run.py triggers --skill product-studio --runs 3` and the same for `review-loop`, and reads the summary.
- **Since:** 2026-12-03: the `product-studio` half ran on 3.4.0 (D-048). The `review-loop` half was not run.

## Q-034 Protected lines for agents with no version 2 wording, and the report ceiling (2026-12-01, layer 39)

- **Question:** the verifier, the lens for the prototype and the research agents did not exist in version 2 (c575844), and the 250-word production report is measured in `tests/test_replay.py`, not by the validator.
- **Chosen for now:** the verifier and the fixer protect their own current sentences; the web rule also covers an agent whose tools line holds the research placeholder (researcher, expert) or that inherits the web tools (idea-completer). The 90% warning covers the validator's measures only; the report ceiling is not warned about.
- **Settling act:** the builder says whether the report words should move into the validator, and whether the verifier and the completer should carry these lines.

## Q-035 A constraint that is "not set" passes in production (2026-12-01, layer 46)

- **Question:** `constraints init` writes a row it has no check command for as `not set`, and a `not set` row is a note, so a production project could be promoted and released with no quality bar at all. Layer 42 (D-003) stops a number with no check; it says nothing about no number.
- **Chosen for now:** a merge still goes on with `not set` and `none`, but `land.py promote` and `land.py release` refuse in production while a `block` row is `not set` or empty, and name the two ways out: a number with its check command, or `--set <id>=none`, the builder's ruling that the row has no bar; `constraints init --force` keeps every row the call does not name. Stacking every pull request until the bar is set would stop all automatic landing for one project-level answer and ask the same question once per pull request.
- **Settling act:** the builder confirms, or asks for `not set` to stack every pull request, or for no gate.

## Q-036 Who may write docs/ATTRIBUTION.md and the leverage map? (2026-12-01, layer 3.1-14)

- **Question:** D-017 makes the exemption a line the builder has landed. The rows that decide whether an exemption is needed, `docs/ATTRIBUTION.md` and the leverage map, are still written by the agent. A copyleft asset left out, or classed permissive with cells that do not name GPL or AGPL, never meets the block.
- **Chosen for now:** unchanged. The agent writes them. A wrong class is caught only by the GPL, AGPL and LGPL names in the Licence and Embeds cells, and by review.
- **Settling act:** the builder says whether those two files should also be intent files, or whether the class of a row needs a second check.
- Partly settled 2026-12-01 by the builder: see D-018. The licence table is a spine path in production; the leverage map, a row classed wrong and an asset never listed stay as chosen.

## Q-037 The always-loaded row is 2,008 real tokens against a ceiling of 1,500 (2026-12-04, 3.5.0 item 4)

- **Question:** counted in real tokens with the whole listing (D-056), the row was 2,068; item 4 shortened the agent-type descriptions and dropped the pin's default lines, and the validator now counts the longest pin, with a named search tool and a design tool (D-057). The row is 2,008: the listing 1,334, of which the four skill descriptions 1,103; the longest pin 585 (the default pin 503); the card 89. The listing alone is 89% of the ceiling. Descriptions change only in item 2, and only if the crowded test fails; plan.md's rule says to shorten the pin first, then descriptions keeping every trigger phrase, and if it still cannot fit, to stop and propose the D- that raises the ceiling.
- **Chosen for now:** nothing more is cut. The gate fails on this row only, so `tests/test_bundle.py` fails wherever it needs the validator to pass.
- **Proposed:** a D- that raises the always-loaded ceiling to 2,100 real tokens, naming the failure: the ceiling was set in characters / 4 (spec 8.3) over a listing that did not count the agent types or wait-what, so 1,500 real tokens was never what the bundle loaded; at 2,008 the row is 95% of 2,100. Or the builder rules that the skill descriptions are trimmed, keeping every trigger phrase, with a paid trigger run after.
- **Settling act:** the builder picks one.
- **Settled 2026-12-04 by the builder:** see D-059. The ceiling is 2,100 real tokens, the old 1,500 at characters / 4 converted, and the row is frozen at 5,997 characters (2,008 real tokens), in characters so a ratio refresh does not move it.

## Q-038 Questions from subagents and workflows (2026-12-07, 3.6.0 PR 5)

- **Question:** a subagent or a workflow that meets a decision stops the run or guesses silently. Should it take the default, record an `A-###` entry (the question, the default taken, whether it can be undone), and should a checkpoint list them in one batch, the ones that cannot be undone first?
- **Evidence:** 2026-12-07 ideation-lab test: 3 stops; a question asked at 12:39 was knowable at 12:29. D-066 batches the questions knowable before work; this covers the ones that come up inside agents.
- **Chosen for now:** nothing built. Agents follow the question standard in `human-loop.md`.
- **3.10.0 (D-090):** a delegate run only: the run prompt `studio.py preflight` prints says to take the recommended default, record an `A-` entry and list it in the report. Text, held by nothing; still open.
- **Settling act:** the builder says whether to build it, after the next real project.

## Q-039 A short decision brief at each decision point (2026-12-07, 3.6.0 PR 5)

- **Question:** at each decision point (lock, verdict, the move to production), should the skill write a short brief (the decision, the options, the evidence, whether it can be undone) that the builder can take to any reviewer?
- **Evidence:** 2026-12-07 graduate on a builder's project: the table read literally gave Stop, the run invented "Continue, gated", and the report kept the choice but not the recommendation (D-063 fixes the record, not the brief).
- **Chosen for now:** nothing built.
- **Settling act:** the builder says yes or no.

## Q-040 The ADR folder when the builder limits where files may be written (2026-12-07, 3.6.0 PR 5)

- **Question:** graduate writes ADRs to a fixed folder. When the builder limits where the agent may write, should the folder be a setting?
- **Evidence:** raised by the builder in the 3.6.0 plan; not yet seen failing in a project.
- **Chosen for now:** the fixed folder.
- **Settling act:** the builder names the case, or a project hits it.

## Q-041 Teams of several people with their own agents and branches (2026-12-07, 3.6.0 PR 5)

- **Question:** land.py and the merge policy assume one builder who approves. A team of several people, each with their own agents and branches, merges in other ways. What should the bundle support?
- **Evidence:** 2026-12-05 hackathon: three people committed on separate branches and merged at 16:21; the bundle was not used. Frozen by D-067 until a real project uses the delivery half.
- **Chosen for now:** nothing built.
- **Settling act:** a real team project uses the bundle, or the builder asks.

## Q-042 The safety floor outside a studio project (2026-12-07, 3.6.0 PR 5)

- **Question:** the safety floor (the guards, the deny rules, the sandbox) exists only after setup, and the session card says nothing outside a studio project. Should the card offer a one-minute setup, within the always-loaded freeze (a new line replaces one)?
- **Evidence:** 2026-12-05, a builder's project: `.product-studio/` stayed empty, so no setup, no lock, no land.py, no safety floor; 2026-12-07 graduate then found gaps on the deployed server that no step had asked about.
- **Chosen for now:** nothing built; the card is unchanged.
- **Settling act:** the builder says yes, with the line it replaces, or no.

## Q-043 Max without Ultracode: which orchestrator runs? (2026-12-07, 3.6.0 PR 5)

- **Question:** on Max the builder drives with dynamic workflows (Ultracode). With Ultracode off, the profile still says workflows are allowed; which orchestrator actually runs is not tested.
- **Evidence:** 2026-12-05: the builder drove with their own prompts and Ultracode. D-065 removed the agent-team path, so subagents, dynamic workflows and worktree sessions remain.
- **Chosen for now:** untested.
- **Settling act:** one Max session with Ultracode off, run by the builder.

## Q-044 Restore lens-validation-impact if a builder's prototype pilot runs through review-loop (2026-12-08, 3.6.0 PR 6)

- **Question:** D-065 removed `lens-validation-impact`, the prototype lens that says whether a change serves the validation question and the kill metric. A builder's pilot is a prototype-state validation. If that pilot runs through review-loop, should the lens come back, and as safety or convenience?
- **Evidence:** its only source was the bundle's own spec (spec P0-7; D-064, "Doubt kept in view"). No project has run a prototype through review-loop, so its use was never observed. Frozen by D-067 until a real project uses the delivery half; the pilot would be that project.
- **Chosen for now:** removed (D-065); a prototype runs the correctness, security and taste lenses.
- **Settling act:** the pilot runs through review-loop in the prototype state; then restore the lens (b002357 has it) and decide its kind.

## Q-045 A cap on attempts at the local gates before a pull request (2026-12-12, after 3.8.0)

- **Question:** Fixer rounds are capped (D-075), but nothing counts how often a session retries the same failing local gate (format, build, tests) before it opens a pull request. Should that have a cap too?
- **Evidence:** no project run has shown it. The decay of repeated attempts is the same source as D-075.
- **Chosen for now:** nothing built. Frozen by D-067 until a real project shows the need.
- **3.10.0 (D-090):** a delegate run only: the run prompt says at most 3 tries at a local gate. Text, held by nothing; still open.
- **Settling act:** a run in a real project retried the same failing gate 3 or more times, shown by `friction.jsonl` or a transcript.

## Q-046 Stop the fixer early when a round repeats the findings of the round before (2026-12-12, after 3.8.0)

- **Question:** When a fixer round ends with the same findings as the round before, should the loop stop there and not use the rounds that are left?
- **Evidence:** none yet. A leaf whose only doubt is a lens finding is held when its rounds are used up (D-075), so it leaves no line in the trace. The round counter and the verdicts of each commit are kept for it all the same. Read on 2026-12-12 in a builder's project, the only one on the builder's machine with such records: its pull requests 61 to 65 all landed with 0 rounds counted, so nothing is settled. On 65 the correctness lens failed on one commit and passed on the next, and the counter still says 0.
- **Chosen for now:** nothing built. Frozen by D-067 until a real project shows the need.
- **3.10.0 (D-090):** a delegate run only: the run prompt says to stop a fixer early when a round repeats its findings. Text, held by nothing; still open.
- **Settling act:** in a real project, pull requests that used every round, held or stacked, ended with the findings of the round before. Read the rounds in `studio/rounds/<pr>.json` and the findings of each commit in `studio/verdicts/<sha>/`, both under the git common directory of the clone that ran them. `runs.jsonl` alone cannot show it: a held pull request writes no line there. Compare the verdicts from commit to commit as well: the counter moves only when a session runs `verdict.py round`, so a fix made without it is not counted.

## Q-047 A fresh start from the task statement once the rounds are used up (2026-12-12, after 3.8.0)

- **Question:** When the rounds are used up, should a new agent start again from the task statement, in place of another round on the same code?
- **Evidence:** seen elsewhere: a fresh start at the right point can restore debugging effectiveness (Adnan and Kuhn, arXiv 2506.18403, 2025). Not seen in a project.
- **Chosen for now:** nothing built. Frozen by D-067 until a real project shows the need.
- **3.10.0 (D-090):** a delegate run only: the run prompt says one fresh agent then starts from the task statement. Text, held by nothing; still open.
- **Settling act:** the same records as Q-046, which show pull requests that used every round and ended with the findings of the round before.

## Q-048 An exploratory agent that drives the running app the way a user would (2026-12-12, after 3.8.0)

- **Question:** Should an agent walk through the running app as a user would, to find what the journey tests do not check?
- **Evidence:** seen elsewhere: Meta, Forum, 2026-10-15, as the builder's request names it; one web search on 2026-12-12 did not find the source, so it was not read.
- **Chosen for now:** nothing built. Frozen by D-067 until a real project shows the need.
- **3.10.0 (D-090):** a delegate run only: the run prompt asks for a stranger agent after each promotion that sees only the address and `live-demo.md`, on desktop and at 380 px. Text, held by nothing; still open.
- **Settling act:** a person finds a bug in a real project that the journey tests missed.

## Q-049 Agents read the live view hierarchy before a UI edit (2026-12-12, after 3.8.0)

- **Question:** Before a UI edit, should the agent read the view hierarchy of the running app, so that it edits the element the person means?
- **Evidence:** seen elsewhere: the same source as Q-048, also not read.
- **Chosen for now:** nothing built. Frozen by D-067 until a real project shows the need.
- **Settling act:** a UI edit in a real project lands on the wrong element.

## Q-050 Fetch the demo address instead of trusting the line (2026-12-18, D-077)

- **Question:** Should a script request the URL in `live-demo.md` at the first build checkpoint and before submission, and fail when it does not answer?
- **Evidence:** seen in a project: Buildathon Berlin, 2026-12-17, where no address was hosted (D-077). A fetch from the session's machine does not prove another network reaches it.
- **Chosen for now:** the address is required at lock (`enforced`); that it answers is the builder's "Live since" and "Checked from another network" lines (`advisory`).
- **Settling act:** a real project fills "Live since" while the address does not answer, or a demo is lost to an address that a check would have caught.

## Q-051 Where an adopted lock hands over (2026-12-18, D-077)

- **Question:** After an adopted lock, should the next phase be team-forge, as after any lock, or go straight to the builder's part, since the team already split the work outside the studio?
- **Evidence:** none yet: no adopted lock has been run in a real project.
- **Chosen for now:** step 6's handoff is unchanged. team-forge is frozen by D-067, so no adopted path is built there.
- **Settling act:** a real project runs an adopted lock and team-forge either helps the builder's part or is skipped by hand.
