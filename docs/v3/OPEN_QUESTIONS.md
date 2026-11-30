# Open questions of the v3 build

A `Q-` is something the spec did not answer or the run could not do. Each one says what was chosen for now and the act that would settle it. Dated history: a settled entry is marked, not deleted.

## Q-001 The model-backed ideation flows were not run (2026-11-30, at c575844)

- **Question:** spec §8.2 makes "the ideation flows in `evals/flows/ideation-*` pass" the gate of order 0. Each run is a paid model session (ceilings in `evals/run.py`: 40 USD for `ideation-max`, 25 USD for `ideation-pro`).
- **Chosen for now:** the flows and their graders are updated with the stack; the gate that ran is the unit suite, the validator and the anchoring test. No paid run was started without the builder.
- **Settling act:** the builder runs `python3 evals/run.py flow ideation-pro` (then `ideation-max`) and reads the summary.

## Q-002 The installer for other hosts does not copy `commands/` (2026-11-30, layer 05)

- **Question:** `scripts/install.py` copies only `skills/*`, so on Codex, OpenCode and other hosts `commands/wait-what.md` is not installed, and the reference-map row in the product-studio SKILL.md names a file that is only in the bundle checkout.
- **Chosen for now:** the command stays a plugin command at the bundle root, as decided. The SKILL.md row says where it lives. The installer is unchanged (smallest change).
- **Settling act:** the builder decides whether to move the text into `skills/product-studio/references/` (reachable everywhere) with the command pointing at it, or to teach the installer to copy `commands/`.

## Q-003 Which leverage-map rows need a licence class (2026-11-30, layer 07)

- **Question:** the slice says a row without a class fails. A `build` row has no outside licence, so should it need one?
- **Chosen for now:** only `borrow` rows are checked and listed in `docs/ATTRIBUTION.md`. `ideation.py attribution` also fails on a borrowed row with no source or "what was changed" (write "not verified" or "unchanged").
- **Settling act:** the builder says whether built components that embed borrowed data (for example a trained model) must be listed too.
