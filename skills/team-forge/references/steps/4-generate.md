# Step 4. Generate

Run these in order, from the project root. Each one fills its templates from the project file, never overwrites a file it did not write, and can be run again after a change.

If a command stops with "cannot write" on a path under `.claude/`, the host or its sandbox protects that folder. Do not generate the files somewhere else and do not copy them in by another route: give the builder the exact command to run in their own terminal, and go on with what does not depend on it.

A lane name is lower-case letters, digits and hyphens: the lane step puts it into file paths. The plan check validates the lane names and the owned paths, so it runs as soon as the team module is installed, before any lane is scaffolded.

```sh
python3 ../product-studio/scripts/scaffold.py --dest . --module ../review-loop/templates
python3 ../product-studio/scripts/scaffold.py --dest . --module templates
python3 scripts/studio/team_check.py
# once per lane an agent builds:
python3 ../product-studio/scripts/scaffold.py --dest . --module templates/lane --set LANE=<name>
# the final check:
python3 scripts/studio/team_check.py
```

What each command generates is in `references/plan-and-hooks.md`, section "What is generated".

The roles, each with its model tier and effort, are in `references/roles.md`, section "Roles": read it before writing a brief.

Then fill what a script cannot: the tables in `TEAM.md` (lanes, parallelism, checkpoints as dates with clock times, time allocation), the contracts with their fixtures, and the behaviors from the completion bar. Run `python3 scripts/studio/team_check.py` again: it also checks that `TEAM.md` lists the same lanes as the plan.

**One approval for a phase.** Before a lane builds, open one pull request with the behaviors, the contracts and the `BH-` tests of the whole phase, and list the ids that are not built yet: `references/contract-pr.md`, read before writing the first `BH-` test.

The hooks and settings to generate are in `references/plan-and-hooks.md`, section "Hooks and settings".

The generated agents, hooks and settings reach the integration branch through a pull request the builder approves, as in `../review-loop/SKILL.md` ("Install, once per project").
