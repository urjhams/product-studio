---
name: ideation-lab
description: Find, complete and lock a product idea before anything is built. Use when a hackathon, an event track or an MVP is ahead and the idea is not locked yet, and the user wants ideas brainstormed, asks whether an idea of their own fits a track or would score on the rubric, wants candidate ideas compared, wants the idea checked again because a track was added or changed, or wants the live demo script, the completion bar or the taste board written. Also use when the user asks for a professional's view on a product idea, such as a nurse's or a lawyer's. It creates a field expert agent for that. Runs blind idea generators, a separate critic and a completer, and ends with lock.md as the handoff document. Runs this one phase only. Not for setting up or resuming a project (product-studio), planning lanes or agent roles for a locked idea (team-forge), delivering or reviewing code (review-loop), or deciding what to do after the event (graduate).
---

# Ideation Lab

This skill takes the builder from "no idea yet" to one locked idea with a live demo script, a completion bar and a spike. It runs the ideation phase only. It ends with a handoff document, `lock.md`, and stops there.

Paths that start with `references/`, `scripts/`, `templates/` or `agents/` are inside this skill's directory. `scripts/studio/...` and `.product-studio/...` are inside the project. `../product-studio/` is the sibling skill.

## Before the first step

1. **The project state comes first.** Run `python3 scripts/studio/studio.py show state`. If there is no project file, set the project up before any brainstorming: ask the state, the plan profile, the search tool and the design tool in one message (`../product-studio/references/setup.md`), then run `python3 ../product-studio/scripts/studio.py --dir . init "<name>" --state <event|prototype> --plan <max|pro>`. The state decides the rubric, the timeboxes and what the lock must contain.
2. **Read the state's reference**: `../product-studio/references/event-state.md` or `prototype-state.md`.
3. **Discover tools again.** Check which search, fetch, browser and design tools this session has, against `studio.py show capabilities.research` and `capabilities.design`. Research is required in this skill: track documents, the rubric, partner documentation, libraries and design tools, each with a source and its access date. A tool that is not in the session is not used and not reported as used: take the fallback and say so.
4. **Read the budget**: `studio.py show capabilities.budget`. It gives the number of generators (`divergers`), whether they run in parallel (`diverger_run`), the concurrency cap and the model and effort per role.
5. **Start the folder**: `python3 scripts/ideation.py start`. It creates `.product-studio/ideation/` and reports whether the problem bank and the taste board exist and are filled.

## Principles

- **N1. Lived problem.** Someone in the team has felt the problem and can tell it in 15 seconds: who, when, what hurts.
- **N2. Track fit is mandatory.** The idea must require what the track asks for, not merely benefit from it. Test: remove the track's requirement. If the idea still works, it fails.
- **N3. Visible in 10 seconds.** A stranger sees the value on the screen in ten seconds. If success is a non-event (nothing bad happened), design a visible proxy for it: a before and after split screen, a risk timeline, a counter.
- **N4. Ceiling first, then a vertical slice.** Picture the best version, then cut one flow that looks shipped. One finished flow beats three half-done ones.
- **N5. Build the core, borrow the rest.** Every component is labelled build or borrow: a library, an SDK, an API, a design tool, a template.
- **N6. Score against the real rubric,** plus partner technology bonuses. In the `prototype` state the rubric is the validation question and its kill metric, with the testers named.
- **N7. The demo is the spec.** The live demo script is written at lock, and the build is planned backward from it.
- **N8. The product is the presentation.** The default pitch is the builder talking while running the real product, with no slides. A video, if the event requires one, is a recording of that live demo with voice, not a slide show.

## Rules for the builder and the agents

- **L1.** The agents never invent the problem. Ask the builder for lived moments first, then expand and combine them.
- **L2.** No 10-second demo sentence, no idea.
- **L3.** No idea passes without at least one named library, asset or design tool for its visual layer.
- **L4.** Flag an idea chosen because the builder already knows the technology.
- **L5.** For every finalist, the critic argues the strongest reason a judge or a user would rank it low.
- **L6.** When the timebox ends, decide. After lock, reopen only if the spike fails.
- **L7.** Depth over breadth. Completion means every state of the hero flow, not more features.
- **L8.** Re-read the track list on the morning and the evening of day 1.

## The agents

Generating and judging are separate jobs done by separate agents. The same agent never generates and judges in one pass, and that includes this session: it writes briefs, saves answers as written and talks with the builder. It adds no idea to a list and changes no verdict.

| Agent | Job | Never |
|---|---|---|
| `idea-diverger` | One instance per lens. Five to seven one-line ideas, each with its problem row, its 10-second demo sentence and a named visual layer. | Sees another generator's ideas. Ranks or filters. |
| `idea-critic` | Reads every list. Applies the four gates and L2 to L5. Counts distinct domains. | Adds, merges or improves an idea. |
| `idea-completer` | One instance per finalist. Writes the ceiling sheet and the leverage map and answers the critic's objection. | Replaces the idea it was given. |
| `expert-<slug>` | A field expert forged for this project. Researches the field and gives a sourced verdict on the finalists. | Adds an idea. States a claim without a source. |

In Claude Code with the plugin, the first three are `product-studio:idea-diverger`, `product-studio:idea-critic` and `product-studio:idea-completer`. Without the plugin, or on another host, open the file in `agents/` and give its body to a fresh context as the brief, with the model and the effort from the table.

**Model and effort are chosen before the brief is written.** Read them from `studio.py show capabilities.budget.roles` and set both on every spawn: the Agent call takes a `model` and an `effort`. The bundled definitions carry the `pro` values, so nothing runs on a strong model by accident.

### The blind protocol

1. Seal the builder's rough idea first (step 1, *Seal*). `ideation.py log` refuses a generator until the seal exists, and `check` fails when the seal is not earlier than the first generator.
2. Write every generator's brief before any generator runs. A brief has: one lens, one far-field domain (every generator gets one, each a different one), one or two constraints, and the paths of the problem bank, the track brief, `references/library-bank.md` and `references/divergence.md`. Nothing else.
3. Log each run before it starts: `python3 scripts/ideation.py log idea-diverger --lens <lens> --inputs <paths> --output .product-studio/ideation/ideas/<lens>.md --model <model> --effort <effort>`. Inside `.product-studio/` a generator may be handed only `ideation/problem-bank.md` and `ideation/track-brief.md`, and no folder anywhere. The script refuses anything else, and a lens that is not one of the four.
4. Run the generators, each in a fresh context. `max`: in parallel. `pro`: one after the other, with the briefs already written, so the first list cannot leak into the second brief.
5. Save each answer to `ideas/<lens>.md` exactly as returned. Do not fix, merge, reorder or deduplicate.
6. Only then log and run the critic, with every list in its inputs.

Lenses: `user-pain`, `tech-leverage`, `cross-domain`, `visible-first`. A rerun of a lens takes the lens name with `-2` (up to `-9`): its list is `ideas/user-pain-2.md` and its ideas are `user-pain-2-1`, `user-pain-2-2` and so on. On `pro`, run `user-pain` then `tech-leverage`. The techniques and the evidence behind this design are in `references/divergence.md`. On a host without fresh-context subagents, run each lens in its own session, and write in the run log that independence was not guaranteed.

## Steps

Each step has a timebox. At an event the whole run takes about two hours. When a timebox ends, decide (L6).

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
- *Past winners.* Send one researcher the brief in `references/past-winners.md`: winners of earlier editions from the same organizer, the previous winner of each side challenge you compete in (it reads their repository), and the pattern of what wins. The answer fills the "Past winners" section of the track brief.
- *Library bank.* `references/library-bank.md` is the starting list. Verify any entry before relying on it, and look up partner technology with sources.
- *Taste board* and *field expert*: see their sections below.

**1. Seal, then diverge.** Before any generator or proposal runs, ask for the builder's rough idea in their own words, and seal it: `python3 scripts/ideation.py seal --idea "<their words>"` (repeat `--idea` for more), or `seal --none` if they have no idea yet. It writes `ideas/builder.md` with a timestamp and an entry in the run log. Silence is not a seal: ask. A seal is written once, so the generated lists cannot anchor it. Then follow the blind protocol. Every list crosses the problem bank with the tracks. After the generators have run, ask the builder for the 10-second demo sentence and the visual layer of each sealed idea, and add them to the same rows without changing the sealed words. If they have none, write `none`: the critic judges the builder's ideas like every other idea, and a favourite gets no pass.

**2. Filter.** Give the critic every list, the track brief, the problem bank, the library bank and `templates/gate-filter.md`. Save its answer as `gate-filter.md`, as written. Run `python3 scripts/ideation.py check`: it fails when an idea has no demo sentence or no visual layer, when an idea was never judged, when the critic judged an idea no generator wrote, or when a finalist has no case against it. Four hard gates, no scoring: a lived story, the track requires it, value visible in 10 seconds, one vertical slice this team can finish in the time left. Nothing else is a gate: a submission requirement such as a minimum number of partner technologies belongs to the leverage map and the scorecard.

If fewer than two ideas pass, no gate is lowered. In this order:

1. *Rerun* the lens the critic names, once, with a new far-field domain. The critic then judges every list again, and its answer replaces `gate-filter.md` (keep the old one as `gate-filter-1.md`).
2. *Repair*, once. Take up to three near misses, ideas with exactly one no. Give each to a completer with the failed gate and the critic's reason, and ask for the same idea changed so that gate's question gets a yes. Write the answers to `ideas/repaired.md` in the list format, and let the critic judge every list again.
3. *The builder decides* (L6). Show the near misses with their one failed gate. The builder brings another lived problem, changes an idea themselves (it goes into `ideas/builder.md` and back to the critic), or overrules one gate on one idea. Only the builder can overrule, never an agent, and the lock then names the gate and their reason in its first lines, and the failed gate becomes a kill criterion.

**3. Ceiling.** One completer per finalist, at most three, inside the concurrency cap. Its brief: the finalist's rows from the gate filter, the critic's objection, the expert's verdict if there is one, the track brief, the library bank, `templates/ceiling-sheet.md` and `templates/leverage-map.md`. Save its answer as `ceiling-<id>.md`.

**4. Leverage map.** Go through each finalist's map with the builder. Every component is build or borrow. A borrowed part names a concrete library or tool with its licence and setup time, or says "not verified". Mark the riskiest assumption and write the spike and its pass rule before anything runs.

**5. Score and pick.** Fill `templates/scorecard.md`: the rubric weights from the track brief, plus wow, minus risk. Copy the case against each finalist from the critic, do not rewrite it. Run the decisions as a grill round (see *How to ask*). Recommend one, with your reason, and let the builder pick. Record the kill criteria, then `python3 scripts/studio/studio.py decide "Picked <idea>" --why "<reason>"`.

**6. Lock.** Write `lock.md` (the decision, kill criteria, the spike, the slice scope, the time allocation, side-challenge decisions), `live-demo.md` version 0 and `completion-bar.md` for the hero flow, and copy the picked idea's map to `leverage-map.md`. In the `event` state, add `video-recording.md` only if the track brief says a video is required. Decide the open lock choices in a grill round too (the spike's pass rule, the time allocation, a side challenge). Then run `python3 scripts/ideation.py check --lock`, and `python3 scripts/ideation.py attribution` to write `docs/ATTRIBUTION.md` from the leverage map (it fails on a borrowed row with no licence class). It fails on a missing document, an empty field, a demo script without a reset step, an empty taste board, or a taste-board reference row with no "what we take", tokens or date.

## The field expert

A field expert is an agent with the working life of one profession: what it does all day, what it measures, what it has learned to distrust. It is created for this project, for the field the idea lives in.

- **When.** At step 0, ask once: "Which field is this for?" with your guess from the track brief and the problem bank, and "no expert" as a choice. Also whenever the builder asks for one.
- **How.** Draft the persona in five lines and show it to the builder: a job title (never a real person's name), years in the field, the daily work, what they measure, what they distrust, and two to five questions the field would ask. Then run `python3 scripts/ideation.py expert --field "<field>" --role "<job title>" --daily "<...>" --measures "<...>" --distrusts "<...>" --question "<...>" --question "<...>"`. It writes `.claude/agents/expert-<slug>.md` with the model and effort of the `domain-expert` role and the project's search tools. Claude Code picks the file up within a few seconds.
- **Use.** After the filter, give it the finalists. It researches the field and returns, per idea: build, reshape or drop, the strongest objection from inside the field, what already exists, and the first question a judge from that field would ask. Save it as `expert-notes.md`. It goes to the completer and the scorecard, never to a generator: one voice in every generator's context narrows the lists.
- **Limit.** A title is not evidence. Every claim carries a source and its access date, or the label "practitioner heuristic, unverified". The expert adds no idea.

Details and a worked persona: `references/expert-forge.md`.

## The taste board

The taste board is the builder's quality bar, written so it can be checked: three to five apps, and for each one what exactly is good, as statements a reviewer answers with yes or no ("transitions keep spatial continuity between list and detail", not "it looks nice"), plus screenshots stored locally.

- It lives in `~/.product-studio/taste-board.md` and is reused by every project. `python3 scripts/ideation.py start --personal` creates it from the template, once the builder agrees to a file in their home directory.
- Ask the builder to fill it once. Help by asking what, where and compared to what, until each statement can be answered yes or no. A reference tool from `references/design-tools.md` can find the screens. The statements are the builder's.
- It also holds a References table: `source | what we take | tokens (colour, type, radius, motion) | verified on`. Copy the tokens from the source, never from memory. If they cannot be read, write `not verified`. `ideation.py check --lock` fails a row with no "what we take", no tokens or no date. design-polish builds a `/kit` page from these rows in hour 1.
- If it is empty when a UI decision comes up, ask the builder to fill it before any visual work is scored.

## States

| | `event` | `prototype` |
|---|---|---|
| Steps | all, driven by the deadline | the same |
| Rubric (N6) | the event rubric, plus partner technology | the validation question and its kill metric |
| N2 reads | the track requires it | the testers need it to answer the validation question |
| Lock | the idea, the spike, the demo | also the validation question, the testers and the kill metric |
| Pitch | live demo, no slides; `video-recording.md` only if required | `live-demo.md` only, no video |
| Track re-checks (L8) | morning and evening of day 1 | none |

In both states, defaults are opinionated. A user-facing option is added only when real users differ in a way the spec can name, recorded as a `D-###`. Otherwise it goes to the backlog.

**Re-checks.** In the `event` state, every session opens the re-check log in `track-brief.md` first. If a planned time has passed with no entry, read the event pages again now. A new or changed track means the N2 gate is asked again for the locked idea, and the builder hears about it in one line.

## How to ask

In prep, one question at a time, with numbered choices and your guess attached. The builder answers with a number.

The decisions at score and lock run as grill rounds: at most 4 questions per round, each with your recommendation first, then the choices. Facts are your job: look them up or send a subagent, and ask only what is the builder's to decide. Start with the outcome ("done when"), then the rough idea, and end with what good looks like.

## Handoff

`lock.md` is the handoff document. Its Handoff section lists what `team-forge` reads: the lock, the leverage map, the completion bar, the taste board, the roster and the time left.

1. `python3 scripts/ideation.py check --lock` passes.
2. `python3 scripts/studio/studio.py phase ideation-lab --next team-forge`.
3. Tell the builder in three lines: the idea, the spike with its pass rule, and that `team-forge` is next. Then stop. This skill does not start the next phase.

## What is enforced

| Rule | Mechanism | Label |
|---|---|---|
| No generator is logged before the builder's rough idea is sealed in `ideas/builder.md` (an explicit `seal --none` counts, silence does not), and the seal is earlier than the first generator in the run log | `ideation.py log` exits non-zero; `ideation.py check` | enforced |
| A generator's inputs are only the problem bank and the track brief inside `.product-studio/`, no folder, and one of the four lenses (with `-2` to `-9` for a rerun) | `ideation.py log` exits non-zero | enforced |
| Every generated idea has a problem row, a demo sentence and a visual layer, each filled in: empty, a `<placeholder>`, "none", "n/a", "na", "tbd", "-" or "?" fails (L1 to L3). Only the builder's own list may say "none" | `ideation.py check` | enforced |
| The critic judged every idea and added none | `ideation.py check` | enforced |
| Every finalist has a case against it (L5) | `ideation.py check` | enforced |
| A lock has every document and no empty field | `ideation.py check --lock` | enforced |
| Generators run in fresh contexts | separate subagents | advisory, weaker on a host without them |
| The agents invent no problem; the timebox ends in a decision; score and lock decisions are asked in rounds of at most 4 questions, recommendation first | this file | advisory |

## Reference map

| Read | When |
|---|---|
| `references/divergence.md` | before writing the generators' briefs |
| `references/past-winners.md` | prep, when the track brief names the event |
| `references/library-bank.md` | prep, the leverage map, and any visual layer |
| `references/design-tools.md` | the taste board, and choosing a design tool |
| `references/expert-forge.md` | before creating a field expert |
| `templates/` | each step names its template; copy it, fill it, save it in `.product-studio/ideation/` |
