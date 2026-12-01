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

A server that is configured but fails to connect is recorded as failing. It is not offered as a choice, and it is never reported as used.

## 2. The one message of questions

Ask once, numbered, each with your guess. Skip a question the user already answered.

```text
1. State: 1) event (a deadline with judges)  2) prototype (a quick proof of concept for real users; "an MVP" means this)   Guess: <...>
2. Plan profile: 1) max  2) pro   Guess: pro unless you tell me otherwise
3. Search tool for this project: 1) built-in search (default)  2) <server found>  3) another one (name it)
4. Design tool: 1) <tool found>  2) <tool found>  3) none
```

**Search tool.** The choice applies to the whole project and is written to the project file. List every search server you actually found connected (Tavily, Exa, Brave and similar are examples, not a fixed list). The built-in search is the default, and it is always the fallback: when the project's search server is not in a session, that session uses the built-in tool and says so.

If the user names a search server that is not connected:

- Show the command that adds it at project scope, for example `claude mcp add --scope project --transport http tavily https://mcp.tavily.com/mcp/`, and say that the command comes from the vendor's page and should be checked there.
- Do not run it. Adding an MCP server is the user's action.
- Record the built-in tool for now. Switch later with `python3 scripts/studio/studio.py set research=<server>`.

How the choice is enforced: the `guard_search` hook blocks the built-in search when the project's server is configured on the machine, and lets it through when it is not. Research agents get the project's tools in their `tools` line. Label: `ci-enforced` in Claude Code, `advisory` elsewhere.

**Design tool.** Offer only tools that work in this session. A tool that needs an install or an account is named as an option to set up later, never installed. With no tool, design work is written as prompts and judged from screenshots.

**Design skills.** Look at the skills this session lists. If `design-taste-frontend` is there, say so: every design step loads it first, and so does any use of a general `design` skill. The pinned block carries this rule into later sessions.

## Event: the day before

In an empty repository, `python3 scripts/studio.py --dir <project> prepare --event --partners a,b,c` writes the project file, `env.example` with one key name per partner, `scripts/studio/check_keys.py` and prints a dry run of the gate. It refuses when product code exists, and it makes no network call. Every check in `check_keys.py` is a stub that prints `not wired` and exits non-zero: fill in one free call per partner, then run it with the keys exported. It never prints a key. Rule: `references/event-state.md`.

## 3. Write and record

```sh
python3 scripts/studio.py --dir <project> init "<name>" --state <event|prototype> --plan <max|pro> --research <builtin|server> --design <tool>
python3 scripts/studio/studio.py discover --write
python3 scripts/studio/studio.py decide "State <state>, plan profile <plan>, search <tool>, design <tool>" --why "<the user's answers, in their words>"
```

If the project has a test, build or format command, set it now so the hooks can use it:

```sh
python3 scripts/studio/studio.py set "profile.gates.test_cmd=<command>" "profile.gates.build_cmd=<command>" "profile.gates.format_cmd=<command> {file}"
```

Commit the project file. Once review-loop is installed, it lands on the integration branch with the builder's approval, and a later `studio.py set` is a change to a sensitive file that lands the same way.

## Constraints (P1-13)

Detect first: `constraints init` reads the stack, test runner, linters and CI and fills the check commands it can. The file is `CONSTRAINTS.md`, a table of `id | constraint | number | check command | on_fail (block|warn)`.

| State | What you run |
|---|---|
| event | nothing: no constraints file |
| prototype | `python3 scripts/studio/studio.py constraints init --floor`: the defaults, no question, no `Q-` |
| production | ask the four questions in one message, each with its default (coverage on new code, performance budget, accessibility, security scanning), then `constraints init --set C-1=<number> --on-fail C-1=<block\|warn> --check C-1=<command>` for what was answered. Architecture boundaries (C-5) is a row with default `warn` and no question. With no live builder: `constraints init --floor` applies the defaults and parks one `Q-` per unanswered question |

`constraints init` writes a number only with a check command. A default it cannot check for the stack is written as `not set` (and `--floor` parks a `Q-`); `--set` needs a `--check` with it, or the number `none`: the builder's ruling that the row has no bar. `--force` keeps every row the call does not name. In production, `promote` and `release` stop while a `block` row is `not set`. `constraints check` runs each command and prints pass, warn or block. A row with no number and no command is unchecked, a note. A row with a number and no command fails the check: `no check for <id>: add its check command or remove the number`. `land.py` puts the result in the merge facts: a block or a number with no check is a floor reason, a warn is a note. Commit the file; a later change to it is a spine change.

## Growth loop

In a prototype or production project, follow `references/growth-loop.md`: add the learning mission as one optional question to the setup message and write `docs/learning/MISSION.md`. An event skips it.

## 4. The pin

Offer it once, right after the project file exists. `python3 scripts/studio/studio.py pin` writes a block between two markers in `AGENTS.md` and never touches text outside them. If a `CLAUDE.md` exists it gets one line, `@AGENTS.md`, because Claude Code reads `AGENTS.md` on its own only when no `CLAUDE.md` sits beside it. Run `pin` again after any `set` to refresh the block. `pin --remove` takes it out.

## Changing an answer later

`python3 scripts/studio/studio.py set state=<state>`, `plan=<plan>`, `research=<tool>`, `design=<tool>`. Each change is a decision: record it with `decide --supersedes <id>`. A state change makes one audit round due.
