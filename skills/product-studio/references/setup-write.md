# Setup, after the answers

Read after the builder answers the one message of questions in `setup.md`.

## 3. Write and record

**Plan profile.** If the user does not know, use `pro`. Never assume the large one.

```sh
python3 scripts/studio.py --dir <project> init "<name>" --state <event|prototype> --plan <max|pro> --research <builtin|server> --design <tool>
python3 scripts/studio/studio.py discover --write
python3 scripts/studio/studio.py decide "State <state>, plan profile <plan>, search <tool>, design <tool>" --why "<the user's answers, in their words>"
```

`init` also copies `studio.py` into the project as `scripts/studio/studio.py`, so later sessions and lanes need no plugin path.

If the project has a test, build or format command, set it now so the hooks can use it:

```sh
python3 scripts/studio/studio.py set "profile.gates.test_cmd=<command>" "profile.gates.build_cmd=<command>" "profile.gates.format_cmd=<command> {file}"
```

Commit the project file. Once review-loop is installed, it lands on the integration branch with the builder's approval, and a later `studio.py set` is a change to a sensitive file that lands the same way.

With no design tool, design work is written as prompts and judged from screenshots.

**Design skills.** Look at the skills this session lists. If `design-taste-frontend` is there, say so: every design step loads it first, and so does any use of a general `design` skill. The pinned block carries this rule into later sessions.

Then do Constraints (P1-13), below, and Growth loop in `setup.md`, before the pin.

## Constraints (P1-13)

| State | What you run |
|---|---|
| event | nothing: no constraints file |
| prototype | `python3 scripts/studio/studio.py constraints init --floor`: the defaults, no question, no `Q-` |

In production, and for `--set` and a number with no check command, read `references/setup-more.md`, Constraints (P1-13), the rest.

## 4. The pin

Offer it once, right after the project file exists: "Pin Product Studio in this project's AGENTS.md? It adds about 16 lines that every session reads: the state, the budget, the taste bar and the rules, and the search and design tools when they are not the defaults. 1) Pin it (recommended) 2) Not now." Then `python3 scripts/studio/studio.py pin` or `pin --decline`. Never offer it twice.

`python3 scripts/studio/studio.py pin` writes a block between two markers in `AGENTS.md` and never touches text outside them. If a `CLAUDE.md` exists it gets one line, `@AGENTS.md`, because Claude Code reads `AGENTS.md` on its own only when no `CLAUDE.md` sits beside it. Run `pin` again after any `set` to refresh the block. `pin --remove` takes it out.

Why a pin and not an always-loaded skill, and how to turn it off: `references/setup-more.md`, Why a pin.

## 5. Route

A skill that sent you to setup goes on with its own steps afterwards.

No locked idea: `ideation-lab`. A brief or a lock already exists: `team-forge`. Record it: `python3 scripts/studio/studio.py phase setup --next <skill>`.

## Event: the day before

In an empty repository, read `references/setup-more.md`, Event: the day before.

## Changing an answer later

Read `references/setup-more.md`, Changing an answer later.
