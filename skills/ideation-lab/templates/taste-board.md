# Taste board

This file is the builder's quality bar for UI, written as checkable statements so a reviewer can compare screens against it.
<!-- Kept in ~/.product-studio/taste-board.md. Filled once by the builder, then extended over time. -->
<!-- Read by the taste lens during review and by ideation when a visual choice comes up. -->

Keep 3 to 5 apps. Write what is good as statements a reviewer can answer yes or no. Good: "transitions keep spatial continuity between list and detail". Bad: "it looks nice".

## App 1: <name>

What exactly is good:

- [ ] <checkable statement>
- [ ] <checkable statement>
- [ ] <checkable statement>

Screenshots (stored locally): <~/.product-studio/taste/app1-01.png>, <path>

## App 2: <name>

What exactly is good:

- [ ] <checkable statement>
- [ ] <checkable statement>

Screenshots (stored locally): <path>

## App 3: <name>

What exactly is good:

- [ ] <checkable statement>
- [ ] <checkable statement>

Screenshots (stored locally): <path>

## App 4 and 5 (optional)

Copy the block above.

## References

<!-- Answers: a taste board that says "like Linear" and nothing else, so each build guesses the colours, type and motion again (P2-13, the Diaphana recipes). -->

One row per reference. Copy the tokens from the source itself (its CSS, its design file, its app) and write the date you read them. A row with no "what we take" or no date fails `ideation.py check --lock`. If the tokens could not be read from the source, write `not verified` in that cell and still date the row.

| source | what we take | tokens (colour, type, radius, motion) | verified on |
|---|---|---|---|
| <url or app name> | <the one thing worth copying> | <colour #hex; type family and sizes; radius px; motion ms and easing> | <YYYY-MM-DD> |

## How the board is used

- The taste lens compares before and after screenshots of a pull request against these statements and reports each as met or not met.
- If the board is empty when a UI decision comes up, ask the builder to fill it before scoring any visual work.
- The References table is not scored. It feeds the `/kit` page (or SwiftUI preview) that design-polish builds in hour 1.
- Add a statement whenever a review finds a visual flaw the board did not name.
