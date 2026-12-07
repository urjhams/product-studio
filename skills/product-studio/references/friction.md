# Friction

What to do when something is blocked, and how a repeated block becomes a rule, a hook or a setting, so the same workaround is not needed twice.

## The rule

A block has a reason. Read it. The first time, fix the command or take the path the message names. The second time the same thing is blocked, stop working around it: the project is missing a rule, and adding it is the task.

1. `python3 scripts/studio/studio.py friction` lists every block that happened more than once, with the kind of fix it deserves.
2. Pick the fix from the table below. Ask the builder before anything that widens a permission.
3. Record it: `studio.py decide "<the fix>" --why "blocked <n> times: <reason>"`.

| The block | The fix | Who decides |
|---|---|---|
| A permission prompt for a read-only command, again and again | an allow rule in `.claude/settings.json` (the report names the candidate) | the builder: one yes |
| A prompt for a command that changes things | usually none: the prompt is doing its job. A project script can wrap the safe form | the builder |
| One of this project's hooks blocked honest work | fix the hook's rule and add the case to its test | the agent, in a pull request a person lands (hooks are a sensitive path) |
| The same command shape fails every time (quoting, paths, a chain) | a line in the pinned block or the lane's brief | the agent |
| A tool is missing or a server will not connect | record it, use the fallback, tell the builder once | the agent |
| A page or an API refuses (403, needs JavaScript, rate limit) | a source rule in the research brief | the agent |

Where the log comes from: the `friction_log` hook writes one line to `.product-studio/friction.jsonl` for every permission prompt, every auto-mode denial and every failed tool call, and each guard hook logs its own blocks. Label: `ci-enforced` in Claude Code. On other hosts, write the line by hand when something is blocked twice.

## Blocks already known

These came from real sessions. They are in the pinned block or the generated briefs, so a new project starts without them.

| What happened | Rule that prevents it |
|---|---|
| In a session isolated in a git worktree, a chained command (`cd dir && tool ...`) was refused as too complex to verify, and returned nothing | One command per call. Absolute paths or `git -C <dir>`. No `cd a && b` chains, no loops in one line |
| A refused command came back as empty output, and the next step trusted it | Empty output from a command that should print is a failure. Read the error before going on |
| zsh expanded `?` in a URL or an API path and the command died with "no matches found" | Quote any argument containing `?`, `*` or `[` |
| A field name guessed for `gh ... --json` did not exist | Ask the tool what it has (the error lists the fields), or use `gh api` and read the response |
| Pages refused a fetch (403, a login wall, content built by JavaScript) | Use the raw file, the publisher's API or an open index instead. Say the source is secondary. Never cite a page that was not opened |
| With agent teams on, every subagent given a name started as a background teammate, and its result never came back inline | Name a subagent only when a teammate is wanted. Otherwise spawn it unnamed, or expect to collect its result from a file |
| Skills installed as links to a working copy went live in every session while half built | Develop in a worktree and load it with `claude --plugin-dir`. Install releases from the marketplace |
| Auto mode refused to merge a pull request no person had approved | Merges go through `scripts/studio/land.py`, which is the one pre-approved command. See `review-loop` |
| A setting changed a value's type (`true` meant as a command became a boolean) | Commands are text. `studio.py set` keeps any `*_cmd` value as written |
| A harmless command was refused because of one word in it (a subcommand named `eval` was read as the shell builtin) | Put the command in a script in the repository and run the script. Say that you did, and why |
| A test command left a tracked file changed, and the next landing saw a dirty tree | Generated files are ignored by git, not tracked. `land.py` names the changed files: commit or restore them |
| A page of the host's own documentation was not in the local copy, and a field name was guessed | Fetch the page and read the field's name before relying on it |

## The retro

In production, `python3 scripts/studio/studio.py retro --due` runs once at the start of a session. It counts the session and answers about 1 in 5; the first session after logged friction goes first, else the fifth. In an event or a prototype it prints "one retro, at graduate", and `graduate` runs it.

A retro reads `friction.jsonl`, the human-load numbers and the gate history, and looks at navigation, missing checks, standards, instruction-file bloat, tool economy and information access. It makes one change at most: add a mechanism, move prose into a check, or remove one. Record it with `studio.py decide ... --why "<the failure it answers>"`, then `studio.py retro --done <D- id> --change add|move|remove`. A second change in the same checkpoint is refused. Notes go in `docs/agent/notes/` (`studio.py note`); a change to one is a new note with `--supersedes N-###`. Coding standards live in `docs/agent/CODING_STANDARDS.md`, which the lenses read; `AGENTS.md` and the pinned block hold pointers only.

## Self-patch and consolidation (production)

A failure that recurs is fixed in the project's own loop through a pull request, never in place. `studio.py retro --patch "<what>" --answers "<failure>"` prints the branch name and the pull request body (it edits nothing) and refuses unless the failure appears at least twice in `friction.jsonl` or the run trace. The change touches `.claude/**`, `scripts/studio/**` or the product-studio bundle, which are always sensitive paths: under every merge policy it is stacked for the builder, and `land.py commit` refuses it. Answers: a patch made in place edits the files that gate every later change, with no review.

`studio.py consolidate` is the weekly pass over `docs/agent/notes/`, the decision log and `docs/learning/records/`. It flags and fixes nothing: an id cited after it was superseded, a note no other file links to, two open decisions with the same lanes and near-identical titles, a relative date word (today, yesterday, currently). Contradictions need meaning, so it prints a brief for one agent. Fix a flag with a new dated note or `decide --supersedes`. For the host's own memory, use the host's memory consolidation if the installed version has it (not verified here).

## Mechanisms that answer nothing

A convenience hook, lens, agent or rule stays only while it answers an observed failure; a safety one stays on a named threat. Each names it in `answers` in its `module.json`, as "seen in a project", "seen in the bundle" or "seen elsewhere" (an outside source); `validate_bundle.py --ledger` lists the convenience ones with no observed use, and the README shows the list. A prose rule broken once moves up into a check. A convenience mechanism whose failure has not recurred is removed at the retro.

## What is never a fix

- Turning a guard off to get one command through.
- Editing a hook, a verdict or the merge policy to make a merge pass.
- An allow rule for a command that deletes, force-pushes, merges or installs.
- Retrying the same command with small variations until one slips through.
