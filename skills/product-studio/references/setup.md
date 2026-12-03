# Setup

How a project is set up once: discover the tools, ask the one-time questions, write the project file, offer the pin.

## 1. Discover before asking

Run these, one command per call, and keep the output for the questions below.

| Check | Command |
|---|---|
| Host version | `claude --version` |
| MCP servers and whether they connect | `claude mcp list` |
| GitHub CLI and its extensions | `gh --version`, `gh extension list` |
| Local toolchain, project MCP file | `python3 scripts/studio.py discover` (in this skill's directory) |
| Tools in this session | read your own tool list: search, fetch, browser, design, simulator |

On a host that is not Claude Code, skip the first two and read the tool list instead.

A server that is configured but fails to connect is recorded as failing. It is not offered as a choice, and it is never reported as used. Never claim a tool was used unless a call to it succeeded.

## 2. The one message of questions

Ask once, numbered, each with your guess. Skip a question the user already answered.

```text
1. State: 1) event (a deadline with judges)  2) prototype (a quick proof of concept for real users; "an MVP" means this)   Guess: <...>
2. Plan profile: 1) max  2) pro   Guess: pro unless you tell me otherwise
3. Search tool for this project: 1) built-in search (default)  2) <server found>  3) another one (name it)
4. Design tool: 1) <tool found>  2) <tool found>  3) none
```

**State.** The state is set before any brainstorming, because it decides how much rigor everything after it carries.

**Plan profile.** If the user does not know, use `pro`. Never assume the large one.

**Search tool.** The choice applies to the whole project and is written to the project file. List every search server you actually found connected (Tavily, Exa, Brave and similar are examples, not a fixed list). The built-in search is the default, and it is always the fallback: when the project's search server is not in a session, that session uses the built-in tool and says so.

If the user names a search server that is not connected, or asks how the choice is enforced, read `references/setup-more.md`, Search tool.

**Design tool.** Offer only tools that work in this session. A tool that needs an install or an account is named as an option to set up later, never installed. With no tool, design work is written as prompts and judged from screenshots.

**Design skills.** Look at the skills this session lists. If `design-taste-frontend` is there, say so: every design step loads it first, and so does any use of a general `design` skill. The pinned block carries this rule into later sessions.

## Event: the day before

In an empty repository, read `references/setup-more.md`, Event: the day before.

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

## Constraints (P1-13)

| State | What you run |
|---|---|
| event | nothing: no constraints file |
| prototype | `python3 scripts/studio/studio.py constraints init --floor`: the defaults, no question, no `Q-` |

In production, and for `--set` and a number with no check command, read `references/setup-more.md`, Constraints (P1-13), the rest.

## Growth loop

In a prototype or production project, follow `references/growth-loop.md`: add the learning mission as one optional question to the setup message and write `docs/learning/MISSION.md`. An event skips it.

## 4. The pin

Offer it once, right after the project file exists: "Pin Product Studio in this project's AGENTS.md? It adds about 25 lines that every session reads: the state, the budget, the search tool, and which skill to use when. 1) Pin it (recommended) 2) Not now." Then `python3 scripts/studio/studio.py pin` or `pin --decline`. Never offer it twice.

`python3 scripts/studio/studio.py pin` writes a block between two markers in `AGENTS.md` and never touches text outside them. If a `CLAUDE.md` exists it gets one line, `@AGENTS.md`, because Claude Code reads `AGENTS.md` on its own only when no `CLAUDE.md` sits beside it. Run `pin` again after any `set` to refresh the block. `pin --remove` takes it out.

Why a pin and not an always-loaded skill, and how to turn it off: `references/setup-more.md`, Why a pin.

## 5. Route

No locked idea: `ideation-lab`. A brief or a lock already exists: `team-forge`. Record it: `python3 scripts/studio/studio.py phase setup --next <skill>`.

## Changing an answer later

Read `references/setup-more.md`, Changing an answer later.
