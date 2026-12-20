# Architecture review

How to review a hackathon or MVP codebase after the event, so the verdict rests on the code and not on the pitch.

Rule: every finding points at a file path or a measurement. A finding with neither is deleted.

## Steps

1. **Build the inventory from the code, not the README.** The README describes intent; the code is the evidence. Record each item with a path.

| Item | What to list |
|---|---|
| Entry points | App entry, server start, CLI commands, background jobs |
| Screens or routes | Every one reachable, and which are dead |
| Data model | Types or tables, where they are persisted, how they migrate |
| External calls | Every network, model, SDK or OS API call, with the file that makes it |
| Mocked versus real | Fixtures, stubbed responses, hard-coded data, canned demo paths |
| Tests | Which exist, what each asserts, what none of them cover |

2. **Find the module boundaries.** Draw the real dependency direction from imports, not the intended one. Then find where demo shortcuts leaked into the core: seeded data in production types, `if demo` branches, hard-coded keys or IDs, UI code that talks to the network directly. Cite each by file and line.

3. **Test at ten times.** For each hot path ask what breaks at ten times the data or users: unbounded lists, full-table loads, main-thread work, per-request calls with no cache, rate limits, a single writer. Prefer a measurement (a timing, a row count, a payload size) over a guess. If you cannot measure it, write "not measured" and say how.

4. **Check what is exposed.** Only when something answers outside the builder's machine: a server, a public URL, a function, a store build that calls one. Each answer is a file path or a measurement (a request and its status), or "not checked" and how to check it. Send a plain request only to the project's own deployment, never a load test.

| Ask | A finding when |
|---|---|
| Which addresses answer without signing in? | one returns or changes data that is not meant to be public |
| Does each call check who is asking, and that the record is theirs? | it checks the sign-in only, or nothing |
| What limits how often one caller can ask? | nothing does, on a sign-in or on a call that costs money |
| What stops the bill: a spending cap at each paid provider? | no cap, or a key with no limit in a client app |
| Where do the keys live? | in the client, the repository or a log |

   An open address with a paid call behind it goes into the top five risks, whatever its rank on the hero flow.

5. **Classify each part** in a keep / rewrite / throw away table. One line of evidence per row, with a file path.

| Part | Verdict | Evidence |
|---|---|---|
| `<module or path>` | keep / rewrite / throw away | `<path>`: <one line> |

   - Keep: the hero flow depends on it and it has a boundary and a test.
   - Rewrite: the idea is right and the structure is wrong. Say what is wrong.
   - Throw away: demo-only, dead or duplicated. Say what replaces it, if anything.

6. **Name the top five risks.** Rank by impact on the hero flow times likelihood. Each risk gets a file or a measurement, a first sign you would see, and a mitigation. These feed the risk list in `REPORT.md` and the first three days of the two-week plan.

## Output

The findings go into the architecture section of `REPORT.md`, and the answers of step 4 into "What is exposed". A choice that changes a boundary or adds a dependency becomes an ADR (see `adr.md`). A stack question goes to `stack-evaluation.md`.

## Do not

- Rewrite for taste. A part that works and has a boundary is kept.
- Judge a demo shortcut as a defect when it sits outside the core. Judge it only where it leaked in.
- Count lines of code as a finding. Count the thing that breaks.
