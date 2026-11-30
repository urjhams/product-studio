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

| Agent | Job | Never |
|---|---|---|
| `idea-diverger` | One instance per lens. Five to seven one-line ideas, each with its problem row, its 10-second demo sentence and a named visual layer. | Sees another generator's ideas. Ranks or filters. |
| `idea-critic` | Reads every list. Applies the four gates and L2 to L5. Counts distinct domains. | Adds, merges or improves an idea. |
| `idea-completer` | One instance per finalist. Writes the ceiling sheet and the leverage map and answers the critic's objection. | Replaces the idea it was given. |
| `expert-<slug>` | A field expert forged for this project. Researches the field and gives a sourced verdict on the finalists. | Adds an idea. States a claim without a source. |

In Claude Code with the plugin, the first three are `product-studio:idea-diverger`, `idea-critic` and `idea-completer`. On another host, give the body of the file in `agents/` to a fresh context as the brief.

**Model and effort are chosen before the brief is written.** Read them from `studio.py show capabilities.budget.roles` and set both on every spawn. The bundled definitions carry the `pro` values, so nothing runs on a strong model by accident.

### The blind protocol

Seal the builder's rough idea first: `ideation.py log` refuses a generator until the seal exists. Write every brief before any generator runs, log each run before it starts, run each generator in a fresh context, save each answer exactly as returned, and only then run the critic. Lenses: `user-pain`, `tech-leverage`, `cross-domain`, `visible-first`; on `pro`, run `user-pain` then `tech-leverage`. The full protocol, with the log command and the rerun naming, is in `references/blind-protocol.md`: read it before writing the briefs.

## Steps

Each step has a timebox; the whole run takes about two hours. When one ends, decide (L6).

| Step | Time | Who | Output |
|---|---|---|---|
| 0. Prep, before the event | open | builder and session | problem bank, taste board, track brief, optional field expert |
| 1. Diverge | 20 min | generators, blind | `ideas/<lens>.md`: 15 to 20 ideas on `max`, 10 to 14 on `pro` |
| 2. Filter | 15 min | critic, then the expert if there is one | `gate-filter.md`, `expert-notes.md` |
| 3. Ceiling | 15 min each, top 3 | completer, one per finalist | `ceiling-<id>.md` |
| 4. Leverage map | 15 min | completer and builder | build or borrow per component, the riskiest assumption, the spike |
| 5. Score and pick | 10 min | builder and session | `scorecard.md`, kill criteria |
| 6. Lock | 15 min | builder and session | `lock.md`, `live-demo.md`, `completion-bar.md`, `leverage-map.md` |

**0. Prep.**
- *Problem bank.* Ask the builder for lived moments, one question at a time ("When did you last lose time, money or patience to something?"). Write their words into `templates/problem-bank.md`. Never add a row of your own (L1).
- *Track brief.* Read the event pages and fill `templates/track-brief.md`: tracks, rubric weights, partner technologies and the minimum count, side challenges with a compete yes or no decided now, past winners, submission requirements, deadlines, sources. Write the two re-check times (L8). In the `prototype` state the tracks table becomes "The validation question": the question, the testers and the kill metric. `ideation.py check --lock` fails a lock without a validation question and a kill metric.
- *Past winners.* Send one researcher the brief in `references/past-winners.md`. The answer fills the "Past winners" section of the track brief.
- *Library bank.* `references/library-bank.md` is the starting list. Verify any entry before relying on it.
- *Taste board* and *field expert*: see their sections below.

**1. Seal, then diverge.** Before any generator or proposal runs, ask for the builder's rough idea in their own words, and seal it: `python3 scripts/ideation.py seal --idea "<their words>"` (repeat `--idea` for more), or `seal --none` if they have no idea yet. It writes `ideas/builder.md` with a timestamp. Silence is not a seal: ask. Then follow the blind protocol. Every list crosses the problem bank with the tracks. After the generators have run, ask for the 10-second demo sentence and the visual layer of each sealed idea and add them to the same rows, leaving the sealed words alone. If they have none, write `none`: the critic judges the builder's ideas like any other, and a favourite gets no pass.

**2. Filter.** Give the critic every list, the track brief, the problem bank, the library bank and `templates/gate-filter.md`. Save its answer as `gate-filter.md`, as written. Run `python3 scripts/ideation.py check`: it fails when an idea has no demo sentence or no visual layer, when an idea was never judged, when the critic judged an idea no generator wrote, or when a finalist has no case against it. Four hard gates, no scoring (the critic's brief lists them). A submission requirement, such as a minimum number of partner technologies, is not a gate: it belongs to the leverage map and the scorecard.

If fewer than two ideas pass, no gate is lowered: rerun the lens the critic names, then repair near misses, then the builder decides (L6). The order and its rules are in `references/repair-round.md`.

**3. Ceiling.** One completer per finalist, at most three, inside the concurrency cap. Its brief: the finalist's rows from the gate filter, the critic's objection, the expert's verdict if there is one, the track brief, the library bank, `templates/ceiling-sheet.md` and `templates/leverage-map.md`. Save its answer as `ceiling-<id>.md`.

**4. Leverage map.** Go through each finalist's map with the builder. Every component is build or borrow. A borrowed part names a concrete library or tool with its licence and setup time, or says "not verified". Mark the riskiest assumption and write the spike and its pass rule before anything runs.

**5. Score and pick.** Fill `templates/scorecard.md`: the rubric weights from the track brief, plus wow, minus risk. Copy the case against each finalist from the critic, do not rewrite it. Run the decisions as a grill round (see *How to ask*). Recommend one, with your reason, and let the builder pick. Record the kill criteria, then `python3 scripts/studio/studio.py decide "Picked <idea>" --why "<reason>"`.

**6. Lock.** Write `lock.md` (the decision, kill criteria, the spike, the slice scope, the time allocation, side-challenge decisions), `live-demo.md` version 0 and `completion-bar.md` for the hero flow, and copy the picked idea's map to `leverage-map.md`. In the `event` state, add `video-recording.md` only if the track brief says a video is required. Decide the open lock choices in a grill round too (the spike's pass rule, the time allocation, a side challenge). Then run `python3 scripts/ideation.py check --lock`, and `python3 scripts/ideation.py attribution` to write `docs/ATTRIBUTION.md` from the leverage map (it fails on a borrowed row with no licence class). It fails on a missing document, an empty field, a demo script without a reset step, an empty taste board, or a taste-board reference row with no "what we take", tokens or date.

## The field expert

A field expert is an agent with the working life of one profession, created for this project's field. At step 0, ask once: "Which field is this for?" with your guess and "no expert" as a choice, and again whenever the builder asks. After the filter it researches the field and judges the finalists; its notes go to the completer and the scorecard, never to a generator, and it adds no idea. Every claim carries a source and an access date. How to create and use one: `references/expert-forge.md`.

## The taste board

The taste board is the builder's quality bar, written as yes or no statements a reviewer can check, in `~/.product-studio/taste-board.md`, reused by every project. If it is empty when a UI decision comes up, ask the builder to fill it before any visual work is scored. `ideation.py check --lock` fails a References row with no "what we take", tokens or date. How to fill it: `references/taste-board.md`.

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

## How to ask

In prep, one question at a time, with numbered choices and your guess. The builder answers with a number.

The decisions at score and lock run as grill rounds: at most 4 questions per round, each with your recommendation first, then the choices. Facts are your job: look them up, and ask only what is the builder's to decide. Start with the outcome ("done when"), then the rough idea, then what good looks like.

## Handoff

`lock.md` is the handoff document. Its Handoff section lists what `team-forge` reads: the lock, the leverage map, the completion bar, the taste board, the roster and the time left.

1. `python3 scripts/ideation.py check --lock` passes.
2. `python3 scripts/studio/studio.py phase ideation-lab --next team-forge`.
3. Tell the builder in three lines: the idea, the spike with its pass rule, and that `team-forge` is next. Then stop. This skill does not start the next phase.

## What is enforced

`ideation.py log` and `check` exit non-zero on a generator logged before the seal, a wrong input or lens, an idea with an empty or placeholder field, a critic that added an idea, a finalist with no case against it, and a lock with a missing document or an empty field. Generators running in fresh contexts is advisory, weaker on a host without subagents. The table with each rule and its label: `references/enforced.md`.

## Reference map

| Read | When |
|---|---|
| `references/repair-round.md` | when fewer than two ideas pass the filter |
| `references/blind-protocol.md` | before writing the generators' briefs |
| `references/divergence.md` | the techniques and the evidence behind the lenses |
| `references/past-winners.md` | prep, when the track brief names the event |
| `references/library-bank.md` | prep, the leverage map, and any visual layer |
| `references/design-tools.md` | the taste board, and choosing a design tool |
| `references/expert-forge.md` | before creating a field expert, and for how to use one |
| `references/taste-board.md` | filling the taste board |
| `references/enforced.md` | checking which rule is enforced and which is advisory |
| `templates/` | each step names its template; copy it, fill it, save it in `.product-studio/ideation/` |
