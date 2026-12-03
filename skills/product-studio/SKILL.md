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
| After the event or the prototype (an MVP) | `graduate`, which the builder starts: `/product-studio:graduate` | a verdict, a report, ADRs and a two-week plan |

In Claude Code with the plugin installed these are `/product-studio:<skill>`. On other hosts, name the skill: "Use ideation-lab to find an idea for this hackathon."

Paths that start with `references/`, `scripts/` or `templates/` are inside this skill's directory. `scripts/studio/...` is inside the project.

## Every session starts here

In Claude Code with the plugin, a session hook prints the first lines for you at the start of every session in a studio project: the state, the phase, and whether an audit round or a repeated block is waiting. It prints nothing anywhere else. On other hosts, do step 1 yourself.

1. Look for `.product-studio/project.json`.
2. **It exists.** Run `python3 scripts/studio/studio.py show` and say, in three lines: the state and plan profile, the current phase, and the next action. Then check two things and mention only what is true:
   - `python3 scripts/studio/studio.py audit` says an audit round is due: the state changed. Read `../graduate/references/audit-round.md` and run that one round before other work.
   - `python3 scripts/studio/studio.py friction` lists repeats: something was blocked more than once. Read `references/friction.md` and fix the cause now.
   Then hand over to the skill the phase names. `graduate` is the exception: it is not yours to start, so tell the builder to type `/product-studio:graduate`. Do not repeat setup.
3. **It does not exist.** No project file: set the project up, once per project, as `references/setup.md` says.

## Project state

| State | For | Reference |
|---|---|---|
| `event` | a hackathon or any deadline with judges | `references/event-state.md`; in build or later, `event-build.md` |
| `prototype` | a proof of concept to validate with real users; "an MVP" routes here | `references/prototype-state.md`; in build or later, `prototype-build.md` |
| `production` | a product that will be maintained; reached through `graduate` | `references/production-state.md`; in build or later, `production-build.md` |

Read the state's `<state>-state.md` before running any phase in it. Read its `<state>-build.md` only when the project is in build or later, never on a first run: `studio.py show phase` then names `review-loop` as current or next, or `graduate` as next.

The state compiles into a profile (merge policy, review lenses, hooks, guardrails, done bar), and every skill reads the profile, not the label: `python3 scripts/studio/studio.py show profile`.

An event does not carry production machinery. Lint ratchets, CI ladders and release steps are `off` until the state is `production`. Changing the state is a decision (`studio.py set state=production`), and it makes one audit round due so the new bar is applied to what already exists.

## Plan profile and agents

The plan profile is a budget. Read `references/plan-profile.md` before spawning anything.

## Rules that hold in every state

Read `references/house-rules.md` once per project. The short form:

- Never install a package, download software, add an extension or add an MCP server without asking. This binds every subagent and teammate too.
- Never print or commit a secret.
- Ask the builder with `studio.py ask` (recommendation and reason required) and store the answer with `studio.py rule`; a question already ruled is never asked again. Details in `references/rules-more.md`, Decisions.
- A decision is written once: `python3 scripts/studio/studio.py decide "<what>" --why "<why>"`. It changes only with new data, as a new entry that supersedes the old one.
- Research has sources with access dates. What could not be checked is labelled as not verified.
- Work happens on a task branch, never on the default branch. A pull request lands only through `scripts/studio/land.py`.
- An option for the user is added only when real users differ in a way the spec can name. Otherwise it goes to the backlog.
- Blocked twice by the same thing: stop working around it and fix the cause (`references/friction.md`).

## What is enforced, and where

Read `references/host-capabilities.md` before telling the user that something is enforced.

## Reference map

| Read | When |
|---|---|
| `references/setup.md` | setting a project up; `setup-write.md` after the builder answers; `setup-more.md` changing the search or design tool |
| `references/plan-profile.md` | before spawning agents or choosing a parallelism mechanism |
| `references/house-rules.md` | once per project, and when a rule is in question |
| `references/human-loop.md` | before asking the builder anything; `loop-more.md` before writing a report, asking with `studio.py ask` or parking a question |
| `references/friction.md` | something was blocked twice, or a workaround is being repeated |
| `references/host-capabilities.md` | before calling a rule enforced, and on any host that is not Claude Code |
| `commands/wait-what.md` at the bundle root (the plugin loads it as `/wait-what`) | the builder did not follow your last message: re-pitch it in plain words with the `GLOSSARY.md` terms. Terms are added with `studio.py term` |
| `templates/submission/` | an event submission: README skeleton, partner technology table, checklist |
| `references/growth-loop.md` | the learning mission, at setup and at `graduate`; `growth-more.md` while `profile.learning` is `on`: tagging a concept, an explain-back, a lesson offer, `studio.py signal` or `learning`. Templates in `templates/learning/` |
