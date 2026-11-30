#!/usr/bin/env python3
"""PreToolUse on WebSearch: send research to the project's configured search provider.

Reads `capabilities.research.provider` from the project file. `builtin` or missing allows the
built-in search. A provider that is configured as an MCP server on this machine blocks the
built-in tool (exit 2) so the session uses `mcp__<provider>__*`. An unconfigured provider
allows it, because the built-in tool is always the fallback. Server names are read, never printed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from _common import PROJECT_FILE, block, load_json, project_root, read_input


def server_names(path: Path) -> set[str]:
    try:
        doc = json.loads(path.read_text())
    except (OSError, ValueError):
        return set()
    if not isinstance(doc, dict):
        return set()
    scopes = [doc.get("mcpServers")]
    projects = doc.get("projects")
    if isinstance(projects, dict):
        scopes += [p.get("mcpServers") for p in projects.values() if isinstance(p, dict)]
    return {name for scope in scopes if isinstance(scope, dict) for name in scope}


def main() -> None:
    data = read_input()
    root = project_root(data)
    provider = ((load_json(root, PROJECT_FILE).get("capabilities") or {}).get("research") or {}).get("provider")
    if not isinstance(provider, str) or provider in ("", "builtin"):
        return
    user_file = Path(os.environ.get("STUDIO_CLAUDE_JSON") or Path.home() / ".claude.json")
    if provider not in server_names(root / ".mcp.json") | server_names(user_file):
        return
    block(f"This project searches with mcp__{provider}__*. Use that tool instead of WebSearch. "
          f"If no such tool exists in this session, the {provider} server is down: tell the user, then run "
          "`python3 scripts/studio/studio.py set research=builtin` to fall back to the built-in search.",
          root=root, tool="WebSearch", key=provider, event="guard_search")


if __name__ == "__main__":
    main()
