"""Run a command with a terminal of its own, as the builder's shell has: `studio.py delegate on` reads a word from it."""
from __future__ import annotations

import os
import pty
import subprocess


def run_in_terminal(argv: list[str], cwd, env=None, answer: str = "delegate") -> subprocess.CompletedProcess[str]:
    """The command's exit code and everything it wrote, as both stdout and stderr."""
    pid, master = pty.fork()
    if pid == 0:  # the child: its controlling terminal is the new one
        try:
            os.chdir(cwd)
            os.execvpe(argv[0], argv, dict(env or os.environ))
        finally:
            os._exit(127)
    os.write(master, f"{answer}\n".encode())
    seen = b""
    while True:
        try:
            chunk = os.read(master, 4096)
        except OSError:  # Linux says so once the child is gone
            break
        if not chunk:
            break
        seen += chunk
    os.close(master)
    code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    out = seen.decode(errors="replace").replace("\r\n", "\n")
    return subprocess.CompletedProcess(argv, code, out, out)
