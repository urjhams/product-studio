# Evals

What is tested about the skill set itself, and how to run it again.

Model-backed runs cost usage. Each command prints its cost ceiling before it starts, and nothing here runs on its own.

```sh
python3 evals/run.py units                  # unit tests, bundle validator with the context budget table, official plugin validator. No model call
python3 evals/run.py policy                 # the two merge decisions the replay names. No model call
python3 evals/run.py replay event           # trunk mode: 20 leaf slices, checkpoints, promotion, then a delegate grant. No model call
python3 evals/run.py replay prototype       # the same on the prototype state. No model call
python3 evals/run.py replay production      # pull requests: leaf, spine, taste and an unpinned spine change. No model call
python3 evals/run.py triggers               # 78 trigger cases, one run each
python3 evals/run.py triggers --skill ideation-lab --runs 3
python3 evals/pinned.py                     # graduate's former prompts in a pinned project, headless claude -p, 3 runs each
python3 evals/crowded.py --listing          # free: which descriptions a crowded skill listing drops (/context, no model call)
python3 evals/crowded.py                    # 4 plain-word requests in a crowded listing, 3 runs each, all at once
python3 evals/run.py flow setup             # first-time setup in an empty folder
python3 evals/run.py flow ideation-max      # Big Berlin Hack replay, from no idea to a lock, max plan profile
python3 evals/run.py flow ideation-pro      # the same on the pro plan profile
python3 evals/run.py flow team-forge-max    # from a lock to a checked team plan
python3 evals/run.py flow team-forge-pro    # the same on pro
python3 evals/run.py lenses --check         # the 13 planted changes apply and pass their own tests. No model call
python3 evals/run.py lenses                 # what the correctness, tests and security lenses catch: 10 planted bugs, 3 clean changes
python3 evals/run.py loop                   # one full loop in a scratch project: task, pull request, lenses, merge or stack
```

Every model-backed run above uses the evals' own Claude Code configuration folder, `.git/claude-eval-config` of this repository (`evals/isolated.py`, D-061), never the builder's: skill usage counts are read and written there. It signs in once, `CLAUDE_CONFIG_DIR=<that folder> claude auth login`; a run refuses to start before. `crowded.py` seeds the folder's usage counts with the profile D-054 measured, so that test can run again.

## What each part shows

| Part | Cases | It shows |
|---|---|---|
| `triggers/` | 8 that should trigger and 8 that should not, per skill; `graduate`, which only the builder starts, has the 8 that should not; `product-studio` has 16 that should (its own and the 8 that were `graduate`'s, which it answers by saying what to type) and 6 that should not | a skill loads on natural phrasing, and stays quiet on a sibling's request and on unrelated work. Near-misses are requests a sibling skill should take; those cases also check that the sibling fired |
| `pinned.py` | the 8 former `graduate` prompts | how often product-studio loads and the answer names `/product-studio:graduate` in a project `studio.py` set up and pinned. It is a headless `claude -p` run, because `claude plugin eval` does not load a workspace's `AGENTS.md`; read-only tools, results in `evals/results/pinned/`; no run starts after 2.5 USD (at most 4.1 with runs in flight) |
| `flows/setup` | 1 | the front door writes the project file from one message and records a declined pin |
| `flows/ideation-*` | 1 per plan profile | the replay of the hackathon this bundle was built from: a privacy-only offline idea fails the track gate and the visibility gate and is told to design a visible proxy; generators ran blind and before the critic; the critic added no idea; a lock, a live demo script and a completion bar exist; the generators' model follows the plan profile |
| `flows/team-forge-*` | 1 per plan profile | a lane plan with a spike before fan-out and a time allocation; on `pro`, no workflow, and the refusal is recorded as a decision |
| `run.py policy` | 2 | a pull request that touches CI configuration is stacked, and so is a UI pull request that fails the taste lens |
| `run.py replay production` | 1 | a leaf pull request lands without the builder; an agent's edit to a `BH-` test is spine and stacks, one message per finding, with the `mutation` status; a taste pass lands with `report: before/after`; revert-and-rerun runs for real: an `unpinned` spine change asks the builder in its stack message, and a schema change a test pins stacks as `pinned`; then seven kinds of change with no grant, under a production grant and after it ended (D-105) |
| `run.py replay event`, `replay prototype` | 2 | 20 leaf slices land with no pull request; one batch review per checkpoint; at most 3 questions and 250 words per report; the default branch is at each new checkpoint tag. `replay event` then turns a delegate grant on: a listed package, a new `BH-` test, a contract change and three branches landed at once reach the integration branch with no person; then a new screen is promoted, a failed one is fixed and promoted, a changed `lock.md` is reported and a test that only checks a function is there is sent back; then a grant for the integration branch alone runs three checkpoints while the default branch waits for one `promote`; a gate file change is still refused |
| `validate_bundle.py --budget` | 5 ceilings | the context budget (spec 8.3): always loaded at most 2,100 tokens, and frozen at 5,982 characters so it may not grow (D-059) (the listing lines of the skills the model may start, of the wait-what command and of the plugin's agent types, the longest pinned block, the session card); at most 6,000 tokens per skill before work, for product-studio in the build phase, and on a first run in a project, measured per state; SKILL.md at most 500 lines (a warning over 200); every agent brief at most 400 words, and a brief at or above 90% frozen at its word count (D-044, D-059). The sixth ceiling, a report of at most 250 words and 3 questions, is asserted by the replays. Tokens are real tokens: characters / the ratio of each kind of text (SKILL.md, reference, template, pin, card, listing) in `scripts/token_ratios.json`, rounded up. `python3 scripts/calibrate_tokens.py` measures the ratios again with the host's own count (`claude -p /context`, no model call) and rewrites the file (D-056). The validator also fails when `event-state.md`, `prototype-state.md`, their `-build.md` files or a file they name points at a `production-*` reference, and when a file that a skill's before-work sections name, or that a file a row counts names, is counted by no row of that skill and state and is not listed in `READ_LATER` (D-031) |
| `loop/` | 2 tasks | the whole loop with real hooks, real lens agents and real git merges: a clean task lands on the integration branch on its own, a CI change is stacked for a person, and the default branch does not move |
| `lenses.py` | 10 bugs, 3 clean changes | whether a lens agent, installed and briefed as in a production project, records a finding that names the planted bug, and stays quiet on a clean change. Every change passes its own tests. Graded from the recorded verdict, with no judge model: the file, words about the bug, medium severity or higher. At most 0.75 USD a run (D-081) |
| `tests/` (repository root) | every script and hook | stdin fixtures and expected exit codes for each hook; the merge policy as a table with one row per rule; the scaffold, the project file, the ideation checks |

## How the model-backed parts run

Trigger cases and flows go through the official `claude plugin eval` command. Each case runs in a fresh, isolated session with only this plugin loaded: no personal settings, no other plugins, no project configuration. Graders are deterministic: whether a tool was called, whether a file was created, a pattern over a file or over the session trace. No judge model is used.

- A flow's `fixture.sh` seeds the workspace. It runs only because the runner passes `--scaffold`.
- Flows are given `Bash`, `Write` and `Edit`, which run inside Claude Code's sandbox, confined to the run's workspace.
- No search or fetch tool is granted, so the replays also show what the skills do without one: they must say "not verified" and claim no tool.
- Project-level agents, hooks and settings do not load inside `claude plugin eval`, and its sandbox refuses writes to `.claude/`. So the lane-planning flows check the plan, the documents and the scripts, and that a refused write is reported and not worked around. The generated agents, hooks and settings are checked by `tests/test_modules.py`, and the lenses, the guards and the merge by `loop/`, in a real project folder.

`loop/run_loop.py` starts one headless session in a scratch project with the review loop installed. `loop/gh` is a local stand-in for the GitHub CLI: pull requests live in a JSON file, and a merge is a real git merge in a scratch bare repository. Nothing leaves the machine. The session runs in auto mode by default, which also shows whether the pre-approved landing command gets past the auto mode classifier.

## Reading a result

`evals/results/<name>/aggregate-result.json` and `report.html` hold each run. `python3 evals/run.py summary <name>` prints it again. One run of a case is noisy: confirm a change with `--runs 3` before trusting it.

The results of the runs made before version 2.0.0 was merged are in [docs/research/2026-11-eval-results.md](../docs/research/2026-11-eval-results.md).

No model-backed run (`triggers`, `flow`, `loop`) was made from the first change of version 3.0.0, which changed two skill descriptions, until `flow ideation-pro` on 3.4 (D-046). The `product-studio` trigger cases ran once on 3.4.0 (D-048), and `pinned.py` five times (D-049, D-050, `--near-miss` for D-051, and both modes for D-052). All 78 trigger cases ran on 3.5.0 (D-061). No loop has run since 3.0.0, and `lenses` ran once on 3.9.0 (D-087). [docs/v3/results.md](../docs/v3/results.md) lists what was not run and the command that would settle each.

## One thing to know in a worktree session

A Claude Code session isolated in a git worktree refuses a shell command that contains the word `eval`, because it cannot tell it from the shell builtin. Run the suite through `run.py`, as above.
