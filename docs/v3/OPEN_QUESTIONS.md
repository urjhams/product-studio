# Open questions of the v3 build

A `Q-` is something the spec did not answer or the run could not do. Each one says what was chosen for now and the act that would settle it. Dated history: a settled entry is marked, not deleted.

## Q-001 The model-backed ideation flows were not run (2026-11-30, at c575844)

- **Question:** spec §8.2 makes "the ideation flows in `evals/flows/ideation-*` pass" the gate of order 0. Each run is a paid model session (ceilings in `evals/run.py`: 40 USD for `ideation-max`, 25 USD for `ideation-pro`).
- **Chosen for now:** the flows and their graders are updated with the stack; the gate that ran is the unit suite, the validator and the anchoring test. No paid run was started without the builder.
- **Settling act:** the builder runs `python3 evals/run.py flow ideation-pro` (then `ideation-max`) and reads the summary.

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

## Q-008 A leaf pull request in event and prototype (2026-11-30, layer 09)

- **Question:** with `review.leaf_doubt` `next_slice`, "nothing stacks" and the finding becomes a fix slice. In trunk mode leaf work lands through `land.py commit` and the checkpoint already writes fix slices, but a leaf pull request can still be opened by hand.
- **Chosen for now:** such a pull request is decided as before: a lens doubt stacks it. Merging it with its findings written as fix slices would land a failed lens without a person.
- **Settling act:** the builder says whether a leaf pull request in these states merges and writes its findings as fix slices.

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

## Q-012 Shared code beside a tagged test (2026-11-30, layer 12)

- **Question:** the slice makes a change to a `BH-` tagged test spine. It does not say what a change to setup, a helper or a file-wide skip in the same file is.
- **Chosen for now:** spine. A changed line outside every test, in a file that holds a tagged test, counts, because it changes what the tagged tests check. An untagged test beside a tagged one stays leaf. `land.py` passes each changed file whole, so the classifier sees the whole file.
- **Settling act:** the builder reads the first stacked change of this kind and says whether shared test code should be leaf.

## Q-013 Skips the classifier cannot see (2026-11-30, layer 12)

- **Question:** a tagged test can also be skipped outside its file: in a test plan (`.xctestplan`), a CI filter, or a test runner's configuration. Deletion of user data, an irreversible class, has no path of its own either.
- **Chosen for now:** the classifier reads test files only. CI configuration is a sensitive path, so it stacks anyway; a test plan does not. Deletion of user data is left to the project's `spine_paths`.
- **Settling act:** the builder names the test plan and data-deletion paths of the first production project, and they join the defaults.
- Partly settled 2026-11-30 by layer 13: `**/*.xctestplan` is a sensitive path, so a test plan change stacks like CI configuration. A runner's own configuration and data-deletion paths stay open.

## Q-014 `.env.example` and the `Read(**/.env.*)` deny rule (2026-11-30, layer 13)

- **Question:** the slice keeps `.env.example` readable, but the decided rule `Read(**/.env.*)` matches it, and in Claude Code a deny rule wins over every allow rule, so no rule can exempt it.
- **Chosen for now:** the decided rules, unchanged (the conservative side: the Read tool cannot open `.env.example` either). `guard_secrets` exempts `.env.example` and `.env.sample`, so `cat .env.example` through Bash works.
- **Settling act:** the builder chooses between keeping the wide rule and naming the real files instead (`.env.local`, `.env.production`, ...), or Claude Code documents a negated pattern in permission rules.
