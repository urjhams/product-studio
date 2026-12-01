---
name: product-studio
description: Start, resume or set up a Product Studio project and say what comes next. Use when the user starts a hackathon, an event build or an MVP and wants the studio workflow, asks where they are or what is next in a project that has a .product-studio folder, wants to set the project state or switch it between event and prototype, change the plan profile, the search tool or the design tool, or wants the studio pinned in AGENTS.md. This skill only sets up and routes. It does not generate ideas (ideation-lab), plan lanes or agent roles (team-forge), deliver or review code (review-loop), or run the verdict after an event or the move to the production state (graduate).
---

# Product Studio

Product Studio takes one builder from "I have a hackathon or an MVP to build" to a product that demos itself, on a codebase that was reviewed and merged, with as little waiting on the builder as possible.

This skill is the front door. It sets a project up once, then tells every later session where the project is and which skill comes next. The work itself lives in four phase skills. Each one can be run alone and each ends in a handoff document the next one reads.

| Need | Skill | Ends with |
|---|---|---|
| Set up, resume, "what is next" | `product-studio` | `.product-studio/project.json` and the pinned block in `AGENTS.md` |
| No locked idea yet | `ideation-lab` | `.product-studio/ideation/lock.md`, the live demo script, the completion bar |
| Lanes, contracts, agent roles, hooks | `team-forge` | `docs/agent/TEAM.md`, `CONTRACTS.md`, `.claude/` agents, hooks and settings |
| Deliver a task: gates, review, merge or stack | `review-loop` | a merged pull request, or a stack that waits for a person |
| After the event or the prototype (an MVP) | `graduate` | a verdict, a report, ADRs and a two-week plan |

In Claude Code with the plugin installed these are `/product-studio:<skill>`. On other hosts, name the skill: "Use ideation-lab to find an idea for this hackathon."

Paths that start with `references/`, `scripts/` or `templates/` are inside this skill's directory. `scripts/studio/...` is inside the project.

## Every session starts here

In Claude Code with the plugin, a session hook prints the first lines for you at the start of every session in a studio project: the state, the phase, and whether an audit round or a repeated block is waiting. It prints nothing anywhere else. On other hosts, do step 1 yourself.

1. Look for `.product-studio/project.json`.
2. **It exists.** Run `python3 scripts/studio/studio.py show` and say, in three lines: the state and plan profile, the current phase, and the next action. Then check two things and mention only what is true:
   - `python3 scripts/studio/studio.py audit` says an audit round is due: the state changed, so `graduate` runs one audit round before other work.
   - `python3 scripts/studio/studio.py friction` lists repeats: something was blocked more than once. Read `references/friction.md` and fix the cause now.
   Then hand over to the skill the phase names. Do not repeat setup.
3. **It does not exist.** Run setup, below.

## Setup, once per project

Read `references/setup.md` and follow it. In short:

1. **Discover tools** before asking anything. Never claim a tool was used unless a call to it succeeded.
2. **Ask one message of numbered questions**, each with your guess, and skip any the user already answered:
   - **State**: `event` (a deadline with judges) or `prototype` (a quick proof of concept to validate with real users; people also call it an MVP). The state is set before any brainstorming, because it decides how much rigor everything after it carries.
   - **Plan profile**: `max` or `pro`. If the user does not know, use `pro`. Never assume the large one.
   - **Search tool** for this project: list the search servers you found, plus the built-in tool. The built-in tool is the default and always the fallback.
   - **Design tool**: the ones you found, or none.
3. **Write the project file**: `python3 scripts/studio.py --dir <project> init "<name>" --state <state> --plan <plan> --research <tool> --design <tool>`. This also copies `studio.py` into the project as `scripts/studio/studio.py`, so later sessions and lanes need no plugin path.
4. **Record what was found**: `python3 scripts/studio/studio.py discover --write`.
5. **Offer the pin, once.** "Pin Product Studio in this project's AGENTS.md? It adds about 25 lines that every session reads: the state, the budget, the search tool, and which skill to use when. 1) Pin it (recommended) 2) Not now." Then `python3 scripts/studio/studio.py pin` or `pin --decline`. Never offer it twice.
6. **Route.** No locked idea: `ideation-lab`. A brief or a lock already exists: `team-forge`. Record it: `python3 scripts/studio/studio.py phase setup --next <skill>`.

Why a pin and not an always-loaded skill: `AGENTS.md` is read by Claude Code, Codex and OpenCode at the start of every session, and it costs context on every request, so it holds only the few facts every session needs. The procedures stay in skills, which load when used. The rules that must hold are hooks and permission rules, because a line of prose is context, not enforcement. There is no on and off switch: to turn the pin off, run `studio.py pin --remove`.

## Project state

| State | For | Reference |
|---|---|---|
| `event` | a hackathon or any deadline with judges | `references/event-state.md` |
| `prototype` | a proof of concept to validate with real users; "an MVP" routes here | `references/prototype-state.md` |
| `production` | a product that will be maintained; reached through `graduate` | `references/production-state.md` |

Read the state's reference before running any phase in it. The state compiles into a profile (merge policy, review lenses, hooks, guardrails, done bar), and every skill reads the profile, not the label: `python3 scripts/studio/studio.py show profile`.

An event does not carry production machinery. Lint ratchets, CI ladders and release steps are `off` until the state is `production`. Changing the state is a decision (`studio.py set state=production`), and it makes one audit round due so the new bar is applied to what already exists.

## Plan profile and agents

The plan profile is a budget. Read `references/plan-profile.md` before spawning anything.

- **Choose the model tier and the effort before writing a brief.** Small for lookups and mechanical work, mid for building and review, strong only where judgment decides the result (the critic, the taste lens, the lead on `max`). The table is `python3 scripts/studio/studio.py show capabilities.budget.roles`.
- Every agent definition and every spawn names both. Nothing inherits a strong model or a high effort by default.
- Stay inside `capabilities.budget.concurrency`. At `guard_pct` percent of the usage window, stop fanning out, finish inline and report.
- When a workflow or an agent team is unavailable or over budget, fall back to the `pro` column and record that you did (`studio.py decide`).

## Rules that hold in every state

Read `references/house-rules.md` once per project. The short form:

- Never install a package, download software, add an extension or add an MCP server without asking. This binds every subagent and teammate too.
- Never print or commit a secret.
- Ask the builder with `studio.py ask` (recommendation and reason required) and store the answer with `studio.py rule`; a question already ruled is never asked again. Details in `references/house-rules.md`.
- A decision is written once: `python3 scripts/studio/studio.py decide "<what>" --why "<why>"`. It changes only with new data, as a new entry that supersedes the old one.
- Research has sources with access dates. What could not be checked is labelled as not verified.
- Work happens on a task branch, never on the default branch. A pull request lands only through `scripts/studio/land.py`.
- An option for the user is added only when real users differ in a way the spec can name. Otherwise it goes to the backlog.
- Blocked twice by the same thing: stop working around it and fix the cause (`references/friction.md`).

## What is enforced, and where

Every rule in this bundle is labelled `enforced` (a script exits non-zero), `ci-enforced` (a Claude Code hook or a workflow fails) or `advisory` (prose). Hooks, agent teams, dynamic workflows and plugin packaging exist only in Claude Code. On Codex, OpenCode and other hosts the scripts still run and the rest is advisory. Read `references/host-capabilities.md` before telling the user that something is enforced.

## Reference map

| Read | When |
|---|---|
| `references/setup.md` | setting a project up, or changing the search or design tool |
| `references/event-state.md`, `prototype-state.md`, `production-state.md` | before any phase in that state |
| `references/plan-profile.md` | before spawning agents or choosing a parallelism mechanism |
| `references/house-rules.md` | once per project, and when a rule is in question |
| `references/human-loop.md` | before asking the builder anything, and before writing a report |
| `references/friction.md` | something was blocked twice, or a workaround is being repeated |
| `references/host-capabilities.md` | before calling a rule enforced, and on any host that is not Claude Code |
| `commands/wait-what.md` at the bundle root (the plugin loads it as `/wait-what`) | the builder did not follow your last message: re-pitch it in plain words with the `GLOSSARY.md` terms. Terms are added with `studio.py term` |
| `templates/submission/` | an event submission: README skeleton, partner technology table, checklist |
| `references/growth-loop.md` | `profile.learning` is `on`: concept tags, explain-back, lesson offers, `studio.py signal` and `learning`. Templates in `templates/learning/` |
