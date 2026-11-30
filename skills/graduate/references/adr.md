# Architecture decision records

When a decision needs an ADR, what it contains, and how it ages, for use by the `graduate` skill.

## When an ADR is required

Write one when any of these is true:

- A new dependency (framework, library, service) enters the project.
- A new boundary is drawn (module split, service split, API style).
- A plausible alternative is rejected, not only an obviously wrong one.
- The stack or the model changes.
- The decision would be expensive to reverse (data model, auth, hosting).

Otherwise a code comment or a line in `docs/agent/DECISIONS.md` is enough.

## Where it lives

- The ADR is `docs/decisions/NNN-<slug>.md`, numbered in sequence from 001.
- Each ADR is also one `D-###` line in `docs/agent/DECISIONS.md`, added with `python3 scripts/studio/studio.py decide`. The line links the file; it does not restate the reasoning.
- If the repository already has an ADR convention (an existing directory, numbering or headings), match it and note the mapping in the `D-###` line.

## Format

Start from `templates/ADR.md`. Fields:

| Field | Content |
|---|---|
| Status | Proposed, Accepted, Superseded by NNN, or Deprecated |
| Date | The day it was decided |
| Context | What forced the choice: requirements, constraints, evidence from the architecture review |
| Decision | One or two plain sentences |
| Alternatives considered | Each with pros, cons, why rejected, and a source |
| Consequences | What this commits the project to, including costs and doors closed |
| Revisit trigger | The observable event that reopens the decision |

## Sources on alternatives

Every alternative carries a source: documentation, a release note, a licence page, a benchmark or a measurement in this repository. Write the URL or path and the access date (`accessed <date>`). An alternative with no source is marked "not verified" and cannot be the reason for rejection.

## Lifecycle

- Never delete an ADR. It records why the current shape is not the first one tried.
- To change a decision, write a new ADR that supersedes the old one. Set the old Status to point at the new number and leave its text intact.
- A `revisit trigger` that fires means a new ADR, not an edit.

## Do not

- Write an ADR for a taste choice with no cost to reverse.
- Cite a source you did not open. Write "not verified" instead.
