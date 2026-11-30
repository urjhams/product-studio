<!-- Evidence file for docs/research/2026-11-skillset-research.md. Produced on 2026-11-29 by a research subagent (Claude Sonnet) reading the sources it cites; quotes are verbatim, line numbers refer to the docs as fetched that day. Kept as collected: check a claim against its source before relying on it. -->

## R1d How other agent hosts discover skills (accessed 2026-11-29)
Sources: S=https://agentskills.io/specification ; C=https://developers.openai.com/codex/skills ; CP=https://developers.openai.com/codex/plugins/build ; CA=https://developers.openai.com/codex/guides/agents-md ; CH=https://developers.openai.com/codex/hooks ; CS=https://developers.openai.com/codex/subagents ; O=https://opencode.ai/docs/skills/ ; OR=https://opencode.ai/docs/rules/ ; OA=https://opencode.ai/docs/agents/ ; OP=https://opencode.ai/docs/plugins/
### Findings
| # | Claim | Evidence | Source |
|---|---|---|---|
| 1 | Required frontmatter: name, description. Optional: license, compatibility (<=500), metadata (string map), allowed-tools (experimental) | "name Yes ... description Yes ... license No ... compatibility No Max 500 characters ... allowed-tools No ... (Experimental)" | S |
| 2 | name rules: 1-64, lowercase alnum+hyphen, no leading/trailing/double hyphen, must match parent dir | "Must not contain consecutive hyphens ( -- ) / Must match the parent directory name" | S |
| 3 | description 1-1024 chars | "Must be 1-1024 characters" | S |
| 4 | SKILL.md size: body <5000 tokens, <500 lines | "Instructions (< 5000 tokens recommended)"; "Keep your main SKILL.md under 500 lines." | S |
| 5 | Layout scripts/ references/ assets/ optional; any extra files allowed | "A skill directory may contain any files and directories beyond the required SKILL.md." | S |
| 6 | Spec: refs relative to skill root, one level deep | "use relative paths from the skill root"; "Keep file references one level deep from SKILL.md." | S |
| 7 | Codex repo discovery: .agents/skills at CWD, each parent up to repo root; user ~/.agents/skills; admin /etc/codex/skills; system bundled | "Codex scans .agents/skills in every directory from your current working directory up to the repository root." | C |
| 8 | Codex follows symlinked skill folders | "Codex supports symlinked skill folders and follows the symlink target when scanning these locations." | C |
| 9 | Codex invocation: explicit $name or /skills; implicit by description | "run /skills or type $ to mention a skill. Implicit invocation: ... when your task matches the skill description." | C |
| 10 | agents/openai.yaml optional: interface (display_name, icons...), policy.allow_implicit_invocation (default true), dependencies.tools | "allow_implicit_invocation (default: true): When false, Codex won't implicitly invoke the skill" | C |
| 11 | Codex has no per-description hard limit documented; initial skill list budget instead | "uses at most 2% of the model's context window, or 8,000 characters ... Codex shortens skill descriptions first" | C |
| 12 | Codex plugin: portable plugin.json at root (+ skills/, mcp.json); .codex-plugin/plugin.json still supported; marketplace .agents/plugins/marketplace.json | "Existing .codex-plugin/plugin.json files remain supported as a compatibility fallback."; "Portable packages discover skills from the root skills/ directory" | CP |
| 13 | Codex plugin.json minimal fields: $schema, name, version, description | '"name": "my-first-plugin", "version": "1.0.0", "description": "Reusable greeting workflow"' | CP |
| 14 | Codex reads AGENTS.md at start, 32 KiB cap | "Codex reads AGENTS.md files before doing any work."; "stops adding files once the combined size reaches the limit defined by project_doc_max_bytes (32 KiB by default)" | CA |
| 15 | Codex hooks exist (hooks.json at ~/.codex, .codex/ trusted project; events incl. SessionStart); plugin-bundled hooks only for manually installed desktop plugins | "Lifecycle hooks (manually installed Codex desktop plugins only)."; "Trusted project .codex/hooks.json" | CP, CH |
| 16 | Codex subagents + custom agents as TOML | "add standalone TOML files under ~/.codex/agents/ for personal agents or .codex/agents/ for project-scoped agents." | CS |
| 17 | OpenCode skill paths: ~/.config/opencode/skills, ~/.claude/skills, ~/.agents/skills, .opencode/skills, .claude/skills, .agents/skills (project: cwd up to fs root); plus config "skills" array and HTTP catalogs | "Global compatibility ~/.claude/skills , ~/.agents/skills Project .opencode/skills Project compatibility .claude/skills , .agents/skills" | O |
| 18 | OpenCode discovery recursive in grouping dirs, depth 6, but a skill dir is a leaf | "A directory containing SKILL.md is one skill. OpenCode does not search inside it for more skills."; "Search stops six directories below the source root." | O |
| 19 | OpenCode ID = path-derived, name only a label; kebab pattern recommended not enforced | "The file path determines the skill ID. The frontmatter name is only a display label."; "V2 currently does not enforce this pattern ... a match between name and the directory, or a maximum description length." | O |
| 20 | OpenCode invocation: model calls skill tool by id; user types @skill-id; skills without description not advertised | "To load a skill yourself, mention it in your prompt as @skill-id."; "skills without one are not advertised." | O |
| 21 | OpenCode skill permission: action "skill", resource id glob, effect allow/ask/deny, per-agent under agents.<id>.permissions | '{ "action": "skill", "resource": "internal-*", "effect": "deny" }' | O |
| 22 | OpenCode reads AGENTS.md (walks up) with CLAUDE.md fallback | "In any directory without an AGENTS.md, OpenCode reads CLAUDE.md instead." | OR |
| 23 | OpenCode custom agents (.opencode/agents/*.md, mode: subagent) and plugins (.opencode/plugins/*.ts|js) that add "tools, hooks, integrations, commands, agents" | "Create plugins that add tools, hooks, integrations, commands, agents, and other behavior." | OA, OP |
| 24 | OpenCode skill-relative paths resolve to SKILL.md dir; supporting-files sample given | "Paths written inside the skill are relative to the directory containing SKILL.md. The directory form is recommended because it gives supporting files a private base directory." | O |
### Not verified / contradicted
- Q1 nested skills: the spec has no statement about skills containing skills (grep for nested/subdirectory found only "Avoid deeply nested reference chains").
- Q2 Codex recursion INTO subdirectories of a .agents/skills dir: not stated on the docs page (only walks parent directories). Not verified; did not read openai/codex source.
- Q2 Codex description length limit: none documented beyond spec 1024; only the 2%/8,000-char list budget.
- Q4: no host (spec, Codex, OpenCode) explicitly says ../ paths to parent/sibling dirs are forbidden or allowed. Spec says refs are from skill root, one level deep. OpenCode: "private base directory". Codex: no statement. Treat self-contained as the safe assumption (inference, not a quote). Note symlinked skill folders are followed by Codex, so a symlink-based bundle layout is viable there.
- Codex hooks in plugins work only for manually installed desktop plugins (per CP); whether CLI plugins support hooks not verified.
- The OpenCode pages fetched are the "V2" docs; V1 behavior may differ (docs list "Migrate from V1").
### Implications
- Safe portable core: each skill dir with SKILL.md, name = lowercase-kebab = dir name, description <=1024 and front-loaded; body <500 lines.
- Put shared files INSIDE each skill (or duplicate/symlink); do not rely on ../../references from a skill. Reference as skill-root-relative paths.
- Don't nest skills inside a skill dir: OpenCode explicitly ignores them; spec silent. Use a flat set of sibling skill dirs (or a grouping dir, OpenCode only).
- .agents/skills is read by both Codex and OpenCode (and .claude/skills by OpenCode); shipping skills at .agents/skills/ (symlink to or from .claude/skills) covers all three.
- Claude-only frontmatter (allowed-tools, disable-model-invocation) is not interpreted equally: OpenCode ignores license/compatibility, treats allowed-tools as experimental; keep behavior-critical rules in the body.
- Codex needs separate plugin.json (portable root file, or .codex-plugin/plugin.json); Claude uses .claude-plugin/plugin.json; both can point at the same skills/ dir.
- AGENTS.md is read by Codex (32 KiB cap) and OpenCode (CLAUDE.md fallback): put cross-host always-on rules there, kept small.
- Hooks/subagents are host-specific formats (Claude hooks, Codex hooks.json + TOML agents, OpenCode TS plugins + md agents); skills must degrade gracefully without them.
