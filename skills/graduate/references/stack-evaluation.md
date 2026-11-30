# Stack evaluation

How to evaluate the tech stack after the MVP, so a change is justified by a failed criterion and not by preference.

## Order of work

1. **Fix the criteria and the decision rule before researching.** Write them into `REPORT.md` first. Changing them after you have seen the options is not allowed; if a criterion was missing, add it and re-score every option.
2. **Default: keep unless a criterion fails.** A stack that passes every criterion stays, whatever else exists.
3. **Research each failed or uncertain criterion** with sources and access dates.
4. **Record the outcome.** A change of stack or model needs an ADR (see `adr.md`).

## Criteria

| Criterion | Question | Evidence |
|---|---|---|
| Fit for the hero flow | Does it do what the hero flow needs without workarounds? | Code path and a run of the flow |
| Platform support and OS floor | Does it support the platforms and the lowest OS version we promise? | Official support page, access date |
| Licence | Does the licence allow our use and distribution? | Licence text, access date |
| Maintenance and release cadence | Is it maintained, and how often does it ship? | Release page or tags, access date |
| Offline needs | Does the hero flow work without a network if it must? | Test with the network off |
| Cost at 10x | What does it cost at ten times the users or data? | Price page or measurement, access date |
| Team familiarity | Can the team ship and debug it? | Who has shipped it before |
| Exit cost | What does leaving cost: data format, lock-in, rewrite size? | Count of files that touch it |

Mark each row pass, watch or fail. A "watch" needs a trigger in the ADR; only a "fail" can justify a change.

## Decision rule (write it before research)

- All pass or watch: keep.
- One fail: look for the smallest fix first (a version bump, a wrapper, a swap of one library).
- Several fails, or a fail on fit for the hero flow or on licence: a replacement may be proposed, with its exit cost and a migration size estimate.

## Research

- Prefer primary sources: documentation, release notes, licence files, the project's own issue tracker.
- Write each source as URL plus `accessed <date>`.
- If you cannot verify a claim, write "not verified". Never fill a cell from memory.
- Compare options against the same criteria, not against each other's marketing.

## Do not

- Recommend a rewrite for taste, fashion or a wish to learn something new.
- Score an option you did not research.
- Let the demo's convenience decide: a stack chosen for speed in a day is judged against the next two years.
