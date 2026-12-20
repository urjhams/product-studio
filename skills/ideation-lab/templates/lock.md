# Lock

This file records the one decision that ends ideation and starts the build.
<!-- Filled at the end of ideation by the builder, once the timebox ends (L6). -->
<!-- After lock, reopen only if the spike fails. team-forge reads the Handoff section next. -->
<!-- Leave the spike Result as "not run yet". The result goes in leverage-map.md, Spike, Result: a change to this file is the builder's. -->

## Decision

- Idea in one sentence: <sentence>
- Idea ID: <its ID in the gate filter, such as user-pain-2>
- Overruled gate: <none. Only the builder can overrule an idea gate: then name the gate and their reason here>
- Project state: <event | prototype | production>
- Track: <track, or "the validation question" in the prototype state>
<!-- Prototype state: add six more lines here, all required by `ideation.py check --lock`:
- Validation question: the one question real users will answer, and who the testers are
- Kill metric: the number that ends the prototype, with its target
- Measured by: <what is recorded, where it is written, who reads it, such as "one row per tester in docs/validation.md, written by me while they use it">
- Return reason: <why a tester comes back a second time>
- Deletion test: <what stops working if it is removed>
- First value within: <N> seconds
Production state: add the last line only. N is the seconds from first launch to visible value; BH-001 in completion-bar.md repeats it.
Joining a team that already chose its idea (an adopted lock): replace the Idea ID and Overruled gate lines with
- Adopted from: <the team's plan, a file or a link>
and add a section "## My part" with four lines, all required by `ideation.py check --lock`:
- I deliver: <what this builder hands over, such as the chat UI wired to the agent>
- I use from others: <what the part needs from teammates>
- Contract: <where the shapes at the boundary are written, or "none, I own both sides">
- Contract owner: <who changes the contract>
An adopted lock needs live-demo.md and completion-bar.md, and no scorecard, leverage map or taste board.
Any state, optional: - Distribution: closed source | open source | not distributed
Absent means closed source and distributed: a copyleft asset then blocks `studio.py licences` in production unless the builder lands, one line per asset (it counts once it is on the integration branch):
- Licence exception: <asset>: <reason>   (the asset is the library when the row names one, else the component)
Any state, optional, two or three yes/no statements a reviewer can answer, like the taste board's:
- Genre: <name or none>
  - Every screen offers one action.
  - <second statement> -->

## Why this one

<Three lines at most: lived problem (N1), track fit (N2), the visible moment (N3).>

## Kill criteria

- <observable condition that reopens the decision>

## Spike

- What: <experiment>
- Pass rule: <copied from leverage-map.md, unchanged>
- Result: not run yet

## Slice scope (N4)

| In | Out |
|---|---|
| <flow and states in the slice> | <features cut> |

## Time allocation

Default: 60% build, 15% eval, 25% demo polish and rehearsal.

| Part | Share | Hours |
|---|---|---|
| Build | <60%> | <h> |
| Eval | <15%> | <h> |
| Demo polish and rehearsal | <25%> | <h> |

## Side-challenge decisions

| Challenge | Compete: yes/no | What it adds to the slice |
|---|---|---|
| <name> | <yes/no> | <nothing, or one item> |

## Linked files

- Demo script: live-demo.md
- Completion bar: completion-bar.md
- Leverage map: leverage-map.md

## Handoff

team-forge reads exactly these next:

- [ ] This lock
- [ ] leverage-map.md
- [ ] completion-bar.md
- [ ] The taste board (~/.product-studio/taste-board.md)
- [ ] The roster (agents and people available)
- [ ] The time left: <hours>
