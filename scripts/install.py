#!/usr/bin/env python3
"""Install the Product Studio skills on a host that is not using the Claude Code plugin.

  install.py --target agents              ~/.agents/skills, read by Codex and OpenCode
  install.py --target opencode            ~/.config/opencode/skills
  install.py --target claude-code         ~/.claude/skills, for Claude Code without the plugin
  install.py --target project --destination <repo>/.agents/skills
  install.py --target agents --uninstall

The five skills are installed side by side, because they reach each other through ../<skill>/.
In Claude Code, prefer the plugin: it also registers the ideation agents and the session hook.
Nothing is overwritten: an existing skill of the same name stops the install.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("product-studio", "ideation-lab", "team-forge", "review-loop", "graduate")
TARGETS = {
    "agents": Path.home() / ".agents" / "skills",
    "opencode": Path.home() / ".config" / "opencode" / "skills",
    "claude-code": Path.home() / ".claude" / "skills",
    "project": None,
}
MARKER = ".product-studio-bundle"  # written into each installed copy, so an uninstall removes only what this script put there


def ours(installed: Path) -> bool:
    if installed.is_symlink():
        return installed.resolve() == (ROOT / "skills" / installed.name).resolve()
    return (installed / MARKER).is_file()


def remove(path: Path) -> None:
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path, ignore_errors=True)


def install_one(source: Path, installed: Path, symlink: bool, made: list[Path]) -> None:
    if symlink:
        installed.symlink_to(source, target_is_directory=True)
        made.append(installed)
        return
    staging = installed.with_name(f".{installed.name}.installing")
    remove(staging)  # left over from a run that was killed
    made.append(staging)
    shutil.copytree(source, staging, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (staging / MARKER).write_text("Installed by Product Studio's scripts/install.py. Safe to remove with --uninstall.\n")
    staging.rename(installed)  # the marker is already inside, so the folder is never seen without it
    made[-1] = installed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", choices=sorted(TARGETS), required=True)
    parser.add_argument("--destination", type=Path, help="a skills directory; required with --target project")
    parser.add_argument("--symlink", action="store_true", help="link to this checkout so edits here are live there")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    destination = args.destination or TARGETS[args.target]
    if destination is None:
        parser.error("--target project needs --destination <repo>/.agents/skills")
    destination = destination.expanduser()
    if args.uninstall:
        for name in SKILLS:
            installed = destination / name
            if not (installed.exists() or installed.is_symlink()):
                continue
            if not ours(installed):
                print(f"kept {installed}: this script did not install it")
            elif args.dry_run:
                print(f"would remove {installed}")
            elif installed.is_symlink():
                installed.unlink()
                print(f"removed {installed}")
            else:
                shutil.rmtree(installed)
                print(f"removed {installed}")
        return 0
    taken = [destination / name for name in SKILLS if (destination / name).exists() or (destination / name).is_symlink()]
    if taken:
        print("error: these exist already, nothing was installed: " + ", ".join(str(path) for path in taken))
        print("Uninstall them first (--uninstall removes only what this script installed).")
        return 2
    if args.dry_run:
        for name in SKILLS:
            print(f"would install {destination / name}")
        return 0
    destination.mkdir(parents=True, exist_ok=True)
    made: list[Path] = []
    try:
        for name in SKILLS:
            install_one(ROOT / "skills" / name, destination / name, args.symlink, made)
            print(f"installed {destination / name}")
    except (OSError, shutil.Error) as error:
        for path in reversed(made):  # a half install would block both a second run and --uninstall
            remove(path)
        print(f"error: install failed, everything this run created was removed: {error}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
