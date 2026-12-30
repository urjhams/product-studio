# Product Studio

Five skills that take one builder from "I have a hackathon or an MVP to build" to a product that demos itself, on a codebase that was reviewed and merged, with as little waiting on the builder as possible.

It was built from one lost hackathon. The product worked and was measured carefully, and it still did not win: the track fit was weak, the value was invisible, nothing was borrowed, and the demo story got two hours at the end. Version 2 turns those lessons into steps a script can check. Version 3 (3.0.0, now 3.13.0) adds a project state for a prototype, trunk mode for fast states, a spine and leaf split so the builder rules only on what matters, isolation rules, and a run trace. [docs/v3/results.md](docs/v3/results.md) says what each layer was tested on and what was not verified.

## The path

| Skill | Use it when | It ends with |
|---|---|---|
| `product-studio` | starting, resuming, or asking what comes next | the project file and a pinned block in `AGENTS.md` |
| `ideation-lab` | there is no locked idea yet | `lock.md`, a live demo script, a completion bar, a spike |
| `team-forge` | an idea is locked and the work must be split | `TEAM.md`, contracts, agent roles, hooks |
| `review-loop` | a task must be built, reviewed and landed | a merged pull request, or a stack that waits for you |
| `graduate`, which only you start | the event or the MVP is over | a verdict, ADRs, a stack evaluation, a two-week plan |

Each skill runs alone and ends with a handoff document the next one reads. Nothing forces the whole path.

What is different from "ask an agent to brainstorm and build":

- **Ideas come from blind generators and a separate critic.** Each generator works through one lens and never sees the others' lists. The critic applies four hard gates and adds no idea. A script checks both.
- **A field expert on demand.** Name the field, and the skill writes an agent with that profession's working life to research it and give a sourced verdict.
- **The demo is the spec.** The lock is a live demo script and a completion bar for one hero flow. Slides are not the pitch.
- **Your taste is a checkable bar.** A taste board of yes or no statements that a review lens holds every UI change against.
- **The merge is decided by a script.** What passes every condition lands on the integration branch. What does not is stacked, labelled `needs-human`, and summarised once. The default branch moves only when you approve, and a delegate grant with `--scope release` is that approval ([Delegate mode](#delegate-mode-event-and-prototype)).
- **Usage is a budget.** A plan profile caps how many agents run at once and which model tier each role gets. Nothing assumes the large plan.

## Install

### Claude Code

```sh
claude plugin marketplace add urjhams/product-studio
claude plugin install product-studio@urjhams
claude plugin install ponytail@urjhams         # recommended for coding: the least code that works
```

The skills are then `/product-studio:product-studio`, `/product-studio:ideation-lab`, `/product-studio:team-forge`, `/product-studio:review-loop` and `/product-studio:graduate`. All but `graduate` also load on their own when a request matches. You start `graduate` by typing `/product-studio:graduate`: it carries `disable-model-invocation: true`, so Claude Code neither keeps its description in context nor starts it, and another host ignores the key. When an audit round is due after a state change, `product-studio` runs it from `skills/graduate/references/audit-round.md`. Update with `claude plugin update product-studio@urjhams`.

Verified against Claude Code 2.1.332. Needs Python 3.9 or later, `git` and, for pull requests, the GitHub CLI. `land.py` needs macOS or Linux (it locks with `fcntl`).

### Codex, OpenCode and other hosts

```sh
git clone https://github.com/urjhams/product-studio
python3 product-studio/scripts/install.py --target agents     # ~/.agents/skills, read by Codex and OpenCode
```

Other targets: `opencode`, `claude-code` (skills without the plugin), and `project` with `--destination <repo>/.agents/skills`. The five skills are installed side by side because they reach each other through `../<skill>/`.

On these hosts the scripts still decide and still refuse. Hooks, dynamic workflows and plugin agents are Claude Code only, so the rules they hold become advice. [host-capabilities.md](skills/product-studio/references/host-capabilities.md) lists every rule with what holds it on each host.

## First use in a project

Say what you are building, or run `/product-studio:product-studio`. It asks five things once, in one batch:

1. **State**: `event` (a deadline with judges) or `prototype` (a quick proof of concept to validate with real users; people also call it an MVP, and `mvp` still works as a name).
2. **Plan profile**: `max` or `pro`. Your last answer on this machine is the default; with none stored you pick, nothing is guessed. `studio.py set plan=pro|max` switches it when you change account.
3. **Search tool** for this project: the built-in search, or a search server you already have. The built-in tool is always the fallback.
4. **Design tool**: one that works in the session, or none.
5. **Pin**: about 16 lines in `AGENTS.md` so every later session knows the state, the budget, the taste bar and the rules (and the search and design tools, when you chose your own).

Then it writes `.product-studio/project.json` and the pin if you said yes; which skill to use comes from the skill descriptions, and `/product-studio:graduate` is yours to type. There is no switch to remember: `studio.py pin --remove` takes the block out.

To try the whole path on a toy idea in 15 minutes, follow [docs/dry-run.md](docs/dry-run.md).

## Project state

The state says how much rigor a project carries. It is set before any brainstorming and can change later. A change makes one audit round due.

| | `event` | `prototype` | `production` |
|---|---|---|---|
| For | a hackathon, a deadline with judges | a proof of concept that answers one validation question with real users | a product that will be maintained |
| Done question | did the demo land? | the validation question and its kill metric | release health and user metrics |
| Timebox | the event deadline | 14 days | none |
| Integration | trunk: a leaf slice lands on the integration branch after the free gate, no pull request | trunk | a pull request per slice |
| Pull request for | a spine change or a sensitive path only | a spine change or a sensitive path only | every slice |
| Review | at each checkpoint, every 3 hours: one batch review of the range since the last `checkpoint-N` tag | at each checkpoint, daily | per pull request |
| Merge policy | `trunk_gate` | `trunk_gate` | `stack_on_doubt` with spine (replaces `ask`) |
| Revert-and-rerun (`review.mutation`): the tests run with a spine change reverted, to prove one pins it | off | off | `required`: `pinned`, `unpinned` (asks you), `no_drill` or `skipped`; a new function is also stubbed to throw |
| Citation check (`gates.citations`): an id such as `(D-012)` or `(BH-004)` in a tracked file must be in the registers | off (decisions are still logged) | off | `all`: an unresolved id fails the gate and names the file and id |
| Doubt pass (`review.doubt`): a fresh read-only agent tries to disprove a spine slice's plan before it is built | off | off | `spine`: surviving objections go into the slice brief, not to the builder |
| Framework sources (`review.sources`): framework code is checked against a cited official doc | off | off | `required`: a contradicted pattern fails the correctness lens, an uncited one is a medium finding |
| UI proof (`review.ui_proof`): a screenshot or recording under `docs/agent/proof/<BH-id>/` for a UI flow, judged by the taste lens | off | `hero`: only behaviors marked hero in BEHAVIORS.md | `on`: a taste change with no proof is a doubt, "no UI proof for BH-012", and never lands alone |
| Leaf doubt (a lens finding on a change no spine path touches) | a fix slice for the next slice | a fix slice for the next slice | the fixer; no person |
| Spine change (an intent file such as `BEHAVIORS.md` or `CONTRACTS.md`, a `BH-` tagged test, or an irreversible class: a schema, a migration, auth, payments) | a pull request you rule on at the checkpoint | a pull request you rule on at the checkpoint | stacked, one finding per message, plus the revert-and-rerun status; a dependency manifest (a new package) is spine too |
| Taste change (UI, no spine) | lands; the taste lens judges it at the checkpoint; under a delegate grant a new screen without its high-confidence pass is never promoted by the checkpoint, and is named in the question to you | lands; the taste lens judges it at the checkpoint; under a delegate grant as in `event` | lands when the taste lens passes, before and after shown in the report; a fail or a new screen waits for you |
| Review lenses | demo impact, correctness, security; taste on UI | correctness, security; taste on UI | correctness, tests, security, scope, taste (five; demo impact is event only) |
| Smoke test (`gates.smoke_cmd`) | the demo path | the hero flow | none by default |
| Promotion to the default branch | when you approve, asked at every checkpoint and before submitting; by the checkpoint under a delegate grant with `--scope release` | when you approve, asked at every checkpoint, so testers install from it; by the checkpoint under a delegate grant with `--scope release` | when you approve |
| Lint ratchet and hazard bans | off | off | on |
| Isolation | secret deny rules; the Bash sandbox on, with the partner domains of the track brief in its allowlist; it warns and continues when it cannot start | secret deny rules; the Bash sandbox on and a network allowlist, required once real user data is collected | secret deny rules; the Bash sandbox and a network allowlist required, and the scaffold stops when it cannot start |
| Paid calls (`studio.py spend`, `profile.budget.paid_cap_usd`) | allowed up to the cap, each in `budget_ledger.md`; cap 0 asks every time | same as an event | the same, and `guard_paid_run` denies a script labelled `# studio:paid` without the builder's marker |
| Private data paths (`profile.merge.private_paths`) | a rule in prose | a rule; the guard once real user data is collected | the guard always, and a test that reads them fails the gate |
| Licences (`studio.py licences`) | silent, recorded in `docs/ATTRIBUTION.md` | flagged | `NC`, `research-only` or unwaived `copyleft` blocks `graduate` |
| Constraints (`CONSTRAINTS.md`, checked by `studio.py constraints check`) | none | the defaults, no question | four questions at setup; a `block` row stops the merge, a `warn` is a note; a row with a number must have a check command, or the merge is stopped; a row left `not set` says why; `not set` on a `block` row stops `promote` and `release`, `none` does not |
| Retro (`profile.retro`): `studio.py retro --due` | one, at `graduate` | one, at `graduate` | about 1 session in 5, friction first; one change per checkpoint |
| Growth loop (`learning`): one lesson offer and one explain-back per report at most, from the builder's own questions | off | on | on |
| CI | not required | not required | required |
| Pitch | live demo, no slides; a video only if required | live walk-through, no video | none |
| Exit | `graduate` | `graduate` with the validation evidence: Continue, Measure first, Redirect, Cut or Stop | none |

An event does not carry production machinery. Light gates stay on in every state, because agents run them: they cost tokens, not your time.

## Plan profile

| | `max` | `pro` |
|---|---|---|
| Agents at once | 4 | 2 |
| Idea generators | 4 lenses, in parallel | 2 lenses, one after the other |
| Review lenses | one agent per lens, in parallel; security and scope merged | two merged agents, one after the other |
| Strong model | generators, critic, lead, taste lens | critic and taste lens only |
| Stop fanning out at | 80% of the usage window | 60% |

Every agent definition names a model and an effort. The tier is chosen before the brief is written: small for lookups, mid for building and review, strong only where judgment decides the result.

## The loop

```text
task branch -> local gates (format, secrets, build and tests)
            -> pull request into the integration branch
            -> review lenses, each in a fresh context, each recording a verdict for the exact commit
            -> fixer, then the lenses that failed, on the fix alone: 2 rounds in production, 1 at an event or in a prototype, at most 3
            -> scripts/studio/land.py auto <pr>
                 merge   every condition holds
                 stack   a doubt: needs-human, the body says why and how to run it, next task
                 hold    the policy does not merge on its own
                 fix     a leaf with only a lens finding goes back to the fixer (production)
            -> scripts/studio/mutation_check.py     production, or a delegate grant: revert the change and stub each new function, to show a test pins it
            -> scripts/studio/land.py summary     one message for you
            -> scripts/studio/land.py promote     integration branch into the default branch, when you approve
```

In trunk mode (`event` and `prototype`) a leaf slice skips the pull request:

```text
integration branch -> scripts/studio/land.py commit -m <message> -- <paths>
                        the free gate: format, secrets, build, tests, smoke test; a sensitive or spine path is refused
                        and goes through the pull request loop above
                   -&gt; scripts/studio/land.py land <branch>
                        the same for a branch built in its own worktree: merged and gated in a temporary worktree,
                        one branch at a time
                   -> scripts/studio/land.py checkpoint
                        one batch review of the range since the last checkpoint-N tag, findings become fix
                        slices, smoke test, tag checkpoint-N+1, one report with at most 3 questions; the first asks
                        you to promote the tag
                   -> scripts/studio/land.py promote     the default branch to the last checkpoint tag; its
                        permission prompt is your approval
```

Other `land.py` commands: `inbox` reads your comments on waiting pull requests and prints what the next run does (it never merges on a comment), `labels` prints the five ticket-state labels, `ready-for-human` labels a pull request only when its body is a brief, and `release --stage <n> --crash-free <percent>` prints the answer `docs/agent/release.md` gives for that stage (production; `promote` refuses until that file is filled).

An automatic merge needs all of these: green checks (or tests that passed on the exact commit), every lens passed, no open finding of medium severity or higher, a diff under the size limit, no sensitive path and no spine change, no weakened check (a skipped or deleted test, a suppression comment, a stub, an empty catch), two lenses with high confidence, the taste lens on a UI change, and the integration branch as base.

**Rounds end** (3.13.0, D-105). Round 1 is every lens on the whole diff; `land.py lenses <pr>` prints what a later round runs. After round 1 a new finding blocks only when it comes with steps, a second lens agent saw it, and it is high or lies in what the fix changed. The rest become fix slices with their reason, and every report counts the open ones. At an event and in a prototype the pull request lands after one fixer round when nothing high is left and `profile.gates.smoke_cmd` passes on that commit; without a smoke test it is held. A change with more product lines than the size limit is split before the first lens.

**Slow browser and simulator tests run once per commit.** Name them in an area of `profile.testing.areas`: `"slow": {"files": ["web/e2e/**"], "cmd": "npx playwright test {file}"}`. `land.py verify` stores the result of each file and every agent reads it. A round runs the files of the areas it touched; `land.py verify --all` runs the rest before the merge. A stored failure is never a pass.

**Invariants have a test.** Each one in `CONTRACTS.md` has an `INV-` id, the name of its test and one planted bug that the test must catch. `team_check.py --invariants` names what is missing: a warning at an event and in a prototype, a failure in production.

Never, in any state: a force push to a shared branch, work on the default branch, a merge with a failing check, a merge of anything labelled `needs-human` without you, a verdict recorded by the session that wrote the code, or a hook edited to get a merge through.

## Delegate mode

You approve one bounded grant, then leave. By default it covers the integration branch only: work lands and checkpoints run while you are away, and the default branch waits for you.

```sh
scripts/studio/studio.py delegate on --until 2027-01-10T18:00+01:00 --paid-cap 20 --packages zod,date-fns --domains api.example.com
scripts/studio/studio.py preflight      # fails until everything only you can do is done
scripts/studio/studio.py delegate off
```

- **The grant** is one commit of `project.json` and a `D-` entry, pushed to the integration branch: run it there, on a clean tree that matches origin. Running it is your approval: `delegate on` asks you to type `delegate`, so run it in your own terminal. It is read from the integration branch on origin, never from the checkout, and reads as off after `--until`. The four options above are required; an empty list is `""`. `--domains` records what `preflight` checks; it does not open the sandbox (`profile.isolation.allowed_domains` does).
- **The scope:** `--scope integration` (the default) never moves the default branch. Each checkpoint reviews what landed since the last one, tags it and asks "Promote checkpoint-N?", and the run goes on without an answer. The question names what every checkpoint since your last promotion left open: high findings, uncleared screens, and a failed proof until a later checkpoint passes it. A finding that the same lens later confirms as fixed no longer advises "no"; it is named as confirmed fixed. You promote with `scripts/studio/land.py promote`, which then runs `profile.gates.live_cmd`; when that fails it says how to go back and moves nothing. **At an event, judges see the old version until you do.** `--scope release` lets the checkpoint promote by itself, as below.
- **What it clears** (the table is in [merge-policy.md](skills/review-loop/references/merge-policy.md), "The delegate grant"): an npm dependency change (other ecosystems stay held), `CONTRACTS.md` and `BEHAVIORS.md` with a passing correctness lens and a cited `D-` entry, a new `BH-` test, an edited one with a passing tests lens and no code beside it, a schema file with no real user data. The paid cap replaces `budget.paid_cap_usd`.
- **What it never clears:** `scripts/studio/**`, `.claude/**`, `.product-studio/**` (your taste board and `reference/` design are in it), `.github/**`, `lock.md`, `CONSTRAINTS.md`, agent instruction files, `team.json`, auth, payment and secret paths. A change to one of them is held though nothing else doubts it; in the completion bar only a row's Status and Evidence cells are the run's to change. A failing check never merges, and no `needs-human` label is removed.
- **In production** (3.13.0) a grant is off until you give one, ends after 14 days at most, and covers the integration branch only: `--scope release` is refused. It clears only what can be taken back: `CONTRACTS.md` and `BEHAVIORS.md`, an added `BH-` test and npm packages, each under the conditions above. Migrations, stored data, schemas, permissions, an edited or deleted `BH-` test and a new screen wait for you as before. A grant ends with the state it was given in, so production starts without one. It needs no run prompt: `land.py auto <pr>` reads it.
- **What this cannot stop:** an agent that uses your GitHub login. GitHub sees one person, so with that login an agent can approve, label or merge as you, or push a grant. The hooks and permission rules stop the commands they know, not every way to reach GitHub. Real control is an identity of its own for the agent (a machine user or a GitHub App with no right to approve), and a rule on `dev` and `main` that asks for your review of the paths a grant never clears (CODEOWNERS with "Require review from Code Owners"). The bundle does not set this up.
- **Nothing it clears is silent:** the promotion question (in production, the promotion pull request) lists every change a grant cleared, one line each. A changed contract is told at once with its old and new lines, the lanes that build on it and the commands that take it back; the next work in those lanes starts from the new contract or does not land.
- **An agent may ask, not give:** `studio.py delegate request --until <date> --why "..."` opens a pull request that changes only the grant and always waits for you. An agent may run `delegate off` at any time, and `studio.py trust --escaped` ends the grant too.
- **New screens** (event and prototype) are cleared with no person when the taste lens passes them with high confidence against your taste board and the reference design in `.product-studio/reference/`, both on the integration branch. A taste finding goes to the fixer or becomes a fix slice.
- **Tests prove themselves** while the grant is live: the `tests` lens counts, product code lands only when a test fails with it reverted and also fails with each new function stubbed to throw (Python, JS, TS and Swift), one run for each, and a checkpoint runs the suite twice and the planted bugs of `docs/agent/mutants.json`.
- **A changed `lock.md`** is printed at the next checkpoint with its old and new lines. The run goes on; only you edit the lock.
- **Promotion** (`--scope release` only): `land.py checkpoint` promotes by itself when the smoke test is set and passes, no finding is high or critical, every new screen is cleared, the suite passes twice in a row and every planted bug is caught. Then it runs `profile.gates.live_cmd` against the public address; on a failure it restores the previous version, and after two failures in a row it stops promoting until you run `delegate on` again.
- **The run:** `preflight` checks `gh`, the branches, the grant, the names in `env.example`, a test browser for a web project, the domains, the packages, the paid cap, `smoke_cmd`, that the integration mode is `trunk`, that `test_cmd` is set and the fast loop passes in a fresh worktree of the integration branch (name what such a worktree needs in `profile.gates.setup_cmd`: empty means `npm ci`, so pnpm, yarn or a Python `.venv` need it), and, for a project with interface files, a filled taste board on the integration branch. It also checks the session: Claude Code 2.1.284 or newer, automatic continue at a usage limit not turned off, and no step of a slice that the starting permission mode or a deny or ask rule would stop. That last one reads your settings files and runs nothing, so it does not see hooks, auto mode's classifier, server policy or a command an agent words differently. On success it prints how to start the session, then two things to paste: a run prompt and a `/goal` condition that ends with the grant. You type them yourself.
- **The lead:** `profile.lead` holds its model (`fable`, or `opus`), its effort (`medium`) and Ultracode (on). The printed start is `claude --model fable --effort medium`, then `/effort ultracode`; for the plan and the contract pull request type `/effort high`. The prompt asks for one workflow per lane or per check, not one for the run.
- **Several days:** Claude Code waits for a usage limit to reset and goes on by itself, so the bundle builds no wait. It does this in an interactive session on a claude.ai subscription, at most three times in a row and never for a reset more than 24 hours away: keep the computer awake, and write any line if automatic continue has stopped.

Three parts of the run are text in that prompt, held by nothing: the attempts at a failing gate, the stranger agent that walks the demo (after each checkpoint, or after each promotion with `--scope release`), and the default an agent takes on a question.

## What a project gets

```text
.product-studio/project.json    state, compiled profile, budget, tools (written by one script)
.product-studio/ideation/       track brief, idea lists, gate filter, lock, live demo, completion bar
.product-studio/team.json       lanes, owned paths, the spike, the time allocation
AGENTS.md                       the pinned block
docs/agent/                     TEAM, CONTRACTS, BEHAVIORS, DECISIONS, handoff notes
.claude/agents/                 researcher, lenses, fixer, experts
.claude/hooks/studio/           the guards and gates
.claude/settings.json           hooks, and narrow permission rules
scripts/studio/                 studio.py, land.py, merge_policy.py, verdict.py, team_check.py, mutation_check.py, planted_bugs.py; in production also citation_check.py
.product-studio/runs.jsonl      the run trace, one line per run (git-ignored)
CONSTRAINTS.md, GLOSSARY.md     the quality bar as numbers; the terms, created at the first term (prototype and production)
docs/agent/                     also FACTORY.md, CODING_STANDARDS.md, release.md (production), notes, proof, budget_ledger.md
```

Every generated file is recorded with a checksum. The scaffold never overwrites a file it did not write, and an uninstall removes only what is unchanged.

## Mechanism ledger

A rule lives in the cheapest layer that can hold it. Every hook, agent, lint rule and settings rule in a `module.json` carries `answers`, written `<failure>; <date>; <source>`, and a `kind`. `answers` starts with "seen in a project:" (a real product project, with its date), "seen in the bundle:" (its own runs, evals and reviews) or "seen elsewhere:" (an outside source), or is "none observed; review for removal after 2027-02-07". A `safety` mechanism names a threat with a source and never says "none observed": lack of observation does not remove it. A `convenience` mechanism with no observed use is reviewed for removal at the review date. `validate_bundle.py` fails on a missing or malformed one. This table is generated by `python3 scripts/validate_bundle.py --ledger`; a test fails when it differs.

<!-- ledger:start -->
| Mechanism | Kind | Layer of the trust pyramid | Answers |
|---|---|---|---|
| lint swiftlint.standard.yml (guardrails-swift) | convenience | lint rule | seen elsewhere: a mechanical violation gets a deterministic check, not a prose rule; 2026-11-30; spec section 0 (matt retro) |
| lint swiftlint.ratchet (guardrails-swift) | convenience | lint rule | seen elsewhere: a mechanical violation gets a deterministic check, and debt may fall but never rise; 2026-11-30; spec section 0 (matt retro) |
| hook guard_git.py (review-loop) | safety | hook (deterministic check) | seen in the bundle: a shared branch could be fast-forwarded locally and pushed plainly, and a path-qualified git walked past the guard; 2026-11-29; docs/research/2026-11-eval-results.md section 8 |
| hook guard_merge.py (review-loop) | safety | hook (deterministic check) | seen in the bundle: auto mode refused to merge an unapproved pull request, and gh api could apply the approval label or create a merge; 2026-11-29; friction.md and docs/research/2026-11-eval-results.md section 8 |
| hook guard_secrets.py (review-loop) | safety | hook (deterministic check) | seen in the bundle: the independent review of P0 read .env and ~/.ssh past this hook eight ways; 2026-11-30; commit 035ef54 (independent review of P0) F6, Q-015 |
| hook guard_paid_run.py (review-loop) | safety | hook (deterministic check) | seen elsewhere: an agent can start a paid API run without the builder knowing the cost, so each paid script is labelled and denied without a marker; 2026-11-30; spec P2-15, CV-7 |
| hook guard_private_paths.py (review-loop) | safety | hook (deterministic check) | seen elsewhere: real user data in a prototype or a product must stay out of the model's reach, and the rule was prose only; 2026-11-30; spec P2-15 |
| hook friction_log.py (review-loop) | convenience | hook (deterministic check) | seen in the bundle: the same block was hit again and again in real sessions (a chained command refused, an empty output trusted); 2026-11; friction.md, Blocks already known |
| agent lens-correctness.md (review-loop) | convenience | agent (model review) | seen in the bundle: nine pull requests reviewed by lenses, none would have merged on its own; ten real defects found, among them a settings file that did not parse being overwritten; 2026-11-29; docs/research/2026-11-eval-results.md |
| agent lens-tests.md (review-loop) | convenience | agent (model review) | seen in the bundle: the tests lens failed pull requests #9, #11 and #14; 2026-11-29; docs/research/2026-11-eval-results.md section 8 |
| agent lens-security.md (review-loop) | safety | agent (model review) | seen in a project: a deployed server had a gap this lens checks (authorization), and no lens ran because the bundle was not used during the build; 2026-12-07; a graduate run on a builder's project. Also seen in the bundle: the security lens ran real bypasses (gh api writes, push spellings, a verdict store reached through a variable) that the author missed; 2026-11-29; docs/research/2026-11-eval-results.md section 8 |
| agent lens-taste.md (review-loop) | convenience | agent (model review) | seen in a project: the lost hackathon (Big Berlin Hack 2026, Hold On) had a product whose value was invisible and whose track fit was weak, and nothing judged the screens; 2026-11-29; README.md, first paragraph, and docs/research/2026-11-skillset-research.md R6 |
| agent lens-demo-impact.md (review-loop) | convenience | agent (model review) | seen in a project: the lost hackathon (Big Berlin Hack 2026, Hold On) gave the demo story two hours at the end; 2026-11-29; README.md, first paragraph, and docs/research/2026-11-skillset-research.md R6 |
| agent lens-correctness-tests.md (review-loop) | convenience | agent (model review) | seen in the bundle: five of nine pull requests failed a lens finding in the stack review (#9, #10, #11, #14, #16); 2026-11-29; docs/research/2026-11-eval-results.md section 8 |
| agent lens-security-scope.md (review-loop) | safety | agent (model review) | seen in a project: a deployed server had a gap this lens checks (authorization), and no lens ran because the bundle was not used during the build; 2026-12-07; a graduate run on a builder's project. Also seen in the bundle: five of nine pull requests failed a lens finding in the stack review (#9, #10, #11, #14, #16); 2026-11-29; docs/research/2026-11-eval-results.md section 8 |
| agent lens-doubt.md (review-loop) | safety | agent (model review) | seen elsewhere: a change git revert cannot undo (a schema, a migration, auth, payments, a public API) is built on its author's reasoning alone and nobody tried to break it; 2026-11-30; addy doubt-driven-development (spec P1-18) |
| agent fixer.md (review-loop) | convenience | agent (model review) | seen in the bundle: ten real defects were fixed in two fixer rounds, then fixing stopped at the limit; 2026-11-29; docs/research/2026-11-eval-results.md section 8 |
| rule secret and merge deny, ask and allow rules (review-loop) | safety | settings rule (permission, sandbox, flag) | seen in the bundle: a refused merge and an auto-mode denial on an unapproved pull request; the independent review of P0 read .env and ~/.ssh past the hook; 2026-11-30; friction.md and commit 035ef54 (independent review of P0) F6 |
| rule paid script guard (review-loop) | safety | settings rule (permission, sandbox, flag) | seen elsewhere: an agent can start a paid API run without the builder knowing the cost, so each paid script is labelled and denied without a marker; 2026-11-30; spec P2-15, CV-7 |
| rule private data path guard (review-loop) | safety | settings rule (permission, sandbox, flag) | seen elsewhere: real user data in a prototype or a product must stay out of the model's reach, and the rule was prose only; 2026-11-30; spec P2-15 |
| rule bash sandbox (review-loop) | safety | settings rule (permission, sandbox, flag) | seen in the bundle: the independent review of P0 read .env and ~/.ssh past guard_secrets eight ways, and only the sandbox holds against a path built at run time; 2026-11-30; commit 035ef54 (independent review of P0) F6, Q-015 |
| rule bash sandbox, warn and continue (review-loop) | safety | settings rule (permission, sandbox, flag) | seen in the bundle: Q-015, the command-text guard is not complete, so the sandbox is on in event and prototype too, and a machine that cannot start it warns and goes on; 2026-12-01; commit f61a8cb, D-002 |
| rule auto-land allow rules (review-loop) | convenience | settings rule (permission, sandbox, flag) | seen in the bundle: auto mode refused to merge a pull request no person had approved, so merges go through land.py, the one pre-approved command; 2026-11; friction.md, Blocks already known |
| rule trunk-mode land rules (review-loop) | safety | settings rule (permission, sandbox, flag) | seen in the bundle: the independent review of P0 landed a migration through land.py commit with an edited local project file and moved the default branch through a hand-made checkpoint tag; 2026-11-30; commit 035ef54 (independent review of P0) F1, F5 |
| rule agent worktrees start at HEAD (review-loop) | convenience | settings rule (permission, sandbox, flag) | seen elsewhere: Claude Code makes an agent's worktree from the default branch unless worktree.baseRef is head, and in trunk mode that branch is behind the integration branch; 2026-12-22; code.claude.com/docs/en/worktrees |
| rule subagents default to sonnet, medium effort (review-loop) | convenience | settings rule (permission, sandbox, flag) | seen elsewhere: an agent with no named model runs on the session's model, the dearest one when the session leads on it; CLAUDE_CODE_SUBAGENT_MODEL sets the default, and a definition's or a spawn's model still wins; 2026-12-22; seen in a builder's web project: small agents ran at the lead's high effort because none was named, 2026-12-30, D-099; code.claude.com/docs/en/sub-agents |
| rule promote allow rule outside trunk (review-loop) | convenience | settings rule (permission, sandbox, flag) | seen in the bundle: the independent review of P0 moved the default branch through auto_on_approve; 2026-11-30; commit 035ef54 (independent review of P0) F4 |
| agent researcher.md (team) | convenience | agent (model review) | seen in the bundle: pages refused a fetch (403, a login wall, JavaScript-built content); 2026-11; friction.md, Blocks already known |
| hook task_admission.py (team) | convenience | hook (deterministic check) | seen in the bundle: a blocked lane was admitted with no team file, and a Blocks line naming BH-001 did not stop a task citing BH-001; 2026-11-30; commit 035ef54 (independent review of P0) F8 |
| rule task admission hook (team) | convenience | settings rule (permission, sandbox, flag) | seen in the bundle: a blocked lane was admitted with no team file, and a Blocks line naming BH-001 did not stop a task citing BH-001; 2026-11-30; commit 035ef54 (independent review of P0) F8 |

Seen in a project: 4. Seen in the bundle: 17. Seen elsewhere: 9. None observed: 0.
Safety: 14. Convenience: 16.

Convenience mechanisms with no observed use are reviewed for removal at the review date, 2027-02-07 (4 of 16); safety mechanisms are never listed:

- lint swiftlint.standard.yml (guardrails-swift)
- lint swiftlint.ratchet (guardrails-swift)
- rule agent worktrees start at HEAD (review-loop)
- rule subagents default to sonnet, medium effort (review-loop)
<!-- ledger:end -->

## Repository layout

```text
skills/<skill>/SKILL.md         the five skills
skills/<skill>/references/      detail, loaded when a step needs it
skills/<skill>/templates/       what a project gets: documents, agents, hooks, scripts, modules
skills/<skill>/scripts/         deterministic work
.claude-plugin/                 plugin and marketplace manifests for Claude Code
.codex-plugin/                  the manifest for Codex
commands/                       the wait-what command (a plugin command; scripts/install.py does not copy it, Q-002)
hooks/hooks.json                the session hook
scripts/install.py              install on other hosts
scripts/validate_bundle.py      the bundle's own checks
.github/workflows/gate.yml      the CI gate: the suite, the bundle checks and the no-model evals
tests/                          unit tests for every script and hook
evals/                          trigger cases, flows, the loop eval and the no-model replays
docs/v3/                        the v3 plan, the spec, the open questions and the results
docs/research/                  what was verified before version 2 was written, with sources
```

## Migrating from 3.12.0

Version 3.13.0 lets production have a delegate grant, asks each invariant for a test and makes review rounds end (D-105). A 3.12.0 project file loads unchanged. Update the plugin first (`claude plugin update product-studio@urjhams`). Without a grant, production asks you for the same approvals as before.

What is different after step 1:

- **A grant with no scope no longer promotes.** One given before 3.12.0 now covers the integration branch only; the session card and the next report say so once. For the old behaviour, outside production: `delegate on` with `--scope release`.
- **Later review rounds read only the fix.** Round 1 is still every lens on the whole change. A push that no fixer round started is read whole again.
- **A change over `merge.max_diff_lines` in product code is split before the first lens.**
- **At an event and in a prototype** a medium finding left after the last fixer round lands as a fix slice. That needs `profile.gates.smoke_cmd`: without it the pull request is held.
- **Invariants in `CONTRACTS.md` written as free text are named** by `team_check.py`: a warning, and in production a failure. Give each an `INV-` id, a test and a planted bug, or write `none`.
- **A locked project keeps its completion bar.** Only a new one is asked for the three new rows.

In each project, from its root:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.12.0 project nobody edited, `git status` then shows `heavy.py`, `land.py`, `merge_policy.py`, `planted_bugs.py`, `studio.py` and `verdict.py` in `scripts/studio`, the hook `guard_merge.py`, the agents `fixer`, `lens-correctness`, `lens-demo-impact` and `lens-taste`, `.claude/settings.json` and `.product-studio/scaffold.json`. An edited file is kept: merge the bundle's copy into it by hand. A project with a team plan runs the team-forge install again too, for `team_check.py`.
2. **Save the project file once**: `python3 scripts/studio/studio.py set state=<the project's state>`. It writes one fixer round at an event and in a prototype, unless you set the number yourself, and one more line in the done bar of production. Until it is on the integration branch, `delegate on` and `delegate request` refuse and name the keys. `delegate off` always works.
3. **Land the changed files as one pull request for the builder**, into the integration branch.
4. **In production, by hand:** add a step that runs `python3 scripts/studio/team_check.py --invariants` to `.github/workflows/studio-gate.yml`. The studio never edits a workflow that exists.
5. **Optional:** a `slow` entry in an area of `profile.testing.areas`, for browser or simulator test files that take minutes.

**To stay on 3.12.0**, skip all steps.

Checked in scratch folders: an event and a production project made with the 3.12.0 bundle, steps 1 and 2, and a second install that changes nothing. The team-forge install and steps 3 to 5 were not run.

## Migrating from 3.11.0

Version 3.12.0 lets a delegate grant cover the integration branch only (D-103). A 3.11.0 project file loads unchanged. Update the plugin first (`claude plugin update product-studio@urjhams`). Nothing changes in how production merges.

What is different after step 1:

- **`delegate on` no longer promotes unless you say so.** Its default is `--scope integration`: the default branch waits for `land.py promote`. Add `--scope release` for what 3.11.0 did. At an event, promote before you submit: judges open the default branch.
- **A grant that is on already keeps promoting** until it ends. To narrow it, run `delegate on` again.
- **The promotion question remembers**, in trunk mode, with or without a grant: a high finding of any checkpoint since your last promotion stays in the question, and the advice stays "no" until you promote or the same lens confirms that it is fixed.
- **`land.py promote` runs `profile.gates.live_cmd`** in trunk mode, when it is set. A failure exits 11 and moves nothing back.

In each project, from its root:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.11.0 project nobody edited, `git status` then shows `land.py`, `merge_policy.py` and `studio.py` in `scripts/studio`, the hook `guard_merge.py` and `.product-studio/scaffold.json`. An edited file is kept: merge the bundle's copy into it by hand.
2. **Land the changed files as one pull request for the builder**, into the integration branch. Until they are there, `delegate on` refuses the narrow scope: the old `land.py` would promote.

If a checkpoint waits for your promotion while you update, read its report first: 3.11.0 kept its high findings but not its uncleared screens or failed proofs, so the new question cannot name those.

**To stay on 3.11.0**, skip both steps; a grant then promotes as before.

Checked in scratch folders: an event and a production project made with the 3.11.0 bundle, step 1, a second install that changes nothing, a narrow grant refused before it and given after it, and refused in production. Step 2 was not run on a real repository.

## Migrating from 3.10.0

Version 3.11.0 is about waiting less (D-093 to D-102). A 3.10.0 project file loads unchanged and keeps every value it sets. Update the plugin first (`claude plugin update product-studio@urjhams`).

What works at once, after step 1:

- **Time is measured** (D-093). Each landing records the seconds of its commands, and `studio.py metrics` shows the time from last commit to landing, the price of one review round and the slowest command.
- **The test loops have a budget** (D-097): 60 seconds for the fast loop, 10 minutes for CI (`profile.testing.fast_budget_s`, `ci_budget_min`). Slow CI is a note in every state and holds nothing. **A slow fast loop is a doubt in `production`**: waive it, make the loop faster or set a higher number. A project with no `profile.testing.fast_cmd` gets a note only.
- **One stored test result for each commit** (D-094): `land.py verify` runs what a commit needs once, and the tests lens reads it. A production merge still rests on CI.
- **Review does not wait for CI** (D-096). `verdict.py round` turns the pull request into a draft while it is being fixed; `land.py auto` takes it out after the last round, so a pull request with a finding needs one more `auto`.
- **What a run starts, it ends** (D-101). One heavy run at a time on a machine, for all your projects: a full suite, an area suite, the drill, the planted bugs. Run browser and simulator tests as `studio.py heavy -- <command>`. Leftovers of a killed run are ended by the next one; nothing is ended by its name.
- **An agent that asks for the same thing three times** is told how to wait instead (D-098).
- **A stale team plan says so** (D-100): `team_check.py` warns about folders no lane owns and checkpoints that have all passed.
- **Effort is `medium` unless named** (D-099). In `event` and `prototype` the install sets `CLAUDE_CODE_SUBAGENT_EFFORT=medium`; a value already in the project's settings is kept. It needs Claude Code 2.1.315. The default of `profile.lead.effort` is `medium` now: to keep the old one, run `python3 scripts/studio/studio.py set profile.lead.effort=high`.

What you turn on when you want it:

- **Suites by area** (`profile.testing.areas`, D-096): only the suites a change touches run on it, and all of them before a release. Example: `python3 scripts/studio/studio.py set 'profile.testing.areas=[{"name":"web","paths":["web/**"],"cmd":"npm test --prefix web"}]'`. A changed file that no area names runs the full suite.
- **One approval for a phase** (D-095): a contract pull request with the behaviours and their failing tests, listed in `docs/agent/waiting-tests.txt`. See [contract-pr.md](skills/team-forge/references/contract-pr.md). Nothing is promoted while the list holds an id.
- **The new CI template**: `studio-gate.yml` in the graduate skill's `templates` folder. It runs the areas side by side, cancels a pull request's own older run and runs only the fast loop on a draft. No script edits a workflow you have. Copy it by hand; with your old one, every push runs what it ran before.

In each project, from its root:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.10.0 project nobody edited, `git status` then shows seven scripts in `scripts/studio` (`heavy.py` is new), the hooks `_common.py`, `friction_log.py` and `guard_merge.py`, the agents `fixer`, `lens-tests` and `lens-correctness-tests`, `.claude/settings.json` and `.product-studio/scaffold.json`. An edited file is kept: merge the bundle's copy into it by hand. Then run `python3 scripts/studio/studio.py set profile.testing.ci_budget_min=10`, which writes the new defaults into `project.json`.
2. **Land the changed files as one pull request for the builder**, into the integration branch: `scripts/studio/**` and `.claude/**` are sensitive paths. A new workflow file belongs in the same one.

**To stay on 3.10.0**, skip both steps. A project runs its own copies in `scripts/studio` and `.claude`, and no update of the plugin touches them. The skills' text is then newer than those copies and names commands they do not have (`land.py verify`, `studio.py heavy`). To keep the text at 3.10.0 too, do not update the plugin, or start that project's sessions with `claude --plugin-dir <a checkout of the tag v3.10.0>`.

**A project without the review-loop install**: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`. It gets `metrics` and `measure`; the rest needs the install.

Checked in scratch folders: an event and a production project made with the 3.10.0 bundle and its review-loop install, then step 1 and a second install that changes nothing; and the new session card on a project left at 3.10.0. Step 2, the workflow and `--plugin-dir` were not run on a real repository.

## Migrating from 3.9.0

Version 3.10.0 adds delegate mode (D-090), `profile.gates.live_cmd` and `profile.gates.setup_cmd`, both empty by default, and `profile.lead` (`fable`, `high`, Ultracode on). A 3.9.0 project file loads unchanged. Update the plugin first (`claude plugin update product-studio@urjhams`). Without a grant, a 3.9.0 project meets this:

- **`land.py land <branch>`** lands a branch from its own worktree, with no pull request (trunk mode).
- **In trunk mode, agent worktrees start at HEAD** (`"worktree": {"baseRef": "head"}`). A `worktree` setting of your own is kept, and the install warns when it lacks `baseRef: head`.
- **In `event` and `prototype`, a subagent with no named model runs on `sonnet`** (`env.CLAUDE_CODE_SUBAGENT_MODEL`). A value already in the project's settings is kept; the project value takes precedence over one in your own user settings. Before Claude Code 2.1.251 the variable also overrode a model named by an agent or a spawn, which puts the opus roles on sonnet: update Claude Code, or remove the line. It stays after a move to production: remove it there if you do not want it.
- **`commit`, `land` and `checkpoint` run one at a time**, and each gate command is stopped after 30 minutes. `land` and `checkpoint` are blocked while the checkout's `scripts/studio` differs from the integration branch on origin.
- **`studio.py delegate` always prompts**, and `delegate on` needs your own terminal. Nothing is delegated until you turn a grant on; `delegate on` refuses until step 2 has put the two new scripts on the integration branch.
- **The taste lens reads the board and `.product-studio/reference/` from the integration branch on origin**, not from the checkout: commit them.
- **`land.py checkpoint` prints a changed `lock.md`** with its old and new lines. It holds nothing.
- **`.npmrc`, `.yarnrc*`, `npm-shrinkwrap.json` and `.gitattributes` are sensitive paths** (at the next recompile of the project file).
- **`land.py commit` publishes only what it judged**: it refuses while local commits are not on origin, runs no git hook, and runs `npm ci --ignore-scripts` when a manifest or lock changed (it reinstalls `node_modules`).
- **In `production`, revert-and-rerun also stubs each new function** to throw: a spine change whose new function no test runs now reads `unpinned` and asks you. A change that adds no function reads as before.

Then in each project, from its root:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.9.0 event project nobody edited, `git status` then shows `studio.py`, `land.py`, `merge_policy.py`, `guard_merge.py`, `guard_git.py`, `.claude/agents/lens-taste.md`, `.claude/settings.json`, `.product-studio/scaffold.json` and the new `mutation_check.py` and `planted_bugs.py`. An edited file is kept: merge the bundle's copy into it by hand. Then run `python3 scripts/studio/studio.py set profile.gates.live_cmd=`, which compiles `project.json` with the new defaults (the two gate fields and `lead`); until that is on the integration branch, `delegate on` refuses and names the keys.
2. **Land the changed files as one pull request for the builder**, into the integration branch: `scripts/studio/**` and `.claude/**` are sensitive paths.

**A project without the review-loop install**: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`. It can turn a grant on, but nothing lands or promotes without the install.

Checked in a scratch folder: an event project made with the 3.9.0 bundle and its review-loop install, then step 1 and a second install that changes nothing. Step 2 was not run on a real GitHub repository.

## Migrating from 3.8.1

Version 3.9.0 adds no field to the project file. It asks for one new line in a lock and stacks one new kind of change. Update the plugin first (`claude plugin update product-studio@urjhams`). What a 3.8.1 project meets:

- **An event lock needs "- Judges see it:"** in `live-demo.md` (D-077): live on stage, by URL, from a video or from the repository. "By URL" also needs "- URL:".
- **A prototype lock needs "- Measured by:"** in `lock.md` (D-080): how the kill metric's number is recorded. For both lines, `check --lock` fails until the line is there, and the session card gives you the line to fill. Nothing else stops.
- **A change that weakens the checks is stacked for you** (D-083): a skipped or deleted test, a suppression comment, a stub, an empty catch. You can waive it like any other doubt. In trunk mode `land.py commit` lands it and prints a note.
- **A bug fix without a guard test fails its lens** (D-082): a pull request titled `fix` needs a test that fails without the fix, or a reason why there is none.
- **`constraints init` fills more rows** (D-084): coverage for a Swift package and for `node --test`, performance from Lighthouse assertions. An existing `CONSTRAINTS.md` is not touched; `constraints init --force` (in a prototype, `--floor --force`) fills the rows that are `not set` and keeps every other row, but not text you wrote outside the table. The file is spine, so that change waits for you.
- **`graduate` asks what a deployed project exposes** (D-079), and a web app can prove its UI with Playwright (D-085).

Then in each project, from its root:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.8.1 project nobody edited, `git status` then shows `studio.py`, `land.py`, `merge_policy.py`, `mutation_check.py` (production only), the agents `fixer`, `lens-correctness`, `lens-tests` and `lens-correctness-tests`, and `.product-studio/scaffold.json`. An edited file is kept: merge the bundle's copy into it by hand.
2. **Land the changed files as one pull request for the builder**, into the integration branch: `scripts/studio/**` and `.claude/**` are sensitive paths.

**A project without the review-loop install**: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`.

Checked once in a scratch folder: a production, an event and a prototype project made with the 3.8.1 bundle and its review-loop install, then step 1 and a second install that changes nothing. Step 2 was not run on a real GitHub repository.

## Migrating from 3.8.0

Version 3.8.1 fixes two bugs in the delivery half (D-074, D-075) and adds no field. Update the plugin first (`claude plugin update product-studio@urjhams`). What a 3.8.0 project meets:

- **The auto-land rate can fall, with nothing wrong in the project.** A pull request a person approved was counted as a landing by the policy, in `studio.py metrics` and in the trust ramp. Now only the policy's own landings count. An old `runs.jsonl` is read the same way wherever it shows that the pull request was stacked first.
- **`review.fixer_rounds` is a whole number from 0 to 3**, 2 by default (since 3.13.0: 1 at an event and in a prototype). A saved higher number is read as 3, with one line that says so. A negative number or a word stops the project file from loading, with a message that names the field: correct it by hand in `.product-studio/project.json`.
- **`verdict.py round --limit` only lowers the project's limit.** A script of yours that raised it gets the project's number.

Then in each project, from its root:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.8.0 project nobody edited, `git status` then shows `studio.py`, `land.py`, `merge_policy.py`, `verdict.py` and `.product-studio/scaffold.json`. An edited `studio.py` is kept, with one line that gives the `cp` command. Any other edited script is kept with only "kept (exists, not generated or edited since)": merge the bundle's copy into it by hand. Until this step a project runs its old copies, with both bugs.
2. **Land the changed files as one pull request for the builder**, into the integration branch: `scripts/studio/**` is a sensitive path.

**A project without the review-loop install**: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`.

Checked once in a scratch folder: a production and an event project made with the 3.8.0 bundle and its review-loop install, then step 1, a second install that changes nothing, and a project file with 5 rounds that gives 3. Step 2 was not run on a real GitHub repository.

## Migrating from 3.7.0

Version 3.8.0 adds one setting, `profile.merge.release_branch`: the branch testers get and `land.py promote` moves (D-072). Update the plugin first (`claude plugin update product-studio@urjhams`). What a 3.7.0 project meets:

- **Nothing changes when the key is empty**, and it is empty by default in every state: the release branch is then the GitHub default branch, as before. A project file written under 3.7.0 loads as it is and gets the empty field on load, and `ideation.py check --lock` asks for nothing new.
- **Set it when the integration branch is, or will be, the GitHub default branch** and testers get another one. `promote` then moves the named branch, and a pull request into it needs a person. The name must differ from the integration branch and the branch must exist on origin: `checkpoint` and `promote` refuse a missing one and never create it. `merge-policy.md`, "The release branch", has the rules.

Then in each project, from its root and in this order. Without the setting, step 1 and its pull request are all there is.

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.7.0 project nobody edited, `git status` then shows `studio.py`, `land.py`, `merge_policy.py`, `.claude/hooks/studio/guard_git.py` and `.product-studio/scaffold.json`. An edited `studio.py` is kept, with one line that gives the `cp` command. An edited `land.py`, `merge_policy.py` or `guard_git.py` is kept with only "kept (exists, not generated or edited since)": merge the bundle's copy into it by hand before step 2, because the 3.7.0 code does not know the setting.
2. **Set the branch**, here `main`: `python3 scripts/studio/studio.py set "profile.merge.release_branch=main"`, then `python3 scripts/studio/studio.py pin` when the project is pinned, so the rule in `AGENTS.md` names the branch.
3. **Land the changed files as one pull request for the builder**, into the integration branch: `scripts/studio/**`, `.claude/**` and `.product-studio/project.json` are sensitive paths.
4. **Promote once**, so the release branch holds this version too. In trunk mode, `scripts/studio/land.py promote` after a `land.py checkpoint` moves the branch. Outside trunk mode, `promote` only opens a pull request: the branch moves when the builder approves it and `scripts/studio/land.py approved <n>` lands it, so do that before step 5. In production `promote` also refuses until `docs/agent/release.md` is filled and every blocking row of `CONSTRAINTS.md` has a bar or is ruled `none`. `land.py auto` runs the base branch's copy, and a 3.7.0 copy does not know the setting.
5. **Only then change the default branch on GitHub**, in the repository's settings. The builder does it.
6. **In each clone**: `git remote set-head origin -a`. Git does not follow a changed default by itself, and the git guard reads the default branch from `origin/HEAD`.

**A project without the review-loop install**: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`. There the setting changes only the session card and, after `studio.py pin`, the pinned rule: `land.py` and the git guard are not installed.

Checked once in a scratch folder: a production and an event project made with the 3.7.0 bundle and its review-loop install, then steps 1 and 2, and step 6 against a local origin whose default branch was changed. With the key empty, the profile differs from the 3.7.0 one only by the empty field, and a second install changes nothing. Steps 3 to 5 were not run on a real GitHub repository.

## Migrating from 3.6.0

Version 3.7.0 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.6.0 loads as it is: it gets the two new fields, empty, on load. Update the plugin first (`claude plugin update product-studio@urjhams`). What a 3.6.0 project meets (D-070):

- **Two test loops.** `profile.testing.fast_cmd` is the everyday loop (one command, no UI-test runner, about a minute) and `profile.testing.e2e_trigger` the path globs that bring in the full suite. Both are empty by default: `land.py`, the tests lenses and CI then run `gates.test_cmd` as before, and an empty trigger means `merge.ui_paths`. Event and prototype projects change nothing.
- **In production**, `land.py` and the tests lenses run the fast loop, and `gates.test_cmd` too when the diff matches the trigger; revert-and-rerun runs the fast loop. `planted_bugs.py` is installed: it plants each bug in `docs/agent/mutants.json` and demands the fast loop fail. The done bar asks for test-setup timings and a planted bug before a UI test is deleted. `production-more.md`, "Fast loop and E2E budget", has the rules.
- **The CI gate** template runs `fast_cmd` on pull requests and pushes, and the full suite on a manual run. `studio.py ci-gate` never edits a written `.github/workflows/studio-gate.yml`, so a production project copies the changes from `<the graduate skill's directory>/templates/studio-gate.yml` by hand, or keeps running `gates.test_cmd` on every pull request.

Then in each project, from its root and in this order:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. In a 3.6.0 production project nobody edited, `git status` then shows `studio.py`, `land.py`, `lens-tests.md`, `lens-correctness-tests.md`, `.product-studio/scaffold.json` and the new `scripts/studio/planted_bugs.py`. An edited copy is kept, with one line that gives the `cp` command.
2. **Set the fast loop**, when the project has one: `python3 scripts/studio/studio.py set profile.testing.fast_cmd=<command>`, and the trigger if `merge.ui_paths` does not fit: `python3 scripts/studio/studio.py set 'profile.testing.e2e_trigger=["**/*View.swift"]'`. Its line asking for the install again and `pin` changes nothing after step 1.
3. **Land the changed files as one pull request for the builder**: `scripts/studio/**`, `.claude/**` and `.product-studio/project.json` are sensitive paths.

**A project without the review-loop install**: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`, then step 2.

Checked once in a scratch folder: a production project made with the 3.6.0 bundle and its review-loop install, then these steps. The copy then equals the bundle's, `show profile.testing` prints the two fields before any `set`, and a second install changes nothing.

## Migrating from 3.5.1

Version 3.6.0 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.5.1 loads as it is. Update the plugin first (`claude plugin update product-studio@urjhams`). What a 3.5.1 project meets:

- **14 mechanisms are removed** (D-065: 15, then lens-doubt came back), among them the verifier, the agent-team path and the budget hooks. Old project files still load: `guardrails: strict` reads as `standard`, `review.verifier` and the `validation-impact` lens are dropped, and `leaf_doubt: verifier_fixer` reads as `fixer`. A project keeps the copies it installed of the removed hooks and agents, and may delete them with their entries in `.claude/settings.json`: `.claude/hooks/studio/{guard_search,format,verify_on_stop,audit_model,budget_guard,usage_statusline,task_done,teammate_idle}.py`, `.claude/agents/{lens-scope,lens-validation-impact,verifier,lead,eval,design-polish}.md`, `.claude/agents/builder-<lane>.md` and `docs/agent/ANTI-SLOP.md`. After step 2 below, `verify_on_stop.py` returns at once (`gates.verify_on_stop` is gone) and `audit_model.py` calls the removed `studio.py audit-instructions` and swallows the error, so both do nothing; delete them with their settings entries. Build and tests still run at landing (`land.py`) and by hand. The other hooks in the list run as they did under 3.5.1 until they are deleted.
- **The verifier is gone, and that changes what a finding costs.** In production, a lens finding of medium or higher inside the diff of a leaf change now goes straight to the fixer, with no verifier able to refute it first. A finding the verifier would have refuted now costs a fixer round instead of merging. Nothing that stacked before now merges: size, confidence, a missing verdict and structural doubts still stack.
- **lens-doubt stays, now of kind safety** (D-064 and D-065 addenda). The team-forge lead that spawned it is removed, so in production a spine task is challenged at review-loop step 2 by the session that builds it: it spawns `lens-doubt` and writes the surviving objections into the plan. A project file that has `review.doubt` keeps it.
- **Setup asks for the plan when this machine has no answer stored** (D-066): `studio.py init` without `--plan` exits 2 when `~/.product-studio/defaults.json` holds none. `studio.py set plan=pro|max` switches a project's plan and makes it the machine's default. The `AGENTS.md` pin offer is asked once, in setup.
- **graduate has a fifth verdict, Measure first** (D-063): the hero flow worked, the problem is not confirmed yet, so a named measurement, a pass mark and a date come before Continue. The decision records "Recommended: <x>. Builder chose: <y>."
- **Nested files are sensitive** (D-063): `Package.swift`, `Package.resolved`, `fastlane/`, `.claude/`, `AGENTS.md` and `CLAUDE.md` at any depth, so a nested Swift package no longer merges with no person. `land.py` reads the list from the project file on the integration branch, so it holds once step 2's file has landed.
- **`guard_secrets` folds a leading `//`** (D-067 addendum): `cat //Users/<name>/.ssh/id_rsa` no longer gets past it. The fix is in the hook, which the install refreshes.

Then in each project, from its root and in this order:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. It replaces `scripts/studio/studio.py` when that is a released copy (D-034), and each hook, script and agent it wrote that nobody edited. In a 3.5.1 production project nobody edited, `git status` then shows `studio.py`, `land.py`, `merge_policy.py`, `verdict.py`, `citation_check.py`, `_common.py`, `guard_merge.py`, `guard_secrets.py`, `lens-security-scope.md`, the updated `lens-doubt.md` and `.product-studio/scaffold.json`. It adds no settings entry and deletes nothing. An edited `studio.py` is kept, with one line that gives the `cp` command. Any other edited file is kept with only "kept (exists, not generated or edited since)" and no hint: compare it with the bundle's copy by hand. For an edited `guard_secrets.py`, fold leading slashes into one in `denied()` as the bundle does, or take the bundle's copy.
2. **Save the project file once with the new copy**: `python3 scripts/studio/studio.py set state=<the project's state>`. It drops the removed keys and writes the nested sensitive paths into `.product-studio/project.json`. Its line asking for the install again changes nothing after step 1. The pinned block is unchanged, so `pin` is not needed.
3. **Land the changed files as one pull request for the builder.** `scripts/studio/**`, `.claude/**` and `.product-studio/project.json` are each a sensitive path, and until the change has landed `land.py` runs from the integration branch's copy (D-005).

**A project without the review-loop install**: copy the script by hand, `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`, then run step 2, in that order.

Checked once in a scratch folder: a production and a prototype project made with the 3.5.1 bundle, its review-loop install and its pin, then these steps; and an event project with a pin and no review-loop, then `cp` and `set state=event`. Each time the copy then equals the bundle's, the project file holds `**/Package.swift`, `AGENTS.md` is unchanged, and a second install changes nothing. A project on 3.5.0 or earlier follows the next sections as well: its install then brings the 3.6.0 files.

## Migrating from 3.5.0

Version 3.5.1 changes nothing a project meets: no file it installs, no field, no line of the pin. It changes only how this repository's model-backed evals run: in a Claude Code configuration folder of their own, so a test neither reads nor changes the usage counts of the person who runs it (D-061). Update the plugin (`claude plugin update product-studio@urjhams`); a 3.5.0 project has nothing to do. A project on 3.4.1 or earlier follows the next sections.

## Migrating from 3.4.1

Version 3.5.0 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.4.1 loads as it is. Most of 3.5.0 is inside the plugin: review-loop and team-forge read each step's detail from its own file before that step, and the context budget is counted in real tokens (D-056, D-057). Two things change in a pinned project. **A request for ADRs after the event or the prototype now gets `/product-studio:graduate` in the answer's first line and stops there**, as a judgment or a plan already did (D-055); an ADR asked for while the prototype is still being built is still written. **The pinned block says only what is not the default**: the Search line is gone when search is built in, and the design line drops the words "Design tool: none." when there is none, keeping the taste bar and the `design-taste-frontend` rule (D-057). Update the plugin first (`claude plugin update product-studio@urjhams`), then in each pinned project, from its root and in this order:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. It replaces `scripts/studio/studio.py` when that is a released copy (D-034). In a 3.4.1 project nobody edited, that is the one file `git status` shows as changed. An edited copy is kept, with one line that gives the `cp` command.
2. **Run `studio.py pin` again**: `python3 scripts/studio/studio.py pin`. Do it after the install, because the old copy writes the old block. It changes `AGENTS.md`.
3. **Land the changed files as one pull request for the builder.** `scripts/studio/**` and `AGENTS.md` are each a sensitive path, and until the change has landed `land.py` runs from the integration branch's copy (D-005).

**A pinned project without the review-loop install**: copy the script by hand, `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`, then run `pin`, in that order. A 3.4.1 project that is not pinned has nothing to do.

Checked once in a scratch folder: a production and a prototype project made with the 3.4.1 bundle, its review-loop install and its pin, then these steps; and an event project with a pin and no review-loop, then `cp` and `pin`. Each time the copy then equals the bundle's and the block has the new line. A project on 3.4.0 or earlier follows the next sections as well: its install and `pin` then bring the 3.5.0 files.

## Migrating from 3.4.0

Version 3.4.1 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.4.0 loads as it is. One thing changes, in a pinned project: **ask for a judgment or a plan after the event or the prototype, and the answer names `/product-studio:graduate` in its first line and stops there** (D-050, D-052). Other requests after the event, such as a bug fix, are answered, and so is the command once you type it. A request for ADRs after the demo is answered with drafts and no longer names the command; under 3.4.0 it named it after the drafts (D-052). Update the plugin first (`claude plugin update product-studio@urjhams`), then in each pinned project, from its root and in this order:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. It replaces `scripts/studio/studio.py` when that is a released copy (D-034). In a 3.4.0 project nobody edited, that is the one file `git status` shows as changed, though the install prints `wrote:` for others too. An edited copy is kept, with one line that gives the `cp` command.
2. **Run `studio.py pin` again**: `python3 scripts/studio/studio.py pin`. Do it after the install, because the old copy writes the old block. The new block has the new line and a few shorter ones, and is no longer than before. It changes `AGENTS.md` and `.product-studio/project.json` (the save time).
3. **Land the changed files as one pull request for the builder.** `scripts/studio/**`, `AGENTS.md` and `.product-studio/project.json` are each a sensitive path, and until the change has landed `land.py` runs from the integration branch's copy (D-005).

**A pinned project without the review-loop install**: copy the script by hand, `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`, then run `pin`, in that order. A 3.4.0 project that is not pinned has nothing to do.

Checked once in a scratch folder: a production and a prototype project made with the 3.4.0 bundle, its review-loop install and its pin, then these steps; and an event project with a pin and no review-loop. A project on 3.3.1 or earlier, pinned or not, follows the next section as well: its install and `pin` then bring the 3.4.1 files.

## Migrating from 3.3.1

Version 3.4.0 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.3.1 loads as it is. One change is in how you work: **you start `graduate`** (D-042). Type `/product-studio:graduate`. A request in plain words no longer starts it: Claude Code neither keeps its description in context nor starts it. When an audit round is due after a state change, `product-studio` runs it from `skills/graduate/references/audit-round.md`. Another host ignores the key. Update the plugin first (`claude plugin update product-studio@urjhams`), then in each project, from its root and in this order:

1. **Run the review-loop install again**: `python3 <the product-studio skill's directory>/scripts/scaffold.py --dest . --module <the review-loop skill's directory>/templates`. It replaces `scripts/studio/studio.py` when that is a released copy (D-034). In a 3.3.1 project nobody edited, that is the one file `git status` shows as changed, though the install prints `wrote:` for others too. An edited copy is kept, with one line that gives the `cp` command.
2. **Run `studio.py pin` again** if the project is pinned: `python3 scripts/studio/studio.py pin`. Do it after the install, because the old copy writes the old block. The new block has no skill routing table (D-043) and names `/product-studio:graduate`. It changes `AGENTS.md` and `.product-studio/project.json` (the save time). Until then the old table sends the model to `graduate`, which it cannot start.
3. **Land the changed files as one pull request for the builder.** `scripts/studio/**`, `AGENTS.md` and `.product-studio/project.json` are each a sensitive path, and until the change has landed `land.py` runs from the integration branch's copy (D-005).

**A project without the review-loop install** has nothing that refreshes its copy. Copy it by hand, `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`, then, only if the project is pinned, run `pin`, in that order. In a project that is not pinned, `pin` would write the block and record the pin as accepted.

The rest of 3.4.0 changes only the bundle, and there is nothing to do: ideation-lab reads each step's detail from its own file before that step (D-037); setup writes the project file from `setup-write.md`, after the answers (D-038, D-041); `product-studio` reads a state's build file only once the project is in build or later (D-039); and the build phase of the production state is in `production-build.md` (D-040). Checked once in a scratch folder: a production and a prototype project made with the 3.3.1 bundle (00be9a0), its review-loop install and its pin, then these steps; and an event project with a pin and no review-loop.

A project on 3.3.0 reads this section, then the next one. With the 3.4.0 bundle its install replaces `studio.py` too, so where the next section says a 3.3.0 copy is left as it is, this section holds.

## Migrating from 3.3.0

Version 3.3.1 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.3.0 loads as it is. `studio.py` is byte for byte the 3.3.0 file. One step takes both changes below: run the review-loop install again (`python3 ../product-studio/scripts/scaffold.py --dest . --module templates`). In a 3.3.0 project nobody edited, it changes `scripts/studio/land.py` and `.product-studio/scaffold.json`, and nothing else. It keeps a `land.py` someone edited. The new `land.py` is a change to `scripts/studio/**`, so it lands as a pull request for the builder, and until it has landed `land.py` runs from the integration branch's copy (D-005). Checked once in a scratch folder: a production project made with the 3.3.0 bundle (4f502b9) and its review-loop install, then the 3.3.1 install.

- **The install replaces `scripts/studio/studio.py` when it is a released copy** (D-034). A copy that matches, byte for byte, the 3.0.0, 3.1.0, 3.2.0 or 3.3.0 file gets the bundle's, and the install prints `wrote: scripts/studio/studio.py` with the release it was. A 3.3.0 copy is already the bundle's, so the install leaves it and prints nothing about it. An edited copy, and a 2.0.0 copy, are kept, with one line that gives the `cp` command. The install does not record the copy, so `--uninstall` never removes it.
- **`land.py protection` judges the token by what it is, not by the account's admin role** (D-035). A classic token with `repo`, an `admin:` scope, or `public_repo` on a public repository, on a repository the account administers, can change the branch rules: exit 1, with the steps. A fine-grained token with the Administration permission set to No access cannot read the bypass setting: exit 2, "could not check all of it", and the Settings > Branches page to look at. Under 3.3.0 that token got exit 0 when `enforcement_level` read `everyone`, which is not the setting; now `land.py auto` prints those lines on every run, and still merges. A fine-grained token with Administration Read-only, with the setting on for the integration and default branches, gets exit 0 and a line that says no read call can tell Read-only from Read and write; only the token's page shows which it is.

A project on 3.2.0 reads this section, then the next one.

## Migrating from 3.2.0

Version 3.3.0 adds no field that `ideation.py check --lock` asks for, and a project file written under 3.2.0 loads as it is. The changes below are what a 3.2.0 project meets in use. A project runs its own copies of the scripts and hooks, not the bundle's, and one install refreshes them:

1. The hooks, `land.py`, `merge_policy.py`, `verdict.py` and the agents: run the review-loop install again (`python3 ../product-studio/scripts/scaffold.py --dest . --module templates`). It replaces each file it wrote that nobody has edited since, and keeps an edited one.
2. `scripts/studio/studio.py`: `studio.py init` wrote it, and the same install replaces it when it matches, byte for byte, a released copy (3.0.0, 3.1.0, 3.2.0 or 3.3.0), and prints `wrote: scripts/studio/studio.py` with the release it was (D-034). It keeps a 2.0.0 copy and prints one line that names it, since going from 2.0.0 to 3.x is a major version this section does not cover. A copy that matches no release was edited: the install keeps it and prints one line with the command to copy it by hand. To drop those edits, copy it from the project root: `cp <the product-studio skill's directory>/scripts/studio.py scripts/studio/studio.py`. A project with no copy is left as it is. Every skill runs this copy.

Both are changes to sensitive paths (`scripts/studio/**`, `.claude/**`), so each lands as a pull request for the builder. `land.py` decides with the integration branch's copy of `scripts/studio/` (D-005), so the merge rules below apply once the 3.3.0 copies have landed there. Until the 3.3.0 `studio.py` has landed, the 3.2.0 copy still adds a host written by hand into `capabilities.tools.registries` to the sandbox allowlist, and a recompile does not add `no-admin-bypass`. Checked in a scratch folder on a project made by the 3.2.0 `studio.py`: with `evil.example.com` written by hand into the registries, `set stacking=gh-stack` with the 3.2.0 copy put that host in `profile.isolation.allowed_domains` and left `no-admin-bypass` out of `profile.safety_floor`; after the `cp`, the first `set` dropped the host and added the line.

- **A `studio-gate.yml` written by 3.2.0 lacks the step that reads the project file from the fetched branch** (D-027). Its fetch step is one `git fetch` line, so the licences step and the project gate read the checkout's `.product-studio/project.json`, and a pull request can change what the gate runs, for example set the test command to `true`. Replace that step with the one in `skills/graduate/templates/studio-gate.yml`: after the fetch it writes `git show origin/<integration>:.product-studio/project.json` over the checkout's file, and fails with one line when the branch has no project file yet. `python3 scripts/studio/studio.py ci-gate --template <the graduate skill's directory>/templates/studio-gate.yml` prints the steps to add, this one among them, and edits nothing while a workflow exists: put the printed fetch step in place of the old one and keep the rest. The file is yours, so `studio.py` does not do it for you. Checked in a scratch folder on a 3.2.0 project with the file 3.2.0 wrote: `ci-gate` with the 3.3.0 template, run by the 3.2.0 and by the 3.3.0 `studio.py`, prints the step with `git show`, exits 0, and leaves the file with the same checksum and time. `ci-gate` writes only in a production project with no CI at all, where it creates `studio-gate.yml`; it never edits a file that exists.
- **Merge policy `auto_on_approve` holds a change to `.github/**`, and a change to `.product-studio/project.json` unless every changed key is routine state** (D-028, narrowed by D-029). A pull request that changes the workflow always waits for the builder, as `.claude/**` does. A change to the project file lands without the builder only when every changed key is one of the 14 that the normal flow writes, with the shape its command writes: `phase.current` and `phase.next` (`phase`), `audit.due` and `audit.reason` (`audit --done`), `pin.offered` and `pin.accepted` (`pin`), `project.updated_at` (every save), and `capabilities.stacking`, `capabilities.discovered_at` and five keys under `capabilities.tools` (`discover --write`, and `set stacking`). Any other change holds: `profile.isolation` (the sandbox and its allowed domains), `profile.safety_floor`, `profile.guardrails`, `capabilities.research`, `capabilities.budget`, a `studio.py set` of any key but `stacking`, a key added later, a new host in `capabilities.tools.registries`, a file added or deleted, and a file that does not parse. `land.py` and `merge_policy.py` judge it with one function, `project_change`. `decide` writes `docs/agent/DECISIONS.md`, not the project file. Under the other policies nothing changes: the project file is a sensitive path, and any change to it waits for the builder.
- **Once the 3.3.0 `studio.py` runs, the first save that recompiles the profile adds `no-admin-bypass` to `profile.safety_floor`.** `phase` does not recompile. Checked on a 3.2.0 project file with the 3.3.0 `studio.py`: `phase` changes only routine keys and lands; `set stacking=gh-stack` also adds that line and holds under `auto_on_approve` ("keys outside routine state changed in .product-studio/project.json: profile.safety_floor"). A `set`, `learning` or `discover --write` does the same once. Land that change through the builder.
- **Once the 3.3.0 `studio.py` runs, a host written by hand into `capabilities.tools.registries` no longer reaches the sandbox allowlist.** A recompile adds only the 15 known package registry hosts, and drops a host the 3.2.0 copy had added. A mirror or a private registry joins the allowlist only through `profile.isolation.allowed_domains`, which is a change for the builder.
- **The safety floor blocks an admin merge and a write to branch protection or a ruleset** (D-030). `guard_git` blocks `gh pr merge --admin` and a `gh api` call that writes or deletes branch protection or a ruleset, before it reads the project file, so `profile.gates.merge_guard=false` and `git_guard=false` do not turn it off. The block is in the hook, which the install refreshes; it does not read `profile.safety_floor`, where `no-admin-bypass` appears after the first recompile by the 3.3.0 `studio.py`. It reads a word as the shell joins it (`--ad''min`, `$'--admin'`, `$'\x2d-admin'`), and `--admin` handed to `gh pr merge` through xargs or through a variable set on the same line. With `merge_guard` off, a merge through the API (`gh api -X PUT repos/<o>/<r>/pulls/<n>/merge`) still passes, by design. The guard reads the command text and cannot be complete (a variable set by an earlier command, or a script in a file, still passes): the control is the repository setting "Do not allow bypassing the above settings" on the integration and default branches, and an agent token without the Administration permission.
- **`python3 scripts/studio/land.py protection` checks that control** (D-033), with read-only `gh api` calls: exit 0 when admins may not bypass the rules on the integration and default branches and the token is not a classic token that can change them (an OK does not prove a fine-grained token is Read-only and not Read and write; only the token's page shows it), 1 with the steps for the builder when not, 2 when gh is missing or does not answer, or when the token cannot read the setting (it then names the Settings > Branches page to look at). It judges the token by what the token is, not by the account's admin role (D-035): a classic token with the `repo` scope on a repository the account administers can change the rules; a fine-grained token that can read the setting has the Administration permission, Read-only or Read and write, and no read call can tell those two apart. `land.py auto` runs it once and only reports; a safety floor block gives the same steps. A held project file change now says why in plain words, a new registry host among them (D-033).

The budget work of 3.3.0 (D-025, D-026, D-031) changes only the bundle: team-forge's `plan-and-hooks.md`, product-studio's `rules-more.md`, `loop-more.md`, `growth-more.md` and `setup-more.md`, two parts of `prototype-state.md` moved to `prototype-build.md`, and the rows of `validate_bundle.py`. A project does nothing for them.

## Migrating from 3.1.0

Version 3.2.0 adds no field that `ideation.py check --lock` asks for: a lock written under 3.1.0 still passes it, with "Result: not run yet" in the spike. The changes below are what a 3.1.0 project meets in use. Checked by running the 3.2.0 checks on a lock and a leverage map built from the 3.1.0 templates: `check --lock` and `attribution` pass, and `studio.py licences` gives the two messages in the first two items.

- **A Licence exception names the library when the row names one.** `- Licence exception: Voice: <reason>` no longer exempts the row `Voice (Piper)`. The message says to write `- Licence exception: Piper: <reason>`. In production the line counts once lock.md with it is on `origin/<integration>`. A row with no library keeps the component name.
- **EUPL, OSL and SSPL block like GPL.** A row of one of those licences classed `permissive` now blocks in production. Class it `copyleft`, replace it, or have the builder land a Licence exception. The reverse also holds: a GPL name after "not", before "compatible", in an OR with a non-copyleft option or with the linking, Classpath or GCC Runtime Library exception no longer blocks.
- **The Licence cell holds the one licence the project uses**, as an SPDX id. The check does not read SPDX: write the option you use, not the expression.
- **The spike result moves to the leverage map.** Write it in `leverage-map.md`, Spike, Result. Leave `lock.md` at "Result: not run yet": lock.md is an intent file, so a change to it is a pull request for the builder, and a result is not a change to the lock. Nothing reads the result from lock.md, so an old lock needs no edit. `team.json` keeps `spike.status` for the fan-out gate.
- **A production project with no CI:** run the Project CI step of `skills/graduate/references/audit-round.md`, `python3 scripts/studio/studio.py ci-gate --template <the graduate skill's directory>/templates/studio-gate.yml`, from the project root. The command is in the 3.2.0 `studio.py`. It writes `.github/workflows/studio-gate.yml`, which fetches the integration branch and runs `studio.py licences` and the project gate against it; with a workflow already there it edits nothing and prints the steps to add. The file is a pull request for the builder, and the check `studio-gate` only reports until the builder makes it required in the repository settings.

Layers 2 and 2b (the references the skills read, and the budget count for team-forge) change only the bundle: a project does nothing for them.

## Migrating from 3.0.0

Version 3.1.0 asks more of a lock. `ideation.py check --lock` fails a lock written under 3.0.0 until it gets the fields below, and nothing migrates it: add them by hand. Each line is the one the check reads. Checked against the 3.0.0 templates, a prototype lock fails on nine messages and a production lock on seven.

**`.product-studio/ideation/completion-bar.md`**

- Add the row `| BH-012 | Win | the user finishes the hero flow | the result arrives | a visible success state with the next step | planned | |`. Or list BH-012 in the "Not applicable" table with a reason.
- A state marked "not applicable" needs its ID and a reason in the "Not applicable" table, a blank reason fails.
- Prototype and production only: BH-001's Then says it appears within N seconds (the N of lock.md), with no account, no key and sample data labelled. For example: "the route card within 5 seconds, no account, no key, sample route labelled".

**`.product-studio/ideation/lock.md`**

- Prototype: `- Return reason: <why a tester comes back a second time>` and `- Deletion test: <what stops working if it is removed>`, each with an answer.
- Prototype and production: `- First value within: 5 seconds` (any positive number).
- Optional, any state: `- Distribution: closed source | open source | not distributed`. Without it the app counts as closed source and distributed.
- Optional: `- Licence exception: <asset>: <reason>`, one line per copyleft asset, naming its library when the row names one and its component when it names none, and only that line exempts one. "Overruled gate" waives idea gates only. In production an exemption counts once lock.md with it is on `origin/<integration>`: lock.md is an intent file, so a change to it is a pull request for the builder.
- Optional: `- Genre: <name>` with two or three indented yes/no statements under it, which the taste lens reads. `none` or no line adds nothing.

**`.product-studio/ideation/leverage-map.md`**

- Add the section `## AI tier` with the table `| Component | Chosen tier | Why the tier below fails |`: one row per AI component, the tier one of rules, OS API, OS model, small own model, cloud model, no empty cell. With no AI component, delete the rows and write `No AI component.` on its own line.
- Add `Embeds` as the last column of the Components table (what the component embeds with its licence, or "none"). `ideation.py attribution` fails a borrowed row without it. `check --lock` does not read this column.
- The licence class `copyleft` is new (GPL, AGPL, EUPL, OSL, SSPL). LGPL is not one.

**`docs/agent/BEHAVIORS.md`**

- BH-001 says `- Hero: yes` in prototype and production. `check --lock` does not read the file, but a BH-001 that says `- Hero: no` stacks every pull request there.

**What changes with no new field.** `studio.py licences` blocks a copyleft, GPL, AGPL, EUPL, OSL or SSPL asset (unless its text says "not", "compatible", an OR with a non-copyleft licence, or the linking, Classpath or GCC Runtime Library exception) in production when the app is closed source and distributed and no Licence exception names the asset on the integration branch. It flags LGPL with its obligation and never blocks it. In production `docs/ATTRIBUTION.md` is also a spine path, so dropping or retyping a row is a pull request for the builder. A production project file written under 3.0.0 lacks that path on disk: run `studio.py set state=production` once and land `.product-studio/project.json`, since `land.py` reads the spine paths from the integration branch. A prototype only flags.

## Development

```sh
python3 -m venv /tmp/gate-venv && /tmp/gate-venv/bin/python -m pip install -r requirements-dev.txt   # pytest 9.0.3, as CI pins it; it needs Python 3.10 or later
/tmp/gate-venv/bin/python -m pytest -q          # every script and hook, about 12 minutes
python3 -m unittest tests.test_python_floor      # the replays on Python 3.9, the declared minimum
python3 scripts/validate_bundle.py --report --budget   # frontmatter, sizes, links, agents, modules, context budget (real tokens, calibrated per kind of text)
python3 evals/run.py replay event               # the no-model replays and the policy table
python3 evals/run.py replay production
python3 evals/run.py policy
/usr/bin/python3 scripts/validate_bundle.py --report --budget   # the floor job: the same four on Python 3.9
/usr/bin/python3 evals/run.py replay event
/usr/bin/python3 evals/run.py replay production
/usr/bin/python3 evals/run.py policy
claude plugin validate . --strict              # the official validator
claude --plugin-dir .                          # load this checkout in one session
```

The same gate runs in CI, in `.github/workflows/gate.yml`, on every pull request and on a push to `dev` or `main`. The job `suite` runs pytest, `validate_bundle.py --report --budget` and the three evals on Ubuntu with Python 3.12. The job `floor` runs the bundle check and the three evals on Ubuntu 24.04 with Python 3.9, the declared minimum, and fails first unless that is the version. It ran on macOS until D-092, where GitHub often assigned no runner; the `/usr/bin/python3` lines above are still the check of a Mac's own Python, run by hand. To run the gate locally, run the lines from `venv` to the last `/usr/bin/python3` line above. The virtual environment sits outside the checkout, so the bundle check does not read it, and it avoids a Python that refuses a global pip install. Make it with Python 3.10 or later, since pytest 9.0.3 needs that. The four `/usr/bin/python3` lines are the floor job's four on a Mac, and need that interpreter to be 3.9. No model-backed eval runs in CI: `evals/run.py units`, `triggers`, `flow` and `loop` call `claude`, and run only by hand.

Develop in a worktree and load it with `--plugin-dir`. A skill installed as a link to a working copy goes live in every session while it is half built.

### Releasing

A release, as 3.5.0, 3.5.1, 3.6.0, 3.7.0, 3.8.0, 3.8.1, 3.9.0, 3.10.0, 3.11.0, 3.12.0 and 3.13.0 were made (D-060, D-062, D-068, D-071, D-073, D-076, D-086, D-091, D-102, D-104, D-106), on a branch `release-X.Y.Z` from `dev`:

1. The version in the three manifests: `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and `.codex-plugin/plugin.json`.
2. README: a "Migrating from" section for a project on the last release, above the others; the version line "(3.0.0, now X.Y.Z)"; the list of versions that load a version 2 project file.
3. When `studio.py` changed, `RELEASED_STUDIO` in `skills/product-studio/scripts/scaffold.py` names the commit of its last change (D-034).
4. The release's sections in `docs/v3/plan.md` and `docs/v3/results.md`, and `tests/test_release.py` checks the version and the migration section.
5. A D- entry for the release in `docs/v3/DECISIONS.md`.
6. One release reviewer agent, read-only, on the release branch; its findings fixed (D-058).
7. The gate above, on Python 3.12 and 3.9.
8. A pull request into `dev`, then a release pull request from `dev` into `main`.
9. After the builder merges it: the annotated tag `vX.Y.Z`, "Release X.Y.Z", on the merge, and the GitHub release.
10. Merge `main` back into `dev` (a pull request from `main` into `dev`) so `dev` never falls behind `main`: the merge commits of the release pull requests into `main` (#17 to #36, up to 3.5.1) never came back to `dev`, so `dev` was 8 merge commits behind by 3.6.0.

## Version 1

Version 1 (four skills: `product-studio`, `workflow-init`, `engineering-cycle`, `product-recheck`) is kept on the branch `v1`. Version 2 is a rebuild, not an upgrade: it has no migration, and a project started on version 1 is set up again with `product-studio`.

A project file written by version 2 still loads in 3.0.0, 3.1.0, 3.2.0, 3.3.0, 3.3.1, 3.4.0, 3.4.1, 3.5.0, 3.5.1, 3.6.0, 3.7.0, 3.8.0, 3.8.1, 3.9.0, 3.10.0, 3.11.0, 3.12.0 and 3.13.0. The schema id stays `product-studio/v2`, `mvp` is read as `prototype`, and a field added in version 3 gets its default on load.

## Licence

MIT, as declared in the plugin manifest.
