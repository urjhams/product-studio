"""A Claude Code configuration folder of the evals' own, so a model-backed run neither reads nor changes the builder's.

Claude Code keeps skill usage counts in the configuration folder (`skillUsage` in `.claude.json`); a skill a run loads
gets a count, and the counts decide which descriptions a crowded listing drops (D-054). With CLAUDE_CONFIG_DIR set to
CONFIG, every run reads and writes counts there instead (D-061). CONFIG is inside this repository's git folder, so no
worktree commits it and every worktree shares it. It needs its own sign-in, once:

  CLAUDE_CONFIG_DIR=<CONFIG> claude auth login
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMON = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=HERE, capture_output=True,
                        text=True).stdout.strip()
CONFIG = Path(COMMON or HERE.parent / ".git") / "claude-eval-config"


def env() -> dict[str, str]:
    """The environment of a run: nothing of a calling session, the evals' configuration folder."""
    keep = {"CLAUDE_CODE_OAUTH_TOKEN"}  # a token from `claude setup-token` also signs a run in, without touching any folder
    found = {k: v for k, v in os.environ.items() if k in keep or not k.startswith("CLAUDE")}
    CONFIG.mkdir(exist_ok=True)
    return found | {"CLAUDE_CONFIG_DIR": str(CONFIG)}


def usage() -> dict[str, int]:
    path = CONFIG / ".claude.json"
    doc = json.loads(path.read_text()) if path.is_file() else {}
    return {name: entry.get("usageCount", 0) for name, entry in doc.get("skillUsage", {}).items()}


def seed(counts: dict[str, int]) -> None:
    """Set the folder's skill usage to exactly these counts, used now; every other key stays."""
    path = CONFIG / ".claude.json"
    CONFIG.mkdir(exist_ok=True)
    doc = json.loads(path.read_text()) if path.is_file() else {}
    now = int(time.time() * 1000)
    doc["skillUsage"] = {name: {"usageCount": count, "lastUsedAt": now} for name, count in counts.items()}
    path.write_text(json.dumps(doc, indent=2) + "\n")


def signed_in() -> None:
    """Refuse a paid run that could not sign in, before it starts."""
    done = subprocess.run(["claude", "auth", "status"], env=env(), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    try:
        status = json.loads(done.stdout or "{}")
    except json.JSONDecodeError:
        status = {}
    if done.returncode or status.get("loggedIn") is not True:
        raise SystemExit(f"the evals' configuration folder is not signed in. Once: CLAUDE_CONFIG_DIR={CONFIG} claude auth login")
