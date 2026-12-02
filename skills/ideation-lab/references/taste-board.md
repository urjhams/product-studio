# The taste board

The taste board is the builder's quality bar, written so it can be checked: three to five apps, and for each one what exactly is good, as statements a reviewer answers with yes or no ("transitions keep spatial continuity between list and detail", not "it looks nice"), plus screenshots stored locally.

- It lives in `~/.product-studio/taste-board.md` and is reused by every project. `python3 scripts/ideation.py start --personal` creates it from the template, once the builder agrees to a file in their home directory.
- Ask the builder to fill it once. Help by asking what, where and compared to what, until each statement can be answered yes or no. A reference tool from `references/design-tools.md` can find the screens. The statements are the builder's.
- It also holds a References table: `source | what we take | tokens (colour, type, radius, motion) | verified on`. Copy the tokens from the source, never from memory. If they cannot be read, write `not verified`. `ideation.py check --lock` fails a row with no "what we take", no tokens or no date. design-polish builds a `/kit` page from these rows in hour 1.
- If it is empty when a UI decision comes up, ask the builder to fill it before any visual work is scored.

## The taste board in short

The taste board is the builder's quality bar, written as yes or no statements a reviewer can check, in `~/.product-studio/taste-board.md`, reused by every project. If it is empty when a UI decision comes up, ask the builder to fill it before any visual work is scored. `ideation.py check --lock` fails a References row with no "what we take", tokens or date.
