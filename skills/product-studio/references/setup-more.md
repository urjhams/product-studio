# Setup, the rest

Read at the section of `setup.md` or `setup-write.md` that names it.

## Search tool

If the user names a search server that is not connected:

- Show the command that adds it at project scope, for example `claude mcp add --scope project --transport http tavily https://mcp.tavily.com/mcp/`, and say that the command comes from the vendor's page and should be checked there.
- Do not run it. Adding an MCP server is the user's action.
- Record the built-in tool for now. Switch later with `python3 scripts/studio/studio.py set research=<server>`.

How the choice is enforced: the `guard_search` hook blocks the built-in search when the project's server is configured on the machine, and lets it through when it is not. Research agents get the project's tools in their `tools` line. Label: `ci-enforced` in Claude Code, `advisory` elsewhere. The built-in search is the default, and it is always the fallback: when the project's search server is not in a session, that session uses the built-in tool and says so.

## Event: the day before

In an empty repository, `python3 scripts/studio.py --dir <project> prepare --event --partners a,b,c` writes the project file, `env.example` with one key name per partner, `scripts/studio/check_keys.py` and prints a dry run of the gate. It refuses when product code exists, and it makes no network call. Every check in `check_keys.py` is a stub that prints `not wired` and exits non-zero: fill in one free call per partner, then run it with the keys exported. It never prints a key. Rule: `references/event-state.md`.

## Constraints (P1-13), the rest

Detect first: `constraints init` reads the stack, test runner, linters and CI and fills the check commands it can. The file is `CONSTRAINTS.md`, a table of `id | constraint | number | check command | on_fail (block|warn)`.

| State | What you run |
|---|---|
| production | ask the four questions in one message, each with its default (coverage on new code, performance budget, accessibility, security scanning), then `constraints init --set C-1=<number> --on-fail C-1=<block\|warn> --check C-1=<command>` for what was answered. Architecture boundaries (C-5) is a row with default `warn` and no question. With no live builder: `constraints init --floor` applies the defaults and parks one `Q-` per unanswered question |

`constraints init` writes a number only with a check command. A default it cannot check for the stack is written as `not set` (and `--floor` parks a `Q-`); `--set` needs a `--check` with it, or the number `none`: the builder's ruling that the row has no bar. `--force` keeps every row the call does not name. In production, `promote` and `release` stop while a `block` row is `not set`. `constraints check` runs each command and prints pass, warn or block. A row with no number and no command is unchecked, a note. A row with a number and no command fails the check: `no check for <id>: add its check command or remove the number`. `land.py` puts the result in the merge facts: a block or a number with no check is a floor reason, a warn is a note. Commit the file; a later change to it is a spine change.

## Changing an answer later

An event does not carry production machinery. Lint ratchets, CI ladders and release steps are `off` until the state is `production`. Changing the state is a decision (`studio.py set state=production`), and it makes one audit round due so the new bar is applied to what already exists.

`python3 scripts/studio/studio.py set state=<state>`, `plan=<plan>`, `research=<tool>`, `design=<tool>`. Each change is a decision: record it with `decide --supersedes <id>`. A state change makes one audit round due.

## Why a pin

Why a pin and not an always-loaded skill: `AGENTS.md` is read by Claude Code, Codex and OpenCode at the start of every session, and it costs context on every request, so it holds only the few facts every session needs. The procedures stay in skills, which load when used. The rules that must hold are hooks and permission rules, because a line of prose is context, not enforcement. There is no on and off switch: to turn the pin off, run `studio.py pin --remove`.
