---
name: ideation-lab
description: Find, complete and lock a product idea before anything is built. Use when a hackathon, an event track or an MVP is ahead and the idea is not locked yet, and the user wants ideas brainstormed, asks whether an idea of their own fits a track or would score on the rubric, wants candidate ideas compared, wants the idea checked again because a track was added or changed, or wants the live demo script, the completion bar or the taste board written. Also use when the user asks for a professional's view on a product idea, such as a nurse's or a lawyer's. It creates a field expert agent for that. Runs blind idea generators, a separate critic and a completer, and ends with lock.md as the handoff document. Runs this one phase only. Not for setting up or resuming a project (product-studio), planning lanes or agent roles for a locked idea (team-forge), delivering or reviewing code (review-loop), or deciding what to do after the event (graduate).
---

# Ideation Lab

This skill takes the builder from "no idea yet" to one locked idea with a live demo script, a completion bar and a spike. It runs the ideation phase only. It ends with a handoff document, `lock.md`, and stops there.

Paths that start with `references/`, `scripts/`, `templates/` or `agents/` are inside this skill's directory. `scripts/studio/...` and `.product-studio/...` are inside the project. `../product-studio/` is the sibling skill.

## Before the first step

1. **The project state comes first.** Run `python3 scripts/studio/studio.py show state`. If there is no project file, set the project up before any brainstorming (`../product-studio/references/setup.md`), then run `python3 ../product-studio/scripts/studio.py --dir . init "<name>" --state <event|prototype> --plan <max|pro>`. The state decides the rubric, the timeboxes and what the lock must contain.
2. **Read the state's reference**: `../product-studio/references/event-state.md` or `prototype-state.md`.
3. **Discover tools again.** Check which search, fetch, browser and design tools this session has, against `studio.py show capabilities.research` and `capabilities.design`. Research is required here: track documents, the rubric, partner documentation, libraries and design tools, each with a source and its access date. A tool that is not in the session is not used or reported as used: take the fallback and say so.
4. **Read the budget**: `studio.py show capabilities.budget`. It gives the number of generators (`divergers`), whether they run in parallel (`diverger_run`), the concurrency cap and the model and effort per role.
5. **Start the folder**: `python3 scripts/ideation.py start`. It creates `.product-studio/ideation/` and reports whether the problem bank and the taste board exist and are filled.

## Principles

- **N1. Lived problem.** Someone in the team has felt the problem and can tell it in 15 seconds: who, when, what hurts.
- **N2. Track fit is mandatory.** The idea must require what the track asks for. Test: remove the track's requirement. If the idea still works, it fails.
- **N3. Visible in 10 seconds.** A stranger sees the value on the screen in ten seconds. If success is a non-event, design a visible proxy: a before and after split screen, a risk timeline, a counter.
- **N4. Ceiling first, then a vertical slice.** Picture the best version, then cut one flow that looks shipped. One finished flow beats three half-done ones.
- **N5. Build the core, borrow the rest.** Every component is labelled build or borrow: a library, an SDK, an API, a design tool, a template.
- **N6. Score against the real rubric,** plus partner technology bonuses. In the `prototype` state the rubric is the validation question and its kill metric, with the testers named.
- **N7. The demo is the spec.** The live demo script is written at lock, and the build is planned backward from it.
- **N8. The product is the presentation.** The default pitch is the builder talking while running the real product, no slides. A required video is a recording of that live demo with voice.

## Rules for the builder and the agents

- **L1.** The agents never invent the problem. Ask the builder for lived moments first, then expand and combine them.
- **L2.** No 10-second demo sentence, no idea.
- **L3.** No idea passes without at least one named library, asset or design tool for its visual layer.
- **L4.** Flag an idea chosen because the builder already knows the technology.
- **L5.** For every finalist, the critic argues the strongest reason a judge or a user would rank it low.
- **L6.** When the timebox ends, decide. After lock, reopen only if the spike fails.
- **L7.** Depth over breadth: every state of the hero flow, not more features.
- **L8.** Re-read the track list on the morning and the evening of day 1.

## The agents

Generating and judging are separate jobs done by separate agents. The same agent never generates and judges in one pass, and that includes this session: it writes briefs, saves answers as written and talks with the builder. It adds no idea to a list and changes no verdict.

The agents, the model and effort rule and the blind protocol are in `references/agents.md`: read it before any agent is spawned.

## Steps

Each step has a timebox; the whole run takes about two hours. When one ends, decide (L6). A step's detail is in its own file: read it before the step.

| Step | Time | Who | Output | Detail |
|---|---|---|---|---|
| 0. Prep, before the event | open | builder and session | problem bank, taste board, track brief, optional field expert | `references/steps/0-prep.md`, read before step 0 |
| 1. Diverge | 20 min | generators, blind | `ideas/<lens>.md`: 15 to 20 ideas on `max`, 10 to 14 on `pro` | `references/steps/1-diverge.md`, read before step 1 |
| 2. Filter | 15 min | critic, then the expert if there is one | `gate-filter.md`, `expert-notes.md` | `references/steps/2-filter.md`, read before step 2 |
| 3. Ceiling | 15 min each, top 3 | completer, one per finalist | `ceiling-<id>.md` | `references/steps/3-ceiling.md`, read before step 3 |
| 4. Leverage map | 15 min | completer and builder | build or borrow per component, the riskiest assumption, the spike | `references/steps/4-leverage-map.md`, read before step 4 |
| 5. Score and pick | 10 min | builder and session | `scorecard.md`, kill criteria | `references/steps/5-score-and-pick.md`, read before step 5 |
| 6. Lock | 15 min | builder and session | `lock.md`, `live-demo.md`, `completion-bar.md`, `leverage-map.md` | `references/steps/6-lock.md`, read before step 6 |

## States

| | `event` | `prototype` |
|---|---|---|
| Steps | all, driven by the deadline | the same |
| Rubric (N6) | the event rubric, plus partner technology | the validation question and its kill metric |
| N2 reads | the track requires it | the testers need it to answer the validation question |
| Lock | the idea, the spike, the demo | also the validation question, the testers and the kill metric |
| Pitch | live demo, no slides; `video-recording.md` only if required | `live-demo.md` only, no video |
| Track re-checks (L8) | morning and evening of day 1 | none |

**Re-checks.** In the `event` state, every session opens the re-check log in `track-brief.md` first. If a planned time has passed with no entry, read the event pages again now. A new or changed track means the N2 gate is asked again for the locked idea, and the builder hears about it in one line.

## Reference map

| Read | When |
|---|---|
| `references/repair-round.md` | when fewer than two ideas pass the filter |
| `references/blind-protocol.md` | before writing the generators' briefs |
| `references/divergence.md` | the techniques and the evidence behind the lenses |
| `references/past-winners.md` | prep, when the track brief names the event |
| `references/library-bank.md` | prep, the leverage map, and any visual layer |
| `references/design-tools.md` | the taste board, and choosing a design tool |
| `references/expert-forge.md` | step 0, unless the builder wants no expert, and for how to use a field expert |
| `references/taste-board.md` | step 0, when the taste board is empty or a UI decision comes up |
| `references/enforced.md` | checking which rule is enforced and which is advisory |
| `templates/` | each step names its template; copy it, fill it, save it in `.product-studio/ideation/` |
