#!/usr/bin/env python3
"""TaskCompleted: a task is done only when its lane's tests pass.

Finds the lane by teammate_name (a lane's agent or name), else by the first lane that owns a path
cited in the task text. Runs the lane's test_cmd, else profile.gates.test_cmd (shell, project
root, gates.verify_timeout seconds, default 600). Blocks (exit 2) with the command and the last 40 lines of output on failure.
No team file or no test command means no-op.
"""
from __future__ import annotations

import os
import signal
import subprocess

from _common import TEAM_FILE, block, load_json, matches_any, profile, project_root, read_input


def find_lane(team: dict, name: str, text: str) -> dict:
    lanes = [lane for lane in team.get("lanes", []) if isinstance(lane, dict)]
    for lane in lanes:
        if name and name in (lane.get("agent"), lane.get("name")):
            return lane
    tokens = [t.strip("`'\".,;:()[]<>").removeprefix("./") for t in text.split()]
    for lane in lanes:
        if any(matches_any(t, lane.get("paths", [])) for t in tokens if t):
            return lane
    return {}


def main() -> None:
    data = read_input()
    root = project_root(data)
    team = load_json(root, TEAM_FILE)
    if not team:
        return
    text = f"{data.get('task_subject') or ''}\n{data.get('task_description') or ''}"
    lane = find_lane(team, str(data.get("teammate_name") or ""), text)
    gates = profile(root).get("gates", {})
    command = str(lane.get("test_cmd") or gates.get("test_cmd") or "").strip()
    if not command:
        return
    proc = subprocess.Popen(command, shell=True, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", start_new_session=True)
    timeout = int(gates.get("verify_timeout") or 600)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out = proc.communicate()[0] + f"\ntimed out after {timeout}s"
        proc.returncode = 1
    if proc.returncode != 0:
        tail = "\n".join(out.splitlines()[-40:])
        block(f"Task not complete: tests fail. Fix them, then complete the task.\nCommand: {command}\n{tail}",
              root=root, tool="TaskCompleted", key=command, event="task_done")


if __name__ == "__main__":
    main()
