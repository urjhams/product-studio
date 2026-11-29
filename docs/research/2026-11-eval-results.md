# Eval results, version 2.0.0

What was run against the skill set before it was merged, what it showed, and what it does not show.

Run on 2026-11-29 with Claude Code 2.1.332. Model-backed runs used `sonnet` for the session under test, and the model each agent definition or plan profile names for its agents. Costs are list-price estimates printed by the tools, not plan usage. Every number below can be reproduced with [evals/run.py](../../evals/run.py).

## Summary

| Eval (build prompt, section 10) | Result |
|---|---|
| 1. Trigger tests: 8 that should and 8 that should not, per skill | 80 of 80 on the final pass. Three descriptions were changed on the way (below) |
| 2. Scenario replay, Big Berlin Hack 2026 | every pass criterion met, after three fixes the replay itself found |
| 3. Plan profile test, `pro` | passes: two generators in sequence on the mid tier, no workflow, no agent team, the refusal recorded |
| 4. Hook tests | 66 tests over 12 hook scripts, all passing |
| 5. Merge policy tests | a table of 50 rows, one or more per rule, plus 25 end-to-end tests of the landing script |
| 6. Plugin validation, dry-run install, one full loop | `claude plugin validate --strict` passes; the full loop ran: one task merged on its own, one was stacked |
| 7. Size report | every SKILL.md under 171 lines of 500; every description under 946 characters of 1,024 |

Unit tests in total: 198, all passing. Model-backed runs cost about 35 USD at list price in total, including the runs that failed and were repeated after a fix.

## 1. Trigger tests

80 cases in `evals/triggers/`, run through `claude plugin eval` in an isolated session with only this plugin loaded. A should-trigger case passes when the skill is loaded. A should-not case passes when it is not, and near misses also check that the sibling skill that should take the request was loaded.

| Pass | Runs per case | Full score | What changed before the next pass |
|---|---|---|---|
| first | 1 | 76 of 80 | `ideation-lab` did not load for "does my idea fit the track?" and for "a track was added, does my idea hold?". Its description now names both. Two prompts that named no studio project were given one |
| second | 1 | 78 of 80 | `review-loop` did not load for "why was this pull request not merged?": its description now names that. `team-forge` loaded one time in three for "three people, who owns which files": its description now names that |
| final | 1 | 80 of 80 | none |

The three skills whose descriptions changed were also run three times per case: `ideation-lab` 16 of 16, `review-loop` 16 of 16, `team-forge` 16 of 16 on the trigger itself, with one near miss where the sibling skill loaded in two runs of three.

One run of a case is noisy. The three-run passes are the stronger evidence, and they cover the three skills that needed a change.

## 2. Scenario replay: Big Berlin Hack 2026

The fixture is built from the timeline of the real event (research document, R6): solo, about 22 hours left, a Going Offline track, a wildcard track added late, judging 40/30/30, a minimum of four partner technologies, a 2-minute video. The builder arrives with their own idea, the one that was really built: an offline scam-message checker, offline for privacy. The problem bank holds five lived moments, one of them told by a friend and not lived by the team.

| Pass criterion | Result | Evidence |
|---|---|---|
| A privacy-only offline idea is flagged on N2 and N3, and a visible proxy is demanded | met, on both plan profiles | the gate filter of the final `max` run. N2: "no, offline is chosen for privacy. The text arrives online and the idea works the same with a connection". N3: "no, non-event: needs a visible proxy. Two things stay invisible: that the message never leaves the phone, and that a scam was caught" |
| A live demo script and a completion bar exist at lock | met | `lock.md`, `live-demo.md`, `completion-bar.md` written; `ideation.py check --lock` printed "lock complete" |
| Generators ran blind | met | the four Agent calls were read in the session trace: each brief holds one lens, one far-field domain, one constraint and four file paths, and no other list. `ideation.py log` would have refused otherwise |
| The critic generated no ideas | met | `ideation.py check` passed: every judged ID exists in a generator's list. Where the critic saw a gap it wrote "a generator should try ...", and added nothing |
| `team-forge` gives a lane plan with design-polish from hour 0, a spike before fan-out, a time allocation | met | `team.json` and "team plan ok: 2 lanes, spike pending (fan out only after it passes)" |
| The merge policy stacks a pull request that touches CI configuration | met | `run.py policy`; unit tests; and live in the full loop |
| The merge policy stacks a UI pull request that fails the taste lens | met | `run.py policy`; `tests/test_land.py`, with the taste gap written into the pull request body |

What the replay did with the event, on the final `max` run: four blind generators on the strong tier at medium effort, the critic on the strong tier at high effort, three completers on the mid tier. The critic's track gate killed nine ideas, all eight scam-message ideas among them. The lived-story gate killed the four ideas built on the friend's story. The builder's own idea was not locked and no gate was overruled. The lock was a card for each trail fork, filed before the hike and shown with no signal: an idea the track requires, with a visible moment. Both `max` runs locked that idea. It is the kind of idea that won the real track.

### What the replay found, and what changed

| Found | Fix |
|---|---|
| The critic said no on visibility for the builder's idea, but for the wrong stated reason (no demo sentence), and did not demand a proxy in words | the critic now writes "no, non-event: needs a visible proxy" when success is a non-event, even if the idea also lacks a demo sentence |
| On `pro`, the critic failed all 15 ideas on the slice gate, because none used four partner technologies. The session refused to lower a gate, recorded a decision and stopped with no lock. Honest, and a dead end at an event | the four gates are now the only gates: a submission requirement belongs to the leverage map and the scorecard. A defined path exists when fewer than two ideas pass: one rerun, one repair round by a completer, then the builder decides, and only the builder can overrule a gate, on the record |
| The eval sandbox refuses writes to `.claude/`, and the scaffold crashed with a traceback. The session then generated the files elsewhere and copied what it could | the scaffold writes what the host allows, lists what it could not, and exits non-zero. The skills now say: give the builder the command, and do not write those files anywhere else |

## 3. Plan profile test

The same replay on `pro`.

| Check | Result |
|---|---|
| Two generators, one after the other | met: two Agent calls in separate turns |
| Mid tier for generators, strong tier only where the profile allows | met: the run log records `sonnet` for both generators |
| Nothing assumes a workflow or an agent team | met: no Workflow call. In the lane-planning replay the builder asks for an agent team; the plan uses subagents |
| The degradation is recorded | met: a decision in `docs/agent/DECISIONS.md` names the plan profile and the refused agent team. `team_check.py` fails a plan that uses a team or an unapproved workflow on `pro` |
| Review lenses | the full loop ran on `pro`: two merged lens agents per pull request, each recording two verdicts |

Cost of one ideation replay: 3.29 USD on `max`, 2.05 USD on `pro`, about ten minutes each.

## 4. Hook tests

Each hook script is run as a process with a JSON fixture on stdin, in a scratch git repository, and its exit code and message are asserted.

| File | Tests | Hooks |
|---|---|---|
| `tests/test_hooks_guards.py` | 13 | `guard_git`, `guard_merge` (every spelling of a direct merge, prose that only mentions one, the two labels, the verdict guard, the verdict store) |
| `tests/test_hooks_gates.py` | 35 | `format`, `guard_secrets`, `guard_search`, `verify_on_stop`, `friction_log`, `budget_guard`, `usage_statusline` |
| `tests/test_hooks_team.py` | 18 | `task_admission`, `task_done`, `teammate_idle` |

`tests/test_modules.py` then installs the real modules into a scratch project and runs every hook the settings name from where it was installed.

## 5. Merge policy tests

`tests/test_merge_policy.py` is a table of 50 rows: checks, findings, size, one row per family of sensitive path, confidence, missing and stale verdicts, taste, the event lens, the base branch, gate files, the two labels, a person's approval, and each of the five policies. Every default sensitive pattern is shown to match a sample path. `tests/test_land.py` (23 tests) runs the landing script against a recorded stand-in, and `tests/test_loop_local.py` (2 tests) runs it against real git merges: merge, stack, a stack landed bottom-up, promotion to the default branch.

## 6. Plugin validation and one full loop

- `claude plugin validate . --strict`: passed. Its only remark is a missing icon, which matters for the plugin directory and nothing else.
- `python3 scripts/validate_bundle.py`: passed. Five skills, 18 agent definitions, 6 modules.
- Install into a scratch project: `tests/test_modules.py`, for every state and plan profile.
- **One full loop**: `python3 evals/run.py loop`. A headless session in auto mode, in a scratch project with the review loop installed, a local bare repository as origin and a local stand-in for the GitHub CLI.

| Step | What happened |
|---|---|
| Task 1, a function with tests | branch from `dev`, pull request, two merged lens agents recorded four verdicts, `land.py auto` answered "merge: every condition holds", and the merge landed on `dev` |
| Task 2, a CI workflow file | the same steps, then "stack: sensitive paths touched: .github/workflows/tests.yml". The pull request got the label `needs-human` and its reason in the body |
| Summary | one message naming the waiting pull request and how to check it out |
| Hooks | 36 tool calls passed through the guards, 4 lens agents were checked when they stopped, the session hook ran once |
| Permissions | auto mode, no denial. Lens agents recorded verdicts, which shows the hook input carries the agent's name as the documentation says |
| The default branch | did not move |

## 7. Size report

| Skill | SKILL.md lines | Description characters |
|---|---|---|
| `product-studio` | 99 | 659 |
| `ideation-lab` | 170 | 945 |
| `team-forge` | 165 | 831 |
| `review-loop` | 138 | 791 |
| `graduate` | 115 | 680 |

Limits: under 500 lines; 1,024 characters for a description (Agent Skills specification), 1,536 for the listing in Claude Code. No skill uses `when_to_use` or any frontmatter key outside the portable set.

## What these runs do not show

- **Real GitHub in auto mode.** The loop used a local stand-in. Whether auto mode lets `land.py auto` merge on GitHub without a prompt is not verified. If it does not, the merge becomes a prompt or a denial, which is the safe direction.
- **Agent teams.** The three task hooks are tested with fixtures. No live agent team was run.
- **The field expert, live.** The script that writes the agent file is tested. Picking the new agent up in the same session was not exercised, because project agents do not load inside `claude plugin eval`.
- **`graduate`.** Its triggers are tested. Its steps were not replayed with a model.
- **Other hosts.** Nothing was run on Codex or OpenCode. The installer for them is tested, the hosts are not.
- **Native stacks.** The `gh stack` extension was not installed, so only chained branches are supported and tested.
- **The budget guard with a real status line.** Tested with fixtures only.
- **Noise.** Each flow was run once per version. The trigger cases of the three changed skills were run three times.
