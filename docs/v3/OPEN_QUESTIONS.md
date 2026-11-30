# Open questions of the v3 build

A `Q-` is something the spec did not answer or the run could not do. Each one says what was chosen for now and the act that would settle it. Dated history: a settled entry is marked, not deleted.

## Q-001 The model-backed ideation flows were not run (2026-11-30, at c575844)

- **Question:** spec §8.2 makes "the ideation flows in `evals/flows/ideation-*` pass" the gate of order 0. Each run is a paid model session (ceilings in `evals/run.py`: 40 USD for `ideation-max`, 25 USD for `ideation-pro`).
- **Chosen for now:** the flows and their graders are updated with the stack; the gate that ran is the unit suite, the validator and the anchoring test. No paid run was started without the builder.
- **Settling act:** the builder runs `python3 evals/run.py flow ideation-pro` (then `ideation-max`) and reads the summary.
