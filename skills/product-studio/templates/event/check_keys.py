#!/usr/bin/env python3
"""Free key check for the event partners: one cheap call per partner, run the day before.

Answers: a partner key that fails on stage, found at the venue instead of the day before (Diaphana, tools/check_keys.mjs).

Each partner below is a stub that prints `not wired` and exits non-zero until you fill it in. A wired check makes one
cheap call that costs nothing (a list or a whoami endpoint, never a generation) and returns True or False.
Keys come from the environment (copy .env.example to .env and export it). A key is never printed.
The demo itself runs with zero keys: this check is for the live part only. Standard library only.
"""
from __future__ import annotations

import os
import sys

# (partner, environment variable) pairs, written by `studio.py prepare --event`.
PARTNERS: list[tuple[str, str]] = __PARTNERS__


def check_partner(partner: str, key: str) -> bool:
    """Replace the body with one cheap call for this partner, using `key`. Return True when the key works.

    Wired example (delete this comment when you do it):
        request = urllib.request.Request("https://api.example.com/v1/me", headers={"Authorization": f"Bearer {key}"})
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status == 200
    """
    raise NotImplementedError  # STUB: not wired. Fill in the call above.


def main() -> int:
    failed = 0
    for partner, variable in PARTNERS:
        key = os.environ.get(variable, "").strip()
        if not key:
            print(f"{partner}: missing ({variable} is not set)")
            failed += 1
            continue
        try:
            ok = check_partner(partner, key)
        except NotImplementedError:
            print(f"{partner}: not wired")
            failed += 1
            continue
        except Exception as error:  # noqa: BLE001 - say what failed, never the key
            print(f"{partner}: failed ({type(error).__name__})")
            failed += 1
            continue
        print(f"{partner}: {'ok' if ok else 'rejected'}")
        failed += 0 if ok else 1
    if not PARTNERS:
        print("no partners listed: run `studio.py prepare --event --partners a,b` again")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
