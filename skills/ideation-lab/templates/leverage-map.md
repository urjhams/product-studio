# Leverage map

This file labels every component build or borrow, so build time goes only to the core (N5: build the core, borrow the rest).
<!-- Filled after the ceiling sheet, by the idea-completer agent, for the finalists. -->
<!-- Licence and setup time must come from a source, otherwise write "not verified". -->

## Components

| Component | Build or borrow | Library or tool | Licence | Licence class | Source | What was changed | Setup time | Works offline | Risk |
|---|---|---|---|---|---|---|---|---|---|
| <component> | <build/borrow> | <name, or "none"> | <licence or "not verified"> | <permissive/attribution/NC/research-only> | <url or path, or "not verified"> | <what we changed, or "unchanged"> | <minutes or hours> | <yes/no> | <low/med/high> |

- Build only what makes the idea different. Everything else is borrowed.
- Every row needs a build or borrow label. A blank label blocks lock.
- Every borrowed row needs a licence class: `permissive`, `attribution`, `NC` (non-commercial) or `research-only`. `ideation.py attribution` writes `docs/ATTRIBUTION.md` from these rows and fails on a borrowed row with no class, source or "what was changed". Answers the failure of shipping a borrowed asset whose licence forbids it (spec P2-14).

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
