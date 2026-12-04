# Step 2. Plan the lanes

A lane is a slice of the work with one owner and its own files.

- Cut lanes from the leverage map (what is built), the completion bar (the states of the hero flow) and the live demo steps. A borrowed component is a task inside a lane, not a lane.
- **No two lanes own the same files.** An owned path is one exact file or a whole directory (`dir/**`). A shared file, such as a dependency manifest or the project file, belongs to exactly one lane, usually the lead's.
- **The design-polish lane starts at hour 0.** It owns the visual layer, the completion bar and the live demo path, with the project's design tool, and with the `design-taste-frontend` skill whenever the session has it. It is not a last-day pass.
- **Spike first.** Start with one or two agents on the riskiest assumption from the lock. The pass rule is written before the spike runs. Its result goes in `leverage-map.md`, never in lock.md. Fan out only after it passes.
- **Time allocation** from the lock, as clock times: 60% build, 15% eval, 25% demo polish and rehearsal by default.
- **Task admission**: which step of the live demo does this task improve? If none, it goes to the backlog.
- **People.** With people on the roster, read `references/roles.md`, section "A team of people", before cutting lanes.

Write the plan to `.product-studio/team.json`, in the format in `references/plan-and-hooks.md`, section "The plan file". The scripts and the hooks read this file.
