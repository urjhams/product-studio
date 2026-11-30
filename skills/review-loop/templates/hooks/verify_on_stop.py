#!/usr/bin/env python3
"""Stop and SubagentStop: do not let a turn end on code that fails its tests.

Runs the citation check (when `gates.citations` is `all` and the script is installed), then `gates.build_cmd` then `gates.test_cmd` (shell, project root, `gates.verify_timeout`
seconds, default 600) and blocks with the output tail on failure. Skips when `stop_hook_active`
is set, the gate is off, no test command exists, only .md files changed, or the working tree
fingerprint (HEAD + status + diff + untracked file contents) already passed. Paths under .product-studio/ are ignored.
The last pass is kept in <git common dir>/studio/verify.json.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
from pathlib import Path

from _common import block, profile, project_root, read_input

SCOPE = ["--", ".", ":(exclude).product-studio"]


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def run(command: str, root: Path, timeout: int) -> tuple[bool, str]:
    proc = subprocess.Popen(command, shell=True, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode == 0, out
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
        return False, f"{out}\ntimed out after {timeout}s"


def main() -> None:
    data = read_input()
    root = project_root(data)
    gates = profile(root).get("gates", {})
    test_cmd = str(gates.get("test_cmd") or "").strip()
    if data.get("stop_hook_active") or not gates.get("verify_on_stop") or not test_cmd:
        return
    head = git(root, "rev-parse", "HEAD").strip()
    status = git(root, "status", "--porcelain", "-uall", *SCOPE)
    paths = [line[3:].split(" -> ")[-1] for line in status.splitlines()]
    paths += git(root, "diff", "--name-only", "HEAD", *SCOPE).splitlines()
    state_file = Path(root, git(root, "rev-parse", "--git-common-dir").strip() or ".git") / "studio" / "verify.json"
    try:
        last = json.loads(state_file.read_text())
    except (OSError, ValueError):
        last = {}
    if (paths and all(p.endswith(".md") for p in paths)) or (not paths and last.get("head") == head):
        return
    digest = hashlib.sha256((head + status + git(root, "diff", "HEAD", *SCOPE)).encode())
    for name in git(root, "ls-files", "-o", "--exclude-standard", *SCOPE).splitlines():  # diff HEAD misses new files
        try:
            digest.update((root / name).read_bytes()[:1_000_000])
        except OSError:
            pass
    fingerprint = digest.hexdigest()
    if last.get("fingerprint") == fingerprint:
        return
    timeout = int(gates.get("verify_timeout") or 600)
    citations = f"{shlex.quote(sys.executable)} scripts/studio/citation_check.py"
    check = citations if gates.get("citations") == "all" and (root / "scripts/studio/citation_check.py").is_file() else ""
    # Production: a test that reads a private data path fails the gate (spec P2-15).
    private = f"{shlex.quote(sys.executable)} scripts/studio/studio.py private-check"
    guard = (profile(root).get("isolation") or {}).get("private_guard") == "always" and (root / "scripts/studio/studio.py").is_file()
    for command in (check, private if guard else "", str(gates.get("build_cmd") or "").strip(), test_cmd):
        if not command:
            continue
        ok, out = run(command, root, timeout)
        if not ok:
            tail = "\n".join(out.splitlines()[-40:])
            block(f"Verification failed. Fix it before stopping.\nCommand: {command}\n{tail}",
                  root=root, tool=str(data.get("hook_event_name") or "Stop"), key=command, event="verify_on_stop")
    state_file.parent.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    state_file.write_text(json.dumps({"fingerprint": fingerprint, "head": head, "at": stamp}))


if __name__ == "__main__":
    main()
