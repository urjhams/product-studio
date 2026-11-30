# Product Studio v2: placement plan

Approved on 2026-11-29. It follows `2026-11-skillset-research.md`; the decision numbers below refer to its last table.

## What v2 is

A clean rebuild, designed from the v2 requirements and not from the v1 file tree. v1 stays on the branch `v1`. One plugin, `product-studio`, with five skills. Each skill is one phase, can be run alone, and ends in a handoff document the next one reads.

| Skill | Command | Job | Ends with |
|---|---|---|---|
| `product-studio` | `/product-studio:product-studio` | Start, resume, set up, say what is next | `.product-studio/project.json`, the pinned block in `AGENTS.md` |
| `ideation-lab` | `/product-studio:ideation-lab` | From no idea to a locked idea | `.product-studio/ideation/lock.md`, with the live demo script, completion bar and leverage map |
| `team-forge` | `/product-studio:team-forge` | Delivery setup for a locked idea or a brief | `docs/agent/TEAM.md`, `CONTRACTS.md`, `DECISIONS.md`, `BEHAVIORS.md`, and the `.claude/` agents, hooks and settings |
| `review-loop` | `/product-studio:review-loop` | One task from branch to merged, or to a stack | a merged pull request, or a stack labelled `needs-human` with one summary |
| `graduate` | `/product-studio:graduate` | After the event or MVP: verdict and next two weeks | `docs/graduation/REPORT.md`, ADRs, a two-week plan |

On a host without plugin prefixes the same skills are `/product-studio`, `/ideation-lab`, and so on.

## Requirement to placement

| Build prompt | Placement | Reused from v1, as a part |
|---|---|---|
| Part A: ideation principles N1-N8, rules L1-L8, blind divergers, critic, completer, taste board, ten templates | `ideation-lab` | nothing |
| Added 2026-11-29: domain-expert agents created at run time | `ideation-lab` (`references/expert-forge.md`, `scripts/forge_expert.py`) | nothing |
| Part B: lanes, file ownership, contracts, decision log, change protocol, roles, team hooks, settings | `team-forge` | the manifest idea from the v1 scaffold |
| Part C: lenses, taste gate, fixer loop, merge policy script, stack mode | `review-loop` | quote-aware command matching from the v1 merge gate; reviewer wording |
| Part D: event mode, MVP mode | `product-studio` (`references/event-mode.md`, `references/mvp-mode.md`, presets in `scripts/studio.py`) | the compiled-profile idea; the three enforcement labels |
| Part D: graduate | `graduate` | ADR and review guidance, rewritten shorter |
| Cross-cutting: tool discovery, plan profile, model tiers, research provider, pin, submission templates | `product-studio` | nothing |
| Packaging | `.claude-plugin/plugin.json` and `marketplace.json`; `scripts/install.py` for hosts without plugins | nothing |

Not carried into v2: the define, design and specify pipeline, the implementation brief and its validators, the prototype, indie, saas, startup and production modes, the market probe, the platform decision, issue export, `workflow-init`, the `engineering-cycle` reference library, and `product-recheck`. `BH-###` behaviors survive in a smaller role: each state in the completion bar is one behavior, so tests and reviews can cite it.

## Trigger boundaries

| Skill | Triggers on | Does not trigger on |
|---|---|---|
| `product-studio` | starting or resuming a studio project, setup, 'what is next' | generating ideas, planning lanes, reviewing or merging |
| `ideation-lab` | a hackathon or MVP with no locked idea: tracks, brainstorm, track fit, demo script | an idea that is already locked, repository setup, code review |
| `team-forge` | a locked idea or brief that needs lanes, contracts, agent roles, hooks | choosing the idea, reviewing one pull request |
| `review-loop` | a task to deliver or a pull request to review, fix, merge or stack; my comments on a pull request | planning lanes, choosing the idea, the post-event verdict |
| `graduate` | the event or MVP is over: keep or throw away, architecture, ADRs, stack, next two weeks | a review of one change during the build |

## Conventions v2 holds

- **State** lives in `.product-studio/project.json`, written only by `skills/product-studio/scripts/studio.py`. It holds the mode, the compiled `profile`, and `capabilities` with `plan_profile` and the compiled `budget`.
- **IDs:** `D-###` decisions, `A-###` assumptions, `BH-###` behaviors. Decisions are written once in `docs/agent/DECISIONS.md`; a change supersedes, it never edits.
- **Labels:** every rule is `enforced` (a script exits non-zero), `ci-enforced` (a hook or workflow fails) or `advisory` (prose). `references/host-capabilities.md` says which, per host.
- **Model tier and effort first.** Every agent definition names `model` and `effort`. The validator fails one that does not, and fails any `temperature` field.
- **Research provider** is recorded once and enforced by a deny rule on `WebSearch` when it is not the built-in one.
- **Always-on** is a pinned block in `AGENTS.md`, offered once. No runtime toggle.
- **One merge path:** `scripts/studio/land.py` in the target project. Direct `gh pr merge` is denied and hook-blocked.
- **Personal banks** (taste board, problem bank) live in `~/.product-studio/` so they are filled once and reused; a project can override them.
- **No installs** without asking. Tools that are missing are recorded and a fallback is used.

## Layout

```
.claude-plugin/        plugin.json, marketplace.json
hooks/                 hooks.json, session card
skills/product-studio/ SKILL.md, references/, scripts/ (studio.py, scaffold.py), templates/
skills/ideation-lab/   SKILL.md, agents/, references/, templates/, scripts/
skills/team-forge/     SKILL.md, references/, templates/ (docs, agents, hooks)
skills/review-loop/    SKILL.md, references/, templates/ (lens agents, hooks, policy scripts)
skills/graduate/       SKILL.md, references/, templates/
scripts/               install.py, validate_bundle.py
evals/                 trigger cases, scenario fixture and checker
tests/                 unit and hook tests
docs/research/         this plan, the research, the evidence
```

Skills are flat siblings (decision 1). A skill reaches shared files through `../product-studio/` (decision 2).

## Delivery

Base branch `dev`, cut from `main`. One layer per branch, each based on the one below:

1. research and this plan
2. clean slate, the `product-studio` skill, event and MVP modes
3. `ideation-lab`
4. `team-forge`
5. `review-loop`
6. `graduate`
7. packaging
8. evals

Landing, as decided at the checkpoint: the merge policy runs on every layer and its verdict is reported, then everything is merged once the evals pass, `dev` is merged into `main`, the repository is renamed to `product-studio`, and the plugin is installed from the marketplace, replacing the four v1 symlinks.

## Changed after the checkpoint

Requests and findings that arrived while the plan was being built. Each one replaces the matching line above.

| Was | Now | Why |
|---|---|---|
| event mode, MVP mode | the project **state**: `event`, `mvp` or `production`, in `references/event-state.md`, `mvp-state.md`, `production-state.md` | "state" says how much rigor a project carries. It is set before brainstorming, and a change makes one audit round due |
| guardrails in every preset | lint, hazard bans and the debt ratchet belong to the `production` state only, installed by `graduate` | an event does not carry production machinery |
| a deny rule on `WebSearch` when the provider is not built-in | a `guard_search` hook that blocks the built-in search only while the project's search server is configured on the machine | the built-in tool must always remain the fallback |
| pull requests land on `dev`, then `main` | the same, as a rule every project gets: work never happens on the default branch, pull requests target the integration branch, and the default branch moves only through `land.py promote` and a person's approval | after a long run the builder should find a stack or a branch, not a changed default branch. Finished work still has to reach the default branch, so promotion is a step and a checklist row |
| `scripts/forge_expert.py` | `scripts/ideation.py expert`, beside `start`, `log` and `check` | one script for the ideation artifacts. `log` refuses a generator brief that is not blind, and `check` fails when the critic added an idea |
| `ask` relied on a permission prompt | `merge_policy.py` holds every pull request under `ask` until a person approves | a stale allow rule must not turn "ask" into "merge" |
| verdicts recorded by whoever runs the command | only a lens agent records a verdict, held by the `guard_merge` hook, which also protects the verdict store | a session that can record its own pass is reviewing its own work |
| `hooks/`: a session card script | `hooks/hooks.json` runs `studio.py card` | no second script |
| native stacks when `gh stack` is present | chained branches only | `gh pr merge` cannot merge a native stack, and the extension was not installed, so that path could not be tested |
