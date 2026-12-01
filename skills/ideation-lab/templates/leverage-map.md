# Leverage map

This file labels every component build or borrow, so build time goes only to the core (N5: build the core, borrow the rest).
<!-- Filled after the ceiling sheet, by the idea-completer agent, for the finalists. -->
<!-- Licence and setup time must come from a source, otherwise write "not verified". -->

## Components

| Component | Build or borrow | Library or tool | Licence | Licence class | Source | What was changed | Setup time | Works offline | Risk | Embeds |
|---|---|---|---|---|---|---|---|---|---|---|
| <component> | <build/borrow> | <name, or "none"> | <licence or "not verified"> | <permissive/attribution/NC/research-only/copyleft> | <url or path, or "not verified"> | <what we changed, or "unchanged"> | <minutes or hours> | <yes/no> | <low/med/high> | <what it embeds, each with its licence, or "none"> |

- Build only what makes the idea different. Everything else is borrowed.
- Every row needs a build or borrow label. A blank label blocks lock.
- Every borrowed row needs a licence class: `permissive`, `attribution`, `NC` (non-commercial), `research-only` or `copyleft` (the licence forces publishing the source of the app that ships it: GPL, AGPL; LGPL is not `copyleft` here, the check flags it with its obligation). `ideation.py attribution` writes `docs/ATTRIBUTION.md` from these rows and fails on a borrowed row with no class, source, "what was changed" or Embeds. Answers the failure of shipping a borrowed asset whose licence forbids it (spec P2-14).
- Embeds: what the component embeds, each with its licence, or "none". Example: Piper embeds espeak-ng, both GPL-3.0. The class of a row is the strictest among the component and what it embeds. A `copyleft` row in a closed-source distributed app fails `studio.py licences` in production unless lock.md names it in a "Licence exception" line with the builder's reason; the check also reads GPL and AGPL in the Licence and Embeds cells. Answers: shipping a component whose licence forces publishing the app's source.

## AI tier

Every AI component takes the cheapest tier that does the job, in this order: rules, OS API, OS model, small own model, cloud model. Write the tier you chose and why the tier below fails. `ideation.py check --lock` fails a row with an empty cell.

| Component | Chosen tier | Why the tier below fails |
|---|---|---|
| <component> | <rules/OS API/OS model/small own model/cloud model> | <what the cheaper tier cannot do, with a number or an example> |

- A product with no AI component deletes the placeholder row and writes `No AI component.` on its own line under the table. An empty table with no such line fails the lock.
- `rules` has no tier below: write "no tier below" and what the rules cover.

## Riskiest assumption

The assumption that kills the idea if false: <statement>
Marked for spike: <yes>

## Spike

| Field | Value |
|---|---|
| What the spike does | <smallest experiment that tests the assumption> |
| Time box | <hours> |
| Pass rule (written before the spike runs) | <observable result, with a number or a visible behavior> |
| Fail rule | <what happens on fail: reopen or kill per scorecard> |
| Result | <filled after the run: pass or fail, with evidence> |

## Notes

- Offline risk: <what breaks with no network at the demo venue>
- Borrowed pieces with unclear licence: <list or "none">
