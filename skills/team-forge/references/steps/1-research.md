# Step 1. Research before generating

This step is required. The mechanisms below are young and change between versions.

1. **The host.** Run `claude --version`. Check whether agent teams are on (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` in the environment or in settings) and whether dynamic workflows are available in this session. Read `references/mechanisms.md` for the limits that were verified, and check anything this plan depends on against the current documentation. On a host that is not Claude Code, only subagents or separate sessions apply, and the hooks are advisory.
2. **The repository.** Find the stack, the test command, the build command, the formatter, whether CI exists, the default branch, and whether the integration branch exists. Set what you find: `python3 scripts/studio/studio.py set "profile.gates.test_cmd=<cmd>" "profile.gates.build_cmd=<cmd>" "profile.gates.format_cmd=<cmd> {file}"`.
3. **Tools.** `python3 scripts/studio/studio.py discover --write`. Never install anything to make a plan work: name it and ask.
4. **Record it**: `studio.py decide "<what was found and chosen>" --why "<evidence>"`.
