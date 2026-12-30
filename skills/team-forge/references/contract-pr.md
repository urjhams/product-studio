# The contract pull request of a phase

One pull request, one ruling: the behaviours, the contracts and the `BH-` tests of a whole phase, before any lane builds. After it, a lane that builds a behaviour lands without a person. Failure it answers: every new `BH-` test waited for its own ruling, so a phase had as many stops as tests (D-095).

## What it holds

1. The phase's entries in `docs/agent/BEHAVIORS.md` and what the lanes share in `docs/agent/CONTRACTS.md`, each invariant with its test and its planted bug (`references/invariants.md`).
2. One test for each behaviour, with the id in its name (`test_BH_012_empty_state`, `it("BH-012 empty state")`). It asserts the result a person can see. Import what is not built inside the test, so that the file still loads.
3. `docs/agent/waiting-tests.txt`: the id of each behaviour that is not built, one per line, nothing else.
4. The reader below, in the first contract pull request of the project.

It is a spine change, so `land.py` stacks it for the builder. Give the lead's plan for it effort `high`: a wrong contract costs every lane. Then open the lanes.

## Rules

- A listed test runs in the full suite and must fail. It is red and expected, never skipped there. When it passes while listed, the run fails.
- The fast loop and an area's suite leave it out: put `STUDIO_WAITING=skip` in front of `testing.fast_cmd` and of each area's command, never of `gates.test_cmd`. The proof below runs it whatever the command says (`STUDIO_PROOF`). So a test that already passes and is still listed shows in the full suite, not before.
- The change that builds a behaviour takes its id off the list and touches no `BH-` test, no fixture and no test setup or test configuration. `land.py` proves it with the tests as they were before the change: the loop passes, and with the id back on the list it fails and names the test. A change that must also edit an existing test is not proved: it waits for a person. Then it is a leaf or a taste change.
- Adding an id, changing a `BH-` test, or changing a file that names the list is spine, as before.
- Nothing is promoted while an id waits. A behaviour the phase drops is a new contract pull request.
- The list belongs to no lane: each lane removes its own lines. Two lanes that remove lines next to each other can conflict: merge the integration branch and take both removals.
- Slices stay vertical: a lane builds one behaviour through every layer, not one layer for all of them.

## The reader: pytest

In `conftest.py` at the repository root:

```python
import os
import re
from pathlib import Path

import pytest

WAITING = Path(__file__).parent / "docs/agent/waiting-tests.txt"


def pytest_collection_modifyitems(items):
    waiting = set(WAITING.read_text().split()) if WAITING.is_file() else set()
    skip = os.environ.get("STUDIO_WAITING") == "skip" and "STUDIO_PROOF" not in os.environ
    for item in items:
        if waiting & {f"BH-{number}" for number in re.findall(r"BH[-_]?(\d{3})(?!\d)", item.name)}:
            mark = pytest.mark.skip if skip else pytest.mark.xfail(strict=True)
            item.add_marker(mark(reason="on the waiting list"))
```

## The reader: Vitest

In a file named under `test.setupFiles`:

```ts
import { existsSync, readFileSync } from "node:fs";
import { beforeEach } from "vitest";

const list = "docs/agent/waiting-tests.txt";
const skip = process.env.STUDIO_WAITING === "skip" && !process.env.STUDIO_PROOF;
const waiting = new Set(existsSync(list) ? readFileSync(list, "utf8").split(/\s+/).filter(Boolean) : []);

beforeEach(({ task, skip: leave }) => {
  const ids = [...task.name.matchAll(/BH[-_]?(\d{3})(?!\d)/g)].map((found) => `BH-${found[1]}`);
  if (!ids.some((id) => waiting.has(id))) return;
  if (skip) leave("on the waiting list");
  task.fails = true;
});
```

## Another runner

Write the same reader once: read the list in the test setup and mark each listed test as an expected failure that fails the run when it passes (Swift Testing: `withKnownIssue`; XCTest: `XCTExpectFailure`, strict by default). Skip them instead when `STUDIO_WAITING` is `skip` and `STUDIO_PROOF` is not set. The run must print the test's name when a listed one passes. A runner that has no expected failure cannot use the list: there, each behaviour's test lands with its code and waits for its own ruling.
