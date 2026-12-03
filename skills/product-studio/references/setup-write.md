# Setup, after the answers

Read after the builder answers the one message of questions in `setup.md`.

## 3. Write and record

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

Then do Constraints (P1-13) and Growth loop in `setup.md`, before the pin.

## 4. The pin

Offer it once, right after the project file exists: "Pin Product Studio in this project's AGENTS.md? It adds about 17 lines that every session reads: the state, the budget, the search tool and the rules. 1) Pin it (recommended) 2) Not now." Then `python3 scripts/studio/studio.py pin` or `pin --decline`. Never offer it twice.

`python3 scripts/studio/studio.py pin` writes a block between two markers in `AGENTS.md` and never touches text outside them. If a `CLAUDE.md` exists it gets one line, `@AGENTS.md`, because Claude Code reads `AGENTS.md` on its own only when no `CLAUDE.md` sits beside it. Run `pin` again after any `set` to refresh the block. `pin --remove` takes it out.

Why a pin and not an always-loaded skill, and how to turn it off: `references/setup-more.md`, Why a pin.

## 5. Route

A skill that sent you to setup goes on with its own steps afterwards.

No locked idea: `ideation-lab`. A brief or a lock already exists: `team-forge`. Record it: `python3 scripts/studio/studio.py phase setup --next <skill>`.
