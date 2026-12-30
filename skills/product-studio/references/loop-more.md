# The human loop, the rest

Read before writing a report, asking with `studio.py ask` or parking a question. The part read before asking the builder anything is in `human-loop.md`. It holds: Five touchpoints, Report rhythm, Interrupt classes, Parking, Push right, The brief and Answers.

## Five touchpoints, nothing else

| Step | The builder | The agent | Done when |
|---|---|---|---|
| Frame | gives the outcome, a "done when", an example of good, then a rough idea in their own words | records them; seals the rough idea before any generator runs | one `Done when:` line a check can say no to |
| Decide | answers rounds of at most 4 questions | researches facts; asks only decisions, each with a recommendation | the decision frontier is empty; rulings stored |
| Slice | reads the slice list, keeps some slices for themselves, says "go" | cuts vertical slices, one behaviour sentence and one check each | every line has a check |
| Report | reads one report, answers at most 3 questions | writes `PASS / ISSUES / BLOCKED` with quoted proof | nothing waits on the builder |
| Accept | walks the hero flow, scores it yes or no, writes the number, approves promotion | before and after screenshots for UI that matters; metrics | the number is written down and dated |

## Report rhythm

| State | A report comes |
|---|---|
| `event` | at each checkpoint (about every 3 hours) |
| `prototype` | daily |
| `production` | after each batch, and for each release approval |

`python3 scripts/studio/land.py summary` is the report. It prints the status, quoted proof, at most 3 queued questions (production adds one per spine finding), and six numbers, computed by `python3 scripts/studio/studio.py metrics [--json]` (the one place; it reads the queue, the rulings, `runs.jsonl` and the stacking records, and writes nothing): interrupts since the last report, questions asked, median time to a ruling, auto-land rate (leaf runs the policy landed over all leaf runs in `.product-studio/runs.jsonl`, `n/a` with none; a landing a person approved is not counted again), age of the oldest stacked pull request (older than one report cycle means it was already stacked at the last report), open `Q-` items. A second line says where the time goes: median from last commit to landing, the fast loop now against the median of the last ten, and the slowest command. A number with no data says `n/a`. Below 60% auto-land on leaf slices, or with a stacked pull request older than one report, the output says "The retro must name why."

## Interrupt classes

Stop the builder between reports for one of four reasons, and no other:

1. `irreversible`: data deletion, a migration, a force push, publishing.
2. `money`: spend above the cap in the budget ledger.
3. `security`: a leaked secret, a guard bypass.
4. `critical-path`: a `Q-` on the critical path with no parallel work left in any lane.

`studio.py ask "<question>" --recommend "<what>" --why "<reason>" --proof "<path>" --on-yes "<x>" --on-no "<y>" --interrupt <class>` stops the builder now. Without `--interrupt` the same command queues the question in `.product-studio/questions.jsonl` and says it waits for the next report. A question already ruled, or already queued, is refused: never ask it again.

## Parking

A decision you cannot make and the builder has not made stops one branch, not the session. `studio.py park "<question>" --settle "<the act that would settle it>" --blocks <lane|slice>` appends a `Q-###` to `docs/agent/OPEN_QUESTIONS.md`, with the date and commit. Both flags are required. `--blocks` must name an id (`BH-###`, `DS-##`, `FX-###`, `slice-N`) or, once `.product-studio/team.json` exists, a lane; anything else is refused, because a task could not be matched against it. Task admission, with or without a team file, refuses a task that cites a blocked id, names a blocked lane or cites a path that lane owns, and names the settling act; every other lane goes on. The report lists each open `Q-` with its settling act. `studio.py park --close Q-### --answer "<text>"` closes it and stores the ruling word for word. An `A-` in the decision log is an assumption and never blocks.

## Push right

Defer every checkpoint as far as it will go. Do all the work that does not need the builder first, so a checkpoint asks once, with everything prepared: what was knowable before work was asked in the first batch.

## The brief

What reaches the builder is a brief, never raw output. Each item has four parts. Pass them with `ask`:

- the decision needed (the question);
- the recommendation and its reason (`--recommend`, `--why`);
- the proof: a link to the test, a screenshot pair, a number or a diff (`--proof`). The builder checks proof, not code (CV-2);
- what happens on each answer (`--on-yes` and `--on-no`, or `--options` for a question that is not yes or no).

`ask` refuses a question with no proof or no answers. It prints the brief: Decision, Recommend, Proof, If yes and If no. `land.py summary` and the stack message print the same shape. When `GLOSSARY.md` exists, a capitalised term it does not hold prints a note; the note never fails.

In a prototype or production, the builder may answer on the pull request or issue instead. `land.py inbox` reads the newest builder comment (owner, member or collaborator only; others are listed and ignored) on each `needs-human` item (the agent marks its own comments with `<!-- studio:agent -->`). A plain yes prints `land.py approved <n>`, which only the person runs; a hedge is not an approval, so ask once more with yes or no as a comment; a change request becomes a fix task. It never merges on a comment and never waits.

## Answers

Store each answer word for word with `studio.py rule`. With `--approval` the answer is read three ways:

- yes: "yes", "approve", "go", "ship it", "lgtm", said alone. Approved.
- no: "no", "reject", "stop", said alone. Not approved, and a ruling: it is never asked again.
- hedged: anything else, such as "looks fine", "I guess" or "probably". Not approved, and asked once more with a plain yes or no.
