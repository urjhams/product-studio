# Invariants a test checks

An invariant is a sentence that must hold after everything the product does: "stock is never negative", "a paid order is never edited". Written only as a sentence, everybody reads it and nothing runs it. So each one in `docs/agent/CONTRACTS.md` has an id and the name of its test (D-105):

```markdown
- Invariants:
  - INV-001: stock is never negative. Test: `test_INV_001_stock_is_never_negative`
```

The name is written as the code holds it: `INV-002 a paid order is never edited` for the JavaScript test below, `checkStockIsNeverNegative` for the Swift one.

`team_check.py` names an invariant with no test, or with no planted bug: a warning at an event and in a prototype, a failure in production. Write `none` for a contract that has no invariant.

## Which kind of test

- **Few states** (an order, a door, a subscription): start from every state, take every step the product knows, allowed and refused. Check the invariant after each one, and that a refused step changed nothing.
- **A large range of input** (amounts, text, dates): make many inputs from a fixed seed, and check the invariant after each. A fixed seed gives the same inputs every time, so a failure can be run again. Print the input in the failure.

Rules for both: call the product's own function, never a copy of its rule in the test. Use the project's test runner and add no package. When the test takes a list of states or steps, read it from the product's own type, so a new state is tested the day it is added.

## The planted bug

A test that cannot fail proves nothing. Put one bug per invariant in `docs/agent/mutants.json`, with the command that runs this test alone:

```json
{"id": "M07", "invariant": "INV-001", "file": "stock.py", "find": "if amount > held:", "replace": "if amount > held + 1:",
 "test": "python3 -m pytest -q -k INV_001"}
```

`planted_bugs.py` runs that command before and after the bug is planted: it must pass, then fail. Another test that fails does not count.

## Python

```python
import random

from stock import take


def test_INV_001_stock_is_never_negative():
    made = random.Random(20261230)
    for _ in range(2000):
        held, amount = made.randint(0, 50), made.randint(0, 60)
        left = take(held, amount)
        assert left >= 0, (held, amount, left)
        assert amount <= held or left == held, (held, amount, left)  # refused: nothing changed
```

## JavaScript and TypeScript

The language has no random numbers with a seed, so the test carries four lines that make them.

```js
import { test } from "node:test";  // or the same call of Vitest or Jest
import assert from "node:assert/strict";
import { STATES, STEPS, step } from "./order.mjs";

test("INV-002 a paid order is never edited", () => {
  for (const state of STATES)
    for (const name of STEPS) {
      const before = { state, total: 5 };
      const after = step(before, name);
      if (state === "paid") assert.equal(after.total, 5, `${state} ${name}`);
      assert.ok(STATES.includes(after.state), `${state} ${name}`);
    }
});

// For a large range: the same numbers in every run.
let seed = 20261230;
const next = (max) => (seed = (seed * 48271) % 2147483647) % (max + 1);
```

## Swift

```swift
struct Seeded: RandomNumberGenerator {  // the same numbers in every run
    var state: UInt64 = 20_261_230
    mutating func next() -> UInt64 {
        state = state &* 6_364_136_223_846_793_005 &+ 1_442_695_040_888_963_407
        return state ^ (state >> 29)
    }
}

func checkStockIsNeverNegative() {  // INV-001: the body of an @Test or an XCTestCase method
    var made = Seeded()
    for _ in 0..<2_000 {
        let held = Int.random(in: 0...50, using: &made), amount = Int.random(in: 0...60, using: &made)
        let left = take(held, amount)
        precondition(left >= 0, "\(held) \(amount) \(left)")  // #expect(...) or XCTAssert(...) in the test
    }
}
```

An enum that is `CaseIterable` gives every state and step: `for state in OrderState.allCases`.

The idea of proving a rule by walking every state comes from 100x Engineer (MIT). The text and the code here are this project's own.
