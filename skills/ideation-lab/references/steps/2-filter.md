# Step 2. Filter

**2. Filter.** Give the critic every list, the track brief, the problem bank, the library bank and `templates/gate-filter.md`. Save its answer as `gate-filter.md`, as written. Run `python3 scripts/ideation.py check` (what it enforces and what stays advisory: `references/enforced.md`): it fails when an idea has no demo sentence or no visual layer, when an idea was never judged, when the critic judged an idea no generator wrote, or when a finalist has no case against it. Four hard gates, no scoring (the critic's brief lists them). A submission requirement, such as a minimum number of partner technologies, is not a gate: it belongs to the leverage map and the scorecard.

If fewer than two ideas pass, no gate is lowered: rerun the lens the critic names, then repair near misses, then the builder decides (L6). The order and its rules are in `references/repair-round.md`.
