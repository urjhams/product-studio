# Product Studio v3: build plan

Written by the orchestrator on 2026-11-30 from `docs/v3/spec.md` (rev 2), on top of commit c575844 (version 2.0.0).
One entry per stack layer. Each layer is one branch with one change, built on the layer before it, so a failure names its layer.

The spec is the record of the reasoning and is read once, by the orchestrator. An implementer gets its layer's slice of the spec (the line ranges below) and pointers, never the whole spec (spec §8.1).

| Layer | Branch | Change | Spec |
|---|---|---|---|
| 00 | `v3/00-plan` | this plan, the spec, the open questions | §8.1 |
| 01 | `v3/01-rulings` | Ruling store, ask, and approval parsing | P0-3 (store and approval parts) |
| 02 | `v3/02-ideation-seal` | Ideation: sealed rough idea, past winners, grill rounds | P1-11 |
| 03 | `v3/03-glossary` | Glossary and the wait-what command | P1-16 |
| 04 | `v3/04-taste-recipes` | Taste recipes and the kit page | P2-13 |
| 05 | `v3/05-attribution` | Attribution from the leverage map | P2-14 |
| 06 | `v3/06-trunk-mode` | Event trunk mode | P0-1 |
| 07 | `v3/07-spine-leaf` | Spine and leaf | P0-2 |
| 08 | `v3/08-human-loop` | Human loop: touchpoints, interrupt classes, report | P0-3 (rest) |
| 09 | `v3/09-parking` | Parking: open questions that block only their branch | P0-4 |
| 10 | `v3/10-behavior-spine` | Behaviour-based spine, taste class, replays | P0-5 |
| 11 | `v3/11-context-budget` | Context budget with ceilings | §8.3 |
| 12 | `v3/12-verifier` | Verifier agent between finding and fixer | P1-5 |
| 13 | `v3/13-mutation-check` | Revert-and-rerun for spine ranges | P1-6 |
| 14 | `v3/14-citation-check` | Citation check for decision and behaviour ids | P1-7 |
| 15 | `v3/15-slicing-wip` | Slicing, WIP limits and the context pack | P1-8 |
| 16 | `v3/16-constraints` | CONSTRAINTS.md: the quality bar as numbers | P1-13 |
| 17 | `v3/17-briefs` | Brief format and asynchronous re-entry | P1-14 |
| 18 | `v3/18-factory` | Factory document and ticket states | P1-17 |
| 19 | `v3/19-doubt-source` | Doubt pass at plan time and source-driven framework code | P1-18 |
| 20 | `v3/20-metrics` | Human-load metrics | P1-9 |
| 21 | `v3/21-ledger` | Mechanism ledger | P1-10 |
| 22 | `v3/22-event-kit` | Event kit: prepare the day before | P1-12 |
| 23 | `v3/23-growth-loop` | Growth loop | P1-15 |
| 24 | `v3/24-trust-release` | Trust ramp and release gate | P1-19 |
| 25 | `v3/25-retro-memory` | Retro sampling, dated memory, coding standards | P1-20 |
| 26 | `v3/26-paid-private` | Paid calls and private data paths by state | P2-15 |
| 27 | `v3/27-learning-mode` | Learning mode: teach-back after a grill round | P2-16 |
| 28 | `v3/28-release-3` | Version 3.0.0: manifests, README, results | release |

## Conventions (every implementer reads this part, then only its own layer)

- **Read only** this part, your layer's entry, your spec slice and the files your entry points at. Do not open `docs/v3/spec.md`.
- **Where things live.** `skills/<skill>/SKILL.md` is what the model loads: under 500 lines, 200 is the target; detail goes in `references/`, and the validator fails a reference that SKILL.md never names. `skills/<skill>/templates/` is what a project gets: a `module.json` lists each file and `scaffold.py` installs it (scripts land in `scripts/studio/`, hooks in `.claude/hooks/studio/`, agents in `.claude/agents/`). `skills/product-studio/scripts/studio.py` is copied into every project.
- **State decides defaults.** `PRESETS` in `studio.py` compile into `profile`. Scripts read the profile, never the state label. A project file written by version 2 must still load: a new field gets its default when the file is loaded or recompiled.
- **Python.** Standard library only. Match the file you edit: type hints, short comments that say why, pure functions for decisions.
- **Tests.** `tests/test_*.py`, unittest style, table-driven where a rule has cases. No model call, no network, no real GitHub: `tests/test_land.py` shows the scratch repository and the fake `gh`.
- **Gate.** `python3 -m pytest -q` (about 3 minutes; run a single file while you work) and `python3 scripts/validate_bundle.py`. Both green before the commit.
- **Every new hook, lens, agent or rule names the failure it answers**, with its source from your slice. Until layer 21 adds the `answers` field, write it as one line in the file's docstring or first comment.
- **Words.** Plain English, short sentences, the style of the files beside yours. Never "currently": a claim about code carries its date or commit. When a default changes, the README table and the state reference change in the same layer.
- **Smallest change that satisfies the slice.** No option nobody asked for, no abstraction with one use, no file "for later".
- **Never:** install anything, call the network, push, touch the real GitHub remote, or run a model-backed eval (`evals/run.py triggers | flow | loop`): those cost money.
- **A question the slice does not answer:** take the most conservative choice, append a `Q-` entry to `docs/v3/OPEN_QUESTIONS.md` (the question, what you chose, the act that would settle it), and continue.
- **Git.** `git switch -c <branch>` from the current HEAD. One commit, conventional message, body says what and why. End the message with the line `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`. Leave the tree clean.


## Order 0: ideation first

Gate before the next order: unit tests and the validator pass, and the anchoring test (spec §7.3) is in them. The two model-backed ideation flows were updated but not run: see Q-001.

### Layer 01: Ruling store, ask, and approval parsing

- **Branch:** `v3/01-rulings`
- **Implements:** P0-3 (store and approval parts)
- **Spec slice:** `docs/v3/spec.md` lines 70-79, 184-187, 203, 479, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (main(), decide(), FRICTION); tests/test_studio.py; skills/product-studio/SKILL.md; skills/product-studio/references/house-rules.md
- **Decided by the orchestrator, so the layer needs no question:** Build `studio.py rule "<question>" "<answer>" [--approval] [--decide --why ...]` appending to `.product-studio/rulings.jsonl` (verbatim answer, date, commit), and `studio.py ask "<question>" --recommend "<rec>" --why "<reason>"` which searches the store first (normalised text match) and exits non-zero printing the stored answer when the question was already ruled. `ask` refuses a question without a recommendation (CV-1). With `--approval`, parse the answer with one pure function: only an unambiguous yes ("yes", "approve", "approved", "go", "ship it", "lgtm") is approved; hedged text ("looks fine", "I guess so", "probably ok") is recorded as not approved and the command says to ask once more with yes/no. The interrupt classes and the queue come in layer 8: leave room, do not build them.

### Layer 02: Ideation: sealed rough idea, past winners, grill rounds

- **Branch:** `v3/02-ideation-seal`
- **Implements:** P1-11
- **Spec slice:** `docs/v3/spec.md` lines 395-398, 167-173, 469, 33-62
- **Start from:** skills/ideation-lab/scripts/ideation.py (BUILDER, start(), log(), check()); skills/ideation-lab/SKILL.md; skills/ideation-lab/templates/track-brief.md, scorecard.md, lock.md; skills/team-forge/templates/agents/researcher.md and skills/ideation-lab/references/; tests/test_ideation.py; evals/flows/ideation-max and ideation-pro (fixture.sh, graders/, prompt.md)
- **Decided by the orchestrator, so the layer needs no question:** Anchoring rule as a check: `ideation.py log` refuses the first generator entry unless `ideas/builder.md` exists (a `seal` subcommand writes it with a timestamp into the run log, or records that the builder has no idea yet: an explicit empty seal is allowed, silence is not). `ideation.py check` fails when the seal entry is not earlier than the first generator entry. Add a deterministic grader to both ideation flows for this (read an existing grader file for the format). Update the flow fixtures only as far as the new rule needs. Do not run the flows: they are model-backed.

### Layer 03: Glossary and the wait-what command

- **Branch:** `v3/03-glossary`
- **Implements:** P1-16
- **Spec slice:** `docs/v3/spec.md` lines 417-419, 205, 33-62
- **Start from:** skills/product-studio/scripts/studio.py; .claude-plugin/plugin.json; scripts/validate_bundle.py (check_manifests); skills/product-studio/SKILL.md; tests/test_studio.py, tests/test_bundle.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py term "<term>" "<definition>"` creates `GLOSSARY.md` at the project root on the first resolved term (never before), keeps it sorted, and replaces a definition only with `--supersede`. `studio.py term --list` prints the terms. The command is a plugin command file `commands/wait-what.md` at the bundle root (Claude Code loads `commands/` from a plugin root by default); on other hosts the same text is reachable from the product-studio SKILL.md reference map. Its body: re-pitch the last message in Simplified Technical English, only GLOSSARY.md terms, one more sentence of context, then log the event with `studio.py signal wait-what --concept <tag>` if that subcommand exists (layer 23 adds it; write the line so that it is skipped when absent). Teach validate_bundle.py that `commands/*.md` exist and need a `description` frontmatter line.

### Layer 04: Taste recipes and the kit page

- **Branch:** `v3/04-taste-recipes`
- **Implements:** P2-13
- **Spec slice:** `docs/v3/spec.md` lines 437-439, 33-62
- **Start from:** skills/ideation-lab/templates/taste-board.md; skills/ideation-lab/scripts/ideation.py (check()); skills/ideation-lab/references/design-tools.md; skills/team-forge/templates/agents/design-polish.md; skills/review-loop/templates/agents/lens-taste.md; tests/test_ideation.py
- **Decided by the orchestrator, so the layer needs no question:** Keep the yes/no statements the taste lens already reads. Add a references table: `source | what we take | tokens (colour, type, radius, motion) | verified on`. `ideation.py check --lock` fails a reference row with no "what we take" or no date; a row whose tokens could not be read from the source says `not verified`. The design-polish agent brief gains one first-hour task: a `/kit` page (web) or a SwiftUI preview that renders exactly those tokens.

### Layer 05: Attribution from the leverage map

- **Branch:** `v3/05-attribution`
- **Implements:** P2-14
- **Spec slice:** `docs/v3/spec.md` lines 440-442, 87-106, 33-62
- **Start from:** skills/ideation-lab/templates/leverage-map.md; skills/ideation-lab/scripts/ideation.py (LOCK_FILES, check(), table()); skills/graduate/references/audit-round.md, skills/graduate/SKILL.md; skills/product-studio/scripts/studio.py (set_value: state change); tests/test_ideation.py, tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Leverage map rows gain a licence class (`permissive | attribution | NC | research-only`), source and "what was changed". `ideation.py attribution` writes `docs/ATTRIBUTION.md` from the locked leverage map (idempotent; a row without a class fails). `studio.py licences` reads `docs/ATTRIBUTION.md` and exits non-zero in the `production` state when a row is `NC` or `research-only` (mvp: prints a flag, exit 0; event: silent). The graduate audit round runs it.

## Order 1: P0

Gate before the next order: the event replay, the production replay and the six spine classifier fixtures pass (`python3 evals/run.py replay event`, `replay production`, `tests/test_merge_policy.py`). Then one report to the builder: "P0 ready to test".

### Layer 06: Event trunk mode

- **Branch:** `v3/06-trunk-mode`
- **Implements:** P0-1
- **Spec slice:** `docs/v3/spec.md` lines 358-363, 87-106, 272-278, 467, 33-62, 450-461
- **Start from:** skills/review-loop/templates/scripts/land.py (main(), promote(), summary(), local_verify()); merge_policy.py (POLICIES, decide()); skills/product-studio/scripts/studio.py (MERGE_POLICIES, _preset, PRESETS, set_value, check_shape, recompile); skills/review-loop/templates/hooks/guard_git.py (branch_first) and guard_merge.py; skills/review-loop/templates/module.json (permissions); skills/product-studio/references/event-state.md; skills/review-loop/references/merge-policy.md; README.md state table; tests/test_land.py (how a fake gh and a scratch repository are built), tests/test_merge_policy.py; evals/run.py (policy())
- **Decided by the orchestrator, so the layer needs no question:** Profile gains `integration.mode` (`trunk|pr`) and `review.timing` (`checkpoint|per_pr`); event defaults to `trunk` + `trunk_gate` + `checkpoint`, mvp and production keep `pr`. A project file written by v2 must still load (defaults filled in recompile). `land.py commit -m "<msg>" -- <paths>`: only in trunk mode, only on the integration branch, runs the free gate (format, secrets, build_cmd, test_cmd), refuses when any path is sensitive (and, from layer 7 on, spine) and says to open a pull request for it; commits exactly the pathspec. `land.py checkpoint`: finds the last `checkpoint-N` tag, prints the range for one batch review by the event lenses, records findings as fix slices (a file under `.product-studio/`), tags `checkpoint-N+1`, promotes, prints the report with at most 3 questions. The guard that forbids commits on a protected branch must let `land.py commit` through and nothing else. The default branch still moves only through promote. Event replay: a deterministic test (no model) that lands 20 leaf slices in a scratch repository with a fake gh and asserts 0 pull requests, 1 batch review per checkpoint, at most 3 questions per report, promotion at each checkpoint. Make it runnable as `python3 evals/run.py replay event`.

### Layer 07: Spine and leaf

- **Branch:** `v3/07-spine-leaf`
- **Implements:** P0-2
- **Spec slice:** `docs/v3/spec.md` lines 364-368, 87-106, 33-62, 64
- **Start from:** skills/review-loop/templates/scripts/merge_policy.py (decide()); land.py (act(), stack(), EXIT); skills/product-studio/scripts/studio.py (PRESETS production, SENSITIVE_PATHS); skills/team-forge/templates/docs/TEAM.md, skills/team-forge/templates/scripts/team_check.py (team.json); skills/review-loop/references/merge-policy.md; skills/product-studio/references/production-state.md; README.md; tests/test_merge_policy.py (one row per rule)
- **Decided by the orchestrator, so the layer needs no question:** Profile gains `merge.spine_paths` (defaults: schema, migration, cache-key and auth-model globs; TEAM.md and team.json may add). `decide()` returns `class: spine|leaf` computed from the file list (layer 10 adds the behaviour-based rule and the taste class; write the classifier as its own pure function so that layer can extend it). Leaf with lens findings or a failed lens: new decision `fix` (verifier, then fixer; exit code 13), never `stack`; when `facts.fix_rounds` reaches `review.fixer_rounds` it becomes `hold` with a reason that says to park it as a `Q-` or a fix slice (layer 9 wires parking). Leaf with a structural doubt (policy not from base, gates changed, incomplete file list, wrong base, sensitive path) still stacks: those are the safety floor. Spine always stacks, and the stack output carries one finding per message (a list, one entry per finding). Production default changes from `ask` to `stack_on_doubt` with spine; `ask` stays a valid policy. Never weaken the floor reasons.

### Layer 08: Human loop: touchpoints, interrupt classes, report

- **Branch:** `v3/08-human-loop`
- **Implements:** P0-3 (rest)
- **Spec slice:** `docs/v3/spec.md` lines 369-371, 165-174, 175-183, 188-198, 199-206, 87-106, 70-79, 470, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (the `ask` and `rule` subcommands from layer 1); skills/review-loop/templates/scripts/land.py (summary()); skills/product-studio/SKILL.md (reference map); new skills/product-studio/references/human-loop.md; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py ask --interrupt <class>` accepts exactly the four classes (`irreversible`, `money`, `security`, `critical-path`); an ask with no class is appended to `.product-studio/questions.jsonl` (the queue) and the command says it waits for the next report. `land.py summary` becomes the report: `PASS / ISSUES / BLOCKED`, quoted proof, at most 3 queued questions (plus one per spine finding in production), each as decision, recommendation and reason, proof, what happens on each answer; then the six §3.4 numbers computed from the stores that exist (rulings, queue, verdicts, land log); a number with no data prints `n/a`. Keep the report under 250 words plus the questions. Human-load test: 30 slices through the scripts give at most 3 interrupts, all with a class; a repeated question is refused; the auto-land rate is printed. human-loop.md is one page: the five touchpoints, the classes, push right, the brief. `/wait-what` and async re-entry are other layers.

### Layer 09: Parking: open questions that block only their branch

- **Branch:** `v3/09-parking`
- **Implements:** P0-4
- **Spec slice:** `docs/v3/spec.md` lines 372-375, 279-282, 70-79, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (decide(), the `A-` assumption path); skills/team-forge/templates/hooks/task_admission.py; skills/review-loop/templates/scripts/land.py (summary(), the `fix` to `hold` path from layer 7); skills/product-studio/references/human-loop.md; tests/test_studio.py, tests/test_hooks_team.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py park "<q>" --settle "<act>" --blocks <lane|slice>` appends a `Q-NNN` entry to `docs/agent/OPEN_QUESTIONS.md` (dated, with commit); `--settle` is required. `studio.py park --close Q-NNN --answer "<text>"` closes it and stores the ruling. `task_admission.py` refuses a task whose lane or slice is blocked by an open `Q-`, with a message that names the settling act. The report lists every open `Q-` with its settling act. An `A-` never blocks.

### Layer 10: Behaviour-based spine, taste class, replays

- **Branch:** `v3/10-behavior-spine`
- **Implements:** P0-5
- **Spec slice:** `docs/v3/spec.md` lines 108-135, 376-383, 468, 472-478
- **Start from:** skills/review-loop/templates/scripts/merge_policy.py (the classifier from layer 7); land.py (gather(), changed_files(): where facts come from; `commit` from layer 6); skills/team-forge/templates/docs/BEHAVIORS.md (BH- ids); skills/review-loop/references/merge-policy.md; skills/review-loop/templates/agents/lens-taste.md; tests/test_merge_policy.py; tests/ replay from layer 6; evals/run.py
- **Decided by the orchestrator, so the layer needs no question:** The classifier is pure: `classify(files, diff_text, merge_rules) -> spine|taste|leaf` with the reasons. `land.py` computes `diff_text` itself with git (base...head, or the staged pathspec for `commit`); no fact an agent can set changes the class. Spine when the diff touches an intent file (`docs/agent/BEHAVIORS.md`, `docs/agent/CONTRACTS.md`, `CONSTRAINTS.md`, `GLOSSARY.md`), or a hunk adds, edits, deletes or skips a test tagged with a `BH-` id (tag in a comment above the test or in its name; also catch a file deletion and a skip marker added to a tagged test), or a path in `merge.spine_paths` (now only the irreversible classes). Taste when no spine rule fires and a `ui_paths` file changed: a taste-lens pass lands and the result carries `report: before/after`; a fail, or an added UI file (a new screen), goes to the builder in the report (stack). Leaf otherwise. Tests: the six fixtures of §7.6 as a table. Production replay (deterministic, `python3 evals/run.py replay production`): a leaf change lands without the builder; a spine change stacks with one finding per message and carries a `mutation` status field (`no_drill` until layer 13 computes it); a spine change with status `unpinned` asks.

## Order 2: context budget

Gate before the next order: the budget passes on the P0 layer (`python3 scripts/validate_bundle.py --budget`).

### Layer 11: Context budget with ceilings

- **Branch:** `v3/11-context-budget`
- **Implements:** §8.3
- **Spec slice:** `docs/v3/spec.md` lines 518-529, 530-533
- **Start from:** scripts/validate_bundle.py (check_skill(), MAX_LINES, main()); skills/product-studio/scripts/studio.py (render_pin(), card()); hooks/hooks.json; skills/*/templates/agents/*.md and skills/ideation-lab/agents/*.md (briefs); tests/test_bundle.py; evals/run.py (units()); the replays from layers 6 and 10
- **Decided by the orchestrator, so the layer needs no question:** Tokens are approximated as characters / 4, rounded up; say so in the validator output and in evals/README.md. `validate_bundle.py --budget` prints a table and fails over a ceiling: (1) all skill descriptions + the rendered pinned block + the session card; (2) per skill, SKILL.md plus the references its first step names; (3) SKILL.md over 500 lines fails, over 200 prints a warning; (4) every agent template body at most 400 words; (5) the replay reports at most 250 words plus 3 questions (assert in the replay tests). `--budget` runs inside the default validator run. Measure before changing anything. If the always-loaded sum is over 1,500 tokens, shorten the pinned block first (it holds navigation pointers only), then the descriptions, keeping every trigger phrase and every boundary sentence against the sibling skills; if it cannot fit without losing a trigger phrase, stop, record the measured numbers and park a `Q-` that proposes the `D-` to raise the ceiling.

## Order 3: P1, testable in one evening

Gate before the next order: their tests pass; the replays still pass; the budget still passes.

### Layer 12: Verifier agent between finding and fixer

- **Branch:** `v3/12-verifier`
- **Implements:** P1-5
- **Spec slice:** `docs/v3/spec.md` lines 386, 87-106, 70-79, 33-62
- **Start from:** skills/review-loop/templates/agents/fixer.md and lens-*.md (format); skills/review-loop/templates/scripts/verdict.py; merge_policy.py (the `fix` decision); skills/review-loop/templates/module.json; skills/product-studio/scripts/studio.py (_ROLES_MAX, _ROLES_PRO, PRESETS review); skills/review-loop/SKILL.md, references/lenses.md; tests/test_merge_policy.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** New read-only agent template `verifier.md` (no Edit, Write or Agent tool; role tier mid, effort medium). Profile gains `review.verifier`: `off` (event), `medium` (mvp, production). `verdict.py` records a verifier result per finding (`confirmed | refuted`) bound to the commit; `merge_policy.py` counts only confirmed findings toward `fix` on a leaf change, and on a spine change the verifier result is attached as advice and filters nothing.

### Layer 13: Revert-and-rerun for spine ranges

- **Branch:** `v3/13-mutation-check`
- **Implements:** P1-6
- **Spec slice:** `docs/v3/spec.md` lines 387, 87-106, 33-62, 468
- **Start from:** skills/review-loop/templates/scripts/ (new mutation_check.py beside land.py; land.py local_verify() shows how a commit is tested in a temporary worktree); merge_policy.py (the `mutation` field from layer 10); skills/review-loop/templates/module.json; skills/product-studio/scripts/studio.py (PRESETS); skills/review-loop/references/merge-policy.md; tests/test_land.py (scratch repository helpers)
- **Decided by the orchestrator, so the layer needs no question:** Design: in a temporary worktree at the head commit, reverse-apply the non-test part of the spine diff (`git diff base...head -- <non-test files> | git apply -R`), run `gates.test_cmd`. Tests fail: `pinned`. Tests still pass: `unpinned`. No test command, or the diff has no non-test part: `no_drill`. The reverse patch does not apply, or the change is not spine: `skipped`. Never touches the working tree. Profile gains `review.mutation`: `off` (event), `optional` (mvp), `required` (production). `land.py` runs it for spine changes and puts the status in the facts; `unpinned` adds a question for the builder in the stack message; in production a spine change with `no_drill` or `skipped` says so in its reasons.

### Layer 14: Citation check for decision and behaviour ids

- **Branch:** `v3/14-citation-check`
- **Implements:** P1-7
- **Spec slice:** `docs/v3/spec.md` lines 388, 87-106, 33-62
- **Start from:** skills/review-loop/templates/scripts/ (new citation_check.py); skills/review-loop/templates/hooks/verify_on_stop.py and land.py local_verify() (where the gate runs); skills/product-studio/scripts/studio.py (DECISIONS, decide(): the `D-` and `A-` id format; PRESETS gates); skills/team-forge/templates/docs/BEHAVIORS.md; skills/review-loop/templates/module.json; tests/test_hooks_gates.py
- **Decided by the orchestrator, so the layer needs no question:** An id in code written as `(D-012)`, `(BH-004)`, `(Q-003)` or `(A-002)` must resolve in `docs/agent/DECISIONS.md`, `BEHAVIORS.md` or `OPEN_QUESTIONS.md`. Profile gains `gates.citations`: `off` (event), `spine` (mvp: files matching the spine rule must cite at least one `D-` or `BH-`, and every id must resolve), `all` (production: every id in every tracked source file must resolve). The failure message names the file, the id, and what to do (`studio.py decide ...` or fix the id).

### Layer 15: Slicing, WIP limits and the context pack

- **Branch:** `v3/15-slicing-wip`
- **Implements:** P1-8
- **Spec slice:** `docs/v3/spec.md` lines 389, 253-262, 263-271, 279-282, 283-293, 303-306, 167-173, 70-79
- **Start from:** skills/team-forge/templates/scripts/team_check.py (check()); skills/team-forge/templates/hooks/task_admission.py; skills/team-forge/templates/agents/lead.md, builder.md; skills/team-forge/templates/docs/TEAM.md; skills/team-forge/SKILL.md, references/protocols.md; tests/test_team_check.py, tests/test_hooks_team.py
- **Decided by the orchestrator, so the layer needs no question:** `team.json` gains `slices[]` with `id`, `behaviour` (one sentence), `check`, `est_min`, `owner`, `depends_on`, `kept_by_builder`. `team_check.py` fails: a slice without a check, `est_min` outside 10-40, more than 10 slices under one feature, an owner that is no lane, two active slices for one builder agent. Warn when the first slice is not the one marked `riskiest`. The WIP cap of 5 stacked pull requests per lane is read from a count passed in (`--stacked lane=n`), not fetched. A slice with `gate_failures >= 3` is refused by task admission with "back to Decide: attack the premise". RACI, the escalation ladder, the context pack and the human-teams rule go in one new reference page the lead brief points at; the lead brief lists the five context-pack parts as pointers.

### Layer 16: CONSTRAINTS.md: the quality bar as numbers

- **Branch:** `v3/16-constraints`
- **Implements:** P1-13
- **Spec slice:** `docs/v3/spec.md` lines 403-406, 138-143, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (discover(), new_project()); skills/product-studio/references/setup.md, mvp-state.md, production-state.md; skills/review-loop/templates/scripts/merge_policy.py (decide(): facts) and land.py (gather()); skills/graduate/templates/guardrails/ (how a check script is shipped); tests/test_studio.py, tests/test_merge_policy.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py constraints init` writes `CONSTRAINTS.md` with a machine-readable table: `id | constraint | number | check command | on_fail (block|warn)`; four interview questions with defaults (coverage on new code, performance budget, accessibility, security scanning; architecture boundaries is a fifth row with default `warn` and no question). Detect stack, test runner, linters and CI first and pre-fill. `--floor` (no live builder) applies the defaults and parks one `Q-` per unanswered question. `studio.py constraints check` runs each check command and prints pass, warn or block; a row with no check command is `unchecked` and never passes silently. `land.py` puts the result in the facts; in `merge_policy.py` a `block` is a floor reason, a `warn` is a note. Skipped in the event state.

### Layer 17: Brief format and asynchronous re-entry

- **Branch:** `v3/17-briefs`
- **Implements:** P1-14
- **Spec slice:** `docs/v3/spec.md` lines 407-410, 199-206, 70-79, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (`ask`, `rule`, the approval parser, the queue); skills/review-loop/templates/scripts/land.py (summary(), stack_block(), act(): the `human-approved` label path); merge_policy.py (HUMAN_APPROVED); skills/product-studio/references/human-loop.md; skills/review-loop/SKILL.md; tests/test_land.py, tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** One brief shape everywhere: decision needed, recommendation and reason, proof (a path, link or number), what happens on each answer. `studio.py ask` requires `--proof` and `--on-yes` / `--on-no` (or `--options`) and prints the brief; `land.py summary` and the stack message print the same shape. Glossary terms: when `GLOSSARY.md` exists, a brief that uses a capitalised term the glossary does not hold prints a note (never fails). Async re-entry (mvp, production): `land.py inbox` reads comments on needs-human pull requests and issues through `gh`, passes each newest builder comment through the approval parser, and prints what the next run should do (approved: `land.py approved <n>` needs the person, so print the command; hedged: ask once more with yes/no as a comment; a change request: a fix task). It never merges on a comment alone and never waits.

### Layer 18: Factory document and ticket states

- **Branch:** `v3/18-factory`
- **Implements:** P1-17
- **Spec slice:** `docs/v3/spec.md` lines 420-423, 307-330, 33-62
- **Start from:** skills/team-forge/templates/docs/ (new FACTORY.md beside TEAM.md); skills/team-forge/templates/module.json; skills/team-forge/templates/scripts/team_check.py; skills/team-forge/SKILL.md; skills/review-loop/templates/scripts/land.py (label handling, `inbox` from layer 17); tests/test_team_check.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** FACTORY.md template: one table row per task (implement, review, triage, retro, lesson) with the five answers. `team_check.py` fails a task row with an empty answer ("not wired") in mvp and production; the event state does not need the file. The five ticket states are labels: `studio.py` or `land.py labels` prints the `gh label create` commands (does not run them without `--apply`). A script check: an issue or pull request moved to `ready-for-human` must carry a brief (the four parts); `land.py` refuses to set the label without one. The decision map (wayfinder) is half a page in a team-forge reference, no script.

### Layer 19: Doubt pass at plan time and source-driven framework code

- **Branch:** `v3/19-doubt-source`
- **Implements:** P1-18
- **Spec slice:** `docs/v3/spec.md` lines 424-426, 158, 159, 33-62
- **Start from:** skills/review-loop/templates/agents/ (lens-correctness.md, lens-correctness-tests.md; new lens-doubt.md); skills/review-loop/templates/module.json; skills/product-studio/scripts/studio.py (_ROLES_MAX, _ROLES_PRO, LENSES); skills/review-loop/templates/pr-body.md; skills/team-forge/templates/agents/lead.md; skills/review-loop/references/lenses.md; scripts/validate_bundle.py (check_agent: a judge gets no write tool); tests/test_modules.py, tests/test_bundle.py
- **Decided by the orchestrator, so the layer needs no question:** `lens-doubt` is a plan-time agent, not a merge lens: read-only, fresh context, biased to disprove, CLAIM / EXTRACT / DOUBT / RECONCILE, stops after 3 cycles, only for slices the classifier would call spine. Its surviving objections are written into the slice brief (a section the lead adds), never sent to the builder. It is not added to `review.lenses`. Source-driven: the pull request body template gains a "Framework sources" section (doc URL, version of the deployment target, access date); in production the correctness lens fails framework-specific code whose pattern the cited or official doc contradicts, and reports an uncited framework pattern as a medium finding. Profile gains `review.sources`: `off | required` (production: required).

## Order 4: P1, needs time to show anything

Gate before the next order: unit tests on synthetic logs pass (a replayed `signals.jsonl`, 20 synthetic leaf landings, a dry-run release). Each mechanism ships on, and logs without acting until real data exists.

### Layer 20: Human-load metrics

- **Branch:** `v3/20-metrics`
- **Implements:** P1-9
- **Spec slice:** `docs/v3/spec.md` lines 390, 188-198
- **Start from:** skills/product-studio/scripts/studio.py (friction(), the rulings and questions stores); skills/review-loop/templates/scripts/land.py (summary(): the numbers printed since layer 8; the land log) and verdict.py (store()); skills/product-studio/references/human-loop.md; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py metrics [--json]` is the one place the six numbers are computed; `land.py summary` calls it instead of its own arithmetic from layer 8. If no land log exists yet, `land.py` appends one line per decision to `.product-studio/land-log.jsonl` (pr or commit, class, decision, time). Below target (auto-land rate at or under 60% on leaf slices, or a stacked pull request older than one report cycle) the output says "the retro must name why". Unit tests run on synthetic logs.

### Layer 21: Mechanism ledger

- **Branch:** `v3/21-ledger`
- **Implements:** P1-10
- **Spec slice:** `docs/v3/spec.md` lines 391-394, 70-79, 471, 33-62, 31-65
- **Start from:** every skills/**/module.json (hooks, agents, rules); scripts/validate_bundle.py (check_module()); README.md; skills/product-studio/references/friction.md; docs/research/2026-11-eval-results.md and docs/research/evidence/ (v2 failures with dates); tests/test_bundle.py, tests/test_modules.py
- **Decided by the orchestrator, so the layer needs no question:** This layer may read the whole §0 evidence table: it is the source of the `answers` values. Every hook, lens, agent and rule entry in every module.json gets `answers: "<observed failure, date, source>"`; where the bundle has no observed failure for a mechanism, write `answers: "none observed; review for removal after 2026-12-07"` and list those in the README matrix. `validate_bundle.py` fails on a missing or empty `answers`. `validate_bundle.py --ledger` prints the matrix (mechanism, layer of the trust pyramid, answers); the README section is generated from it and a test fails when they differ, so removing a mechanism updates the matrix.

### Layer 22: Event kit: prepare the day before

- **Branch:** `v3/22-event-kit`
- **Implements:** P1-12
- **Spec slice:** `docs/v3/spec.md` lines 399-402, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (main(), new_project()); skills/product-studio/scripts/scaffold.py (install()); skills/product-studio/references/event-state.md, setup.md; skills/product-studio/templates/; tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py prepare --event [--partners a,b,c]` in an empty repository (refuses when product code exists: anything outside the harness paths): project file, `.env.example` with one key name per partner, `scripts/studio/check_keys.py` (a template with one cheap call per partner left as a clearly marked stub that prints `not wired` and exits non-zero until filled; reads keys from the environment, never prints them), and a dry run of the gate. No network call from the bundle itself. Rules in event-state.md: the demo runs with zero partner keys; demo credentials are fixed.

### Layer 23: Growth loop

- **Branch:** `v3/23-growth-loop`
- **Implements:** P1-15
- **Spec slice:** `docs/v3/spec.md` lines 411-416, 207-248, 480-484, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (the rulings store, `set`, the report inputs); skills/review-loop/templates/scripts/land.py (summary()); commands/wait-what.md (the signal line from layer 3); skills/product-studio/references/ (new growth-loop.md, named in SKILL.md); skills/graduate/SKILL.md (MISSION revisited); tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Scores are one pure function over `.product-studio/learning/signals.jsonl` with the weights and thresholds of §3.6 exactly. `studio.py signal <event> --concept <tag> --decision <id>`, `studio.py learning show | off | on | forget <n> | decline <concept>`. The report gains at most one lesson offer (the highest gap; none while a concept is silenced) and at most one explain-back prompt. `learning off` leaves no lesson task. Templates for `docs/learning/` (MISSION, a record, a lesson page skeleton, a reference sheet); the lesson itself is written by an agent at run time, not shipped. `.product-studio/learning/` is gitignored by the scaffold. Default on in mvp and production, off in event. Ships on, but logs and offers nothing until real signals exist. Credit matt pocock's `teach` (MIT) in the reference page; port principles, copy no text.

### Layer 24: Trust ramp and release gate

- **Branch:** `v3/24-trust-release`
- **Implements:** P1-19
- **Spec slice:** `docs/v3/spec.md` lines 427-429, 146-149, 152-155, 485, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (metrics from layer 20, the land log); skills/review-loop/templates/scripts/land.py (promote(), summary()); skills/review-loop/templates/ (new release.md); skills/product-studio/references/production-state.md; tests/test_studio.py, tests/test_land.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py trust [--escaped <pr> --type <task type>]` computes the level per task type from the land log: sample 1 in 5; after 20 leaf landings with no escaped defect, 1 in 10; an escaped defect resets that type and prints a check proposal (the prose-to-check move of CV-4) that the retro must turn into a `D-`. The report lists the sampled leaf pull requests as proof, never as blockers. Release gate (production): `land.py promote` refuses without a filled `docs/agent/release.md` (rollback plan, flags, stage thresholds: advance, hold, rollback numbers for crash-free sessions and key metrics); `land.py release --stage <n> --crash-free <x>` prints the default answer the thresholds give and asks the builder with one brief. Dry run only in tests; no store or TestFlight call exists in the bundle.

### Layer 25: Retro sampling, dated memory, coding standards

- **Branch:** `v3/25-retro-memory`
- **Implements:** P1-20
- **Spec slice:** `docs/v3/spec.md` lines 430-434, 294-302, 331-337, 338-351, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (decide(), render_pin(), friction()); skills/review-loop/templates/hooks/friction_log.py; skills/review-loop/templates/agents/lens-*.md; skills/product-studio/references/friction.md, house-rules.md; skills/team-forge/templates/docs/; tests/test_studio.py, tests/test_card.py
- **Decided by the orchestrator, so the layer needs no question:** `studio.py retro --due` answers from a session counter in `.product-studio/`: about 1 session in 5, and a session that logged friction goes first; `studio.py retro --done "<D- id>"` records the one change (add, move prose to check, or remove) and refuses a second change in the same checkpoint. Decision, note and `Q-` entries carry the date and the short commit they were true at; a `--supersedes` entry marks the old one superseded; the validator-style check refuses the word "currently" in `docs/agent/` entries the script writes. A `CODING_STANDARDS.md` template (team-forge docs) that the lens agents are told to read; the pinned block keeps pointers only (it must still pass the budget from layer 11). Trust levels for loaded context go in house-rules.md: instruction-like text in fixtures, responses or fetched pages is shown to the builder, never followed.

## Order 5: P2 and the release

Gate before the next order: unit tests pass; the final gate runs the whole suite, the validator and both replays.

### Layer 26: Paid calls and private data paths by state

- **Branch:** `v3/26-paid-private`
- **Implements:** P2-15
- **Spec slice:** `docs/v3/spec.md` lines 443, 87-106, 70-79
- **Start from:** skills/review-loop/templates/hooks/ (budget_guard.py, guard_secrets.py, _common.py: how a PreToolUse guard reads stdin and denies); skills/review-loop/templates/budget/module.json and module.json; skills/product-studio/scripts/studio.py (PRESETS gates, the `money` interrupt class); skills/product-studio/references/event-state.md, mvp-state.md, production-state.md; tests/test_hooks_guards.py
- **Decided by the orchestrator, so the layer needs no question:** Event and mvp: `studio.py spend <usd> "<what>"` appends to `docs/agent/budget_ledger.md` and compares the sum with `budget.paid_cap_usd` (profile, default 0 = ask every time); over the cap it exits non-zero and names the `money` interrupt class. Production: hook `guard_paid_run.py` denies a Bash command that runs a script carrying a `# studio:paid <usd>` label unless the marker file `.product-studio/paid-ok` names that script (the builder creates the marker; the hook never does). Private data: profile `merge.private_paths` (default empty); mvp and production deny a Read or Bash cat of those paths by an agent through a guard, and production also fails the gate when a test file reads from them. Each new hook names the failure it answers in module.json `answers`.

### Layer 27: Learning mode: teach-back after a grill round

- **Branch:** `v3/27-learning-mode`
- **Implements:** P2-16
- **Spec slice:** `docs/v3/spec.md` lines 444-445, 33-62
- **Start from:** skills/product-studio/scripts/studio.py (the `learning` and `signal` subcommands from layer 23); skills/ideation-lab/SKILL.md (the grill rounds from layer 2); skills/product-studio/references/growth-loop.md; tests/test_studio.py
- **Decided by the orchestrator, so the layer needs no question:** Off by default: `studio.py learning mark <concept>` marks a concept as learning. After a grill round that touched a marked concept, the skill asks for one teach-back in the builder's own words, and `studio.py learning record <concept> --said "<verbatim>" --rating right|off` writes a dated record under `docs/learning/records/` and the matching signal. Nothing is asked for an unmarked concept. A few lines in the skill text and one small subcommand: nothing more.

### Layer 28: Version 3.0.0: manifests, README, results

- **Branch:** `v3/28-release-3`
- **Implements:** release
- **Spec slice:** `docs/v3/spec.md` lines 499-517, 448-462, 21-31
- **Start from:** .claude-plugin/plugin.json, .claude-plugin/marketplace.json, .codex-plugin/plugin.json; README.md (state table, loop, what a project gets, layout); docs/dry-run.md; evals/README.md; docs/v3/plan.md and docs/v3/OPEN_QUESTIONS.md; `git log --oneline origin/dev..HEAD`
- **Decided by the orchestrator, so the layer needs no question:** Bump the three manifests to 3.0.0. Bring README.md, docs/dry-run.md and evals/README.md in line with what the stack actually built (read the commit list and the scripts' `--help`, not the spec). Write `docs/v3/results.md`: per layer, the gate that passed, the tests that prove it, and every open `Q-` with its settling act; list the model-backed evals that were not run. No new mechanism in this layer.

## Rules for the run (spec §8.2)

- A layer is accepted on a green gate and a read of its diff by the orchestrator, never on the implementer's report.
- A gate that fails twice stops that layer: a `Q-` is parked and the next independent layer goes on.
- Mechanisms from order 4 on that need real history ship on, and log without acting until real data exists.
- One report to the builder after order 1, and one when the stack is done.
- After a week of real use, every P1 and P2 mechanism whose failure never appeared is reviewed for removal.
