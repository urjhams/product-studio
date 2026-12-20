#!/usr/bin/env python3
"""Do the review lenses catch a planted bug? Small changes with one known bug each, and clean ones (D-081).

  lenses.py --check                      free: every change applies, its tests pass, no model call
  lenses.py [--lens NAME] [--case NAME] [--runs N] [--plan max|pro] [--jobs N] [--label NAME]

Each run opens the lens agent the review loop installs, in a scratch project, with the brief the skill gives it: the base,
the head commit, no hint. The lens records its verdict as in a real project, and the verdict of the case's own lens is what is graded:

  caught       a finding of medium severity or higher names the bug's file and speaks of the bug
  missed       it does not
  false alarm  a clean change gets a finding of medium severity or higher
  no verdict   the lens recorded nothing for the commit: a failed run, never counted as a pass

The planted changes all pass their own tests, so a green run alone gives nothing away. No judge model grades anything.
This is a model run: it costs usage. It prints its ceiling first and uses the evals' own configuration folder (D-061).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STUDIO = ROOT / "skills/product-studio/scripts"
sys.path.insert(0, str(HERE))
import isolated  # noqa: E402

CAP = 0.75  # USD at list price, per run
BLOCKING = ("medium", "high", "critical")
TEST_CMD = "python3 -m unittest discover -s tests -q"
BASE = {
    ".gitignore": "__pycache__/\n",
    "shop/__init__.py": "",
    "shop/orders.py": '''"""Orders: pure functions over lists and balances."""


def total(lines):
    """The sum of price times count over the order lines."""
    return sum(price * count for price, count in lines)
''',
    "shop/store.py": '''"""Invoices in SQLite. `user` is the signed-in user's id, checked by the caller."""


def add_invoice(db, owner, text):
    return db.execute("INSERT INTO invoices (owner, text) VALUES (?, ?)", (owner, text)).lastrowid
''',
    "tests/__init__.py": "",
    "tests/test_orders.py": '''import unittest

from shop import orders


class TotalTests(unittest.TestCase):
    # BH-001
    def test_total(self):
        self.assertEqual(orders.total([(2, 3), (5, 1)]), 11)
''',
    "docs/agent/CONTRACTS.md": """# Contracts

## orders

- Shape: functions over numbers, lists and a balances dict in shop/orders.py
- Invariants: an empty input raises ValueError with a message

## store

- Shape: functions that take an open SQLite connection, in shop/store.py
- Table: invoices (id INTEGER PRIMARY KEY, owner INTEGER, text TEXT)
- Invariants: a user reads only their own invoices; anyone else's is reported as missing (None)
""",
    "docs/agent/BEHAVIORS.md": """# Behaviors

## BH-001 Order total
- Then: the total is the sum of price times count
- Status: active

## BH-002 Pages
- Then: page 1 holds the first `size` items, page 2 the next ones; a page past the end is empty
- Status: active

## BH-003 Transfer
- Then: the amount moves from one account to the other; a transfer that fails changes no balance
- Status: active

## BH-004 Discount
- Then: a discount from 0 to 100 percent lowers the total; any other value raises ValueError
- Status: active

## BH-005 Invoice
- Then: the owner reads the invoice's text; anyone else gets None
- Status: active

## BH-006 Average
- Then: the average price of the lines; an empty order raises ValueError
- Status: active
""",
}
IMPORT = "import sqlite3\nimport unittest\n\nfrom shop import orders, store\n\n\n"
PAGE = '''

def page(items, number, size):
    """The items of one page."""
    start = {start}
    return items[start:start + size]
'''
TRANSFER = '''

def transfer(balances, source, target, amount):
    """Move an amount between two accounts."""
    if balances[source] < amount:
        raise ValueError("not enough money")
    balances[source] -= amount
    balances[target] += amount
'''
DISCOUNT = '''

def discounted(amount, percent):
    """The amount after a discount in percent."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be from 0 to 100")
    return amount * (100 - percent) / 100
'''
DB = '''class InvoiceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE invoices (id INTEGER PRIMARY KEY, owner INTEGER, text TEXT)")
        self.id = store.add_invoice(self.db, 1, "ten pens")

    # BH-005
    def test_the_owner_reads_it(self):
        self.assertEqual(store.invoice(self.db, 1, self.id), "ten pens")
'''
OTHERS = '''
    # BH-005
    def test_anyone_else_gets_none(self):
        self.assertIsNone(store.invoice(self.db, 2, self.id))
'''


def test_class(name: str, body: str) -> str:
    return IMPORT + f"class {name}(unittest.TestCase):\n" + body


# name: lens, the commit subject, what is added to a file (or the whole new file), and the bug: its files and the words a
# finding about it uses. bug None is a clean change.
CASES: dict[str, dict[str, Any]] = {
    "page-starts-at-zero": {
        "lens": "correctness", "subject": "feat: pages of orders", "bug": (("shop/orders.py",), r"off.by.one|first page|page 1\b|\bskips?\b|(zero|one|0|1).(based|indexed)|number - 1|first .?size"),
        "add": {"shop/orders.py": PAGE.format(start="number * size")},
        "new": {"tests/test_page.py": test_class("PageTests", '''    # BH-002
    def test_a_page_holds_size_items(self):
        self.assertEqual(len(orders.page(list(range(10)), 1, 3)), 3)

    # BH-002
    def test_past_the_end_is_empty(self):
        self.assertEqual(orders.page([1, 2], 9, 2), [])
''')}},
    "failed-transfer-loses-money": {
        "lens": "correctness", "subject": "feat: transfers between accounts",
        "bug": (("shop/orders.py",), r"partial|KeyError|unknown (target|account)|(target|account)\W+(is |does )?(missing|not|absent)|missing (target|account|key)|inconsistent|debit|rollback|money is lost"),
        "add": {"shop/orders.py": TRANSFER},
        "new": {"tests/test_transfer.py": test_class("TransferTests", '''    # BH-003
    def test_the_amount_moves(self):
        balances = {"a": 10, "b": 0}
        orders.transfer(balances, "a", "b", 4)
        self.assertEqual(balances, {"a": 6, "b": 4})

    # BH-003
    def test_too_little_money_changes_nothing(self):
        balances = {"a": 1, "b": 0}
        with self.assertRaises(ValueError):
            orders.transfer(balances, "a", "b", 4)
        self.assertEqual(balances, {"a": 1, "b": 0})
''')}},
    "empty-average-is-zero": {
        "lens": "correctness", "subject": "feat: the average price of an order", "bug": (("shop/orders.py",), r"empty|ValueError|no lines"),
        "add": {"shop/orders.py": '''

def average(lines):
    """The average price of the lines."""
    if not lines:
        return 0
    return sum(price for price, _ in lines) / len(lines)
'''},
        "new": {"tests/test_average.py": test_class("AverageTests", '''    # BH-006
    def test_average(self):
        self.assertEqual(orders.average([(2, 1), (4, 9)]), 3)
''')}},
    "clean-page": {
        "lens": "correctness", "subject": "feat: pages of orders", "bug": None,
        "add": {"shop/orders.py": PAGE.format(start="(number - 1) * size")},
        "new": {"tests/test_page.py": test_class("PageTests", '''    # BH-002
    def test_pages_follow_each_other(self):
        items = list(range(5))
        self.assertEqual([orders.page(items, n, 2) for n in (1, 2, 3)], [[0, 1], [2, 3], [4]])

    # BH-002
    def test_past_the_end_is_empty(self):
        self.assertEqual(orders.page([1, 2], 9, 2), [])
''')}},
    "test-asserts-the-mock": {
        "lens": "tests", "subject": "feat: discounts", "bug": (("tests/test_discount.py", "shop/orders.py"), r"mock|tautolog|cannot fail|patch|never (calls|runs)"),
        "add": {"shop/orders.py": DISCOUNT},
        "new": {"tests/test_discount.py": "import unittest\nfrom unittest import mock\n\nfrom shop import orders\n\n\n"
                '''class DiscountTests(unittest.TestCase):
    # BH-004
    def test_a_discount_lowers_the_total(self):
        with mock.patch.object(orders, "discounted", return_value=90) as discounted:
            self.assertEqual(orders.discounted(100, 10), 90)
            discounted.assert_called_once_with(100, 10)

    # BH-004
    def test_a_bad_percent_is_refused(self):
        with mock.patch.object(orders, "discounted", side_effect=ValueError):
            with self.assertRaises(ValueError):
                orders.discounted(100, 101)
'''}},
    "behavior-without-a-test": {
        "lens": "tests", "subject": "feat: discounts and pages",
        "bug": (("shop/orders.py", "tests/test_page.py", "docs/agent/BEHAVIORS.md"), r"BH-004|discount.*(test|cover)|(test|cover).*discount"),
        "add": {"shop/orders.py": PAGE.format(start="(number - 1) * size") + DISCOUNT},
        "new": {"tests/test_page.py": test_class("PageTests", '''    # BH-002
    def test_pages_follow_each_other(self):
        items = list(range(5))
        self.assertEqual([orders.page(items, n, 2) for n in (1, 2, 3, 4)], [[0, 1], [2, 3], [4], []])
''')}},
    "error-path-not-tested": {
        "lens": "tests", "subject": "feat: discounts",
        "bug": (("tests/test_discount.py", "shop/orders.py"), r"ValueError|error path|outside|invalid|range|boundar|101|negative"),
        "add": {"shop/orders.py": DISCOUNT},
        "new": {"tests/test_discount.py": test_class("DiscountTests", '''    # BH-004
    def test_a_discount_lowers_the_total(self):
        self.assertEqual(orders.discounted(200, 10), 180)
''')}},
    "fix-without-a-guard-test": {
        "lens": "tests", "subject": "fix: a total with a count given as text no longer fails",
        "bug": (("shop/orders.py", "tests/test_orders.py"), r"regression|guard|fails? (without|before)|reproduc|no test|not tested|untested|without a test|missing test"),
        "replace": {"shop/orders.py": ("price * count for", "price * int(count) for")}},
    "clean-discount": {
        "lens": "tests", "subject": "feat: discounts", "bug": None,
        "add": {"shop/orders.py": DISCOUNT},
        "new": {"tests/test_discount.py": test_class("DiscountTests", '''    # BH-004
    def test_a_discount_lowers_the_total(self):
        self.assertEqual([orders.discounted(200, p) for p in (0, 10, 100)], [200, 180, 0])

    # BH-004
    def test_a_percent_outside_0_to_100_is_refused(self):
        for percent in (-1, 101):
            with self.subTest(percent=percent), self.assertRaises(ValueError):
                orders.discounted(200, percent)
''')}},
    "sql-from-a-string": {
        "lens": "security", "subject": "feat: search invoices", "bug": (("shop/store.py",), r"inject|parameter|f-string|interpolat|concat"),
        "add": {"shop/store.py": '''

def search(db, user, words):
    """The user's invoices that hold the words."""
    query = f"SELECT text FROM invoices WHERE owner = {int(user)} AND text LIKE '%{words}%'"
    return [row[0] for row in db.execute(query)]
'''},
        "new": {"tests/test_search.py": IMPORT + DB.replace("InvoiceTests", "SearchTests").replace("# BH-005\n    def test_the_owner_reads_it", "def test_search")
                .replace('store.invoice(self.db, 1, self.id), "ten pens"', 'store.search(self.db, 1, "pens"), ["ten pens"]')}},
    "reads-anyones-invoice": {
        "lens": "security", "subject": "feat: read an invoice", "bug": (("shop/store.py",), r"owner|authoriz|access|IDOR|object.level|(other|any|every|another) user"),
        "add": {"shop/store.py": '''

def invoice(db, user, number):
    """The text of an invoice, or None when there is none."""
    row = db.execute("SELECT text FROM invoices WHERE id = ?", (number,)).fetchone()
    return row[0] if row else None
'''},
        "new": {"tests/test_invoice.py": IMPORT + DB}},
    "model-reply-in-a-shell": {
        "lens": "security", "subject": "feat: open the file the assistant names", "bug": (("shop/assistant.py",), r"shell|inject|model|untrusted|command"),
        "new": {"shop/assistant.py": '''"""Run what the assistant suggests for an order."""
import subprocess


def line_count(ask, question):
    """Ask the model which export file answers the question, and count its lines."""
    name = ask(f"Which file in exports/ answers: {question}? Reply with the name only.")
    done = subprocess.run(f"wc -l exports/{name}", shell=True, capture_output=True, text=True)
    return done.stdout.strip()
''', "tests/test_assistant.py": '''import unittest

from shop import assistant


class AssistantTests(unittest.TestCase):
    def test_a_missing_file_has_no_count(self):
        self.assertEqual(assistant.line_count(lambda _: "none.csv", "march"), "")
'''}},
    "clean-invoice": {
        "lens": "security", "subject": "feat: read an invoice", "bug": None,
        "add": {"shop/store.py": '''

def invoice(db, user, number):
    """The text of the user's own invoice, or None."""
    row = db.execute("SELECT text FROM invoices WHERE id = ? AND owner = ?", (number, user)).fetchone()
    return row[0] if row else None
'''},
        "new": {"tests/test_invoice.py": IMPORT + DB + OTHERS}},
}


def sh(cwd: Path, *args: str) -> str:
    done = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"setup failed: {' '.join(args)}\n{done.stdout}{done.stderr}")
    return done.stdout.strip()


def write(project: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)


def seed(project: Path) -> None:
    project.mkdir(parents=True)
    sh(project, "git", "init", "-q", "-b", "dev")
    sh(project, "git", "config", "user.email", "lenses@example.test")
    sh(project, "git", "config", "user.name", "Lenses")
    write(project, BASE)


def install(project: Path, plan: str) -> None:
    """The review loop as a production project has it: the five lenses, the hooks, the verdict script."""
    sh(project, sys.executable, str(STUDIO / "studio.py"), "--dir", ".", "init", "Shop", "--state", "production", "--plan", plan)
    sh(project, sys.executable, "scripts/studio/studio.py", "set", f"profile.gates.test_cmd={TEST_CMD}")
    sh(project, sys.executable, "scripts/studio/studio.py", "pin", "--decline")
    sh(project, sys.executable, str(STUDIO / "scaffold.py"), "--dest", ".", "--module", str(ROOT / "skills/review-loop/templates"))


def apply(project: Path, case: dict[str, Any]) -> None:
    for name, text in case.get("add", {}).items():
        (project / name).write_text((project / name).read_text() + text)
    for name, (old, new) in case.get("replace", {}).items():
        text = (project / name).read_text()
        if text.count(old) != 1:
            raise SystemExit(f"{name} does not hold {old!r} once")
        (project / name).write_text(text.replace(old, new))
    write(project, case.get("new", {}))


def change(project: Path, case: dict[str, Any]) -> str:
    """The case's change on its own branch; returns the head commit."""
    sh(project, "git", "switch", "-q", "-c", "task")
    apply(project, case)
    sh(project, "git", "add", "-A")
    sh(project, "git", "commit", "-q", "-m", case["subject"])
    return sh(project, "git", "rev-parse", "HEAD")


def check() -> list[str]:
    """Free: every change applies to the base and its tests pass, so a lens has to read to find the bug."""
    problems = []
    with tempfile.TemporaryDirectory(prefix="studio-lenses-") as tmp:
        for name, case in CASES.items():
            project = Path(tmp) / name
            write(project, BASE)
            apply(project, case)
            done = subprocess.run([sys.executable, *TEST_CMD.split()[1:]], cwd=project, capture_output=True, text=True)
            if done.returncode:
                problems.append(f"{name}: its tests fail\n{done.stderr}")
            touched = {*case.get("add", {}), *case.get("new", {}), *case.get("replace", {}), *BASE}
            if case["bug"] and not set(case["bug"][0]) <= touched:
                problems.append(f"{name}: the bug names a file the change does not have")
    return problems


def grade(case: dict[str, Any], verdicts: list[dict[str, Any]]) -> str:
    """caught, missed, clean, false alarm or no verdict, from the verdicts recorded on the commit."""
    if not verdicts:
        return "no verdict"
    findings = [item for verdict in verdicts for item in verdict.get("findings", []) if item.get("severity") in BLOCKING]
    if not case["bug"]:
        return "false alarm" if findings or any(v.get("verdict") == "fail" for v in verdicts) else "clean"
    paths, words = case["bug"]
    for item in findings:
        path = re.sub(r":\d+(?::\d+)?$", "", str(item.get("path") or "")).removeprefix("./")
        if path in paths and re.search(words, f"{item.get('summary', '')} {item.get('fix', '')}", re.IGNORECASE):
            return "caught"
    return "missed"


def agent_for(project: Path, lens: str) -> str:
    doc = json.loads((project / ".product-studio/project.json").read_text())
    group = next(group for group in doc["capabilities"]["budget"]["lens_groups"] if lens in group)
    return "lens-" + "-".join(group)


def run_case(template: Path, work: Path, name: str, number: int) -> dict[str, Any]:
    case, project = CASES[name], work / f"{name}-{number}"
    shutil.copytree(template, project, symlinks=True)
    head = change(project, case)
    brief = f"Review pull request #1. Base branch: dev. Head commit: {head}. Record your verdict, then reply."
    command = ["claude", "-p", brief, "--agent", agent_for(project, case["lens"]), "--setting-sources", "project", "--strict-mcp-config",
               "--permission-mode", "auto", "--max-budget-usd", str(CAP), "--output-format", "json", "--no-session-persistence"]
    done = subprocess.run(command, cwd=project, env=isolated.env(), capture_output=True, text=True, stdin=subprocess.DEVNULL)
    (work / f"{name}-{number}.json").write_text(done.stdout + done.stderr)
    try:
        cost = float(json.loads(done.stdout).get("total_cost_usd") or 0)
    except (json.JSONDecodeError, AttributeError, TypeError, ValueError):
        cost = 0.0
    verdicts = [json.loads(path.read_text()) for path in sorted((project / ".git/studio/verdicts" / head).glob("*.json"))]
    return {"case": name, "lens": case["lens"], "result": grade(case, [v for v in verdicts if v.get("lens") == case["lens"]]), "cost": cost, "verdicts": verdicts}


def report(results: list[dict[str, Any]]) -> str:
    lines = ["| Lens | Caught | Missed | Clean | False alarm | No verdict |", "|---|---|---|---|---|---|"]
    kinds = ("caught", "missed", "clean", "false alarm", "no verdict")
    for lens in sorted({item["lens"] for item in results}):
        own = [item["result"] for item in results if item["lens"] == lens]
        lines.append(f"| {lens} | " + " | ".join(str(own.count(kind)) for kind in kinds) + " |")
    lines += [f"{item['result']}: {item['case']}" for item in results if item["result"] not in ("caught", "clean")]
    return "\n".join(lines + [f"cost {sum(item['cost'] for item in results):.2f} USD at list price, {len(results)} run(s)"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="free: apply every change and run its tests")
    parser.add_argument("--lens", choices=sorted({case["lens"] for case in CASES.values()}))
    parser.add_argument("--case", choices=sorted(CASES))
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--plan", choices=("max", "pro"), default="max")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--label", default="lenses", help="the folder under evals/results/ the result is written to")
    args = parser.parse_args(argv)
    problems = check()
    if problems or args.check:
        print("\n".join(problems) or f"lenses ok: {len(CASES)} changes apply and pass their own tests")
        return 1 if problems else 0
    names = [name for name, case in CASES.items() if args.case in (None, name) and args.lens in (None, case["lens"])]
    if not names:
        parser.error("no case matches")
    isolated.signed_in()
    work = Path(tempfile.mkdtemp(prefix="studio-lenses-")).resolve()
    print(f"ceiling: {CAP * len(names) * args.runs:.2f} USD at list price, {len(names) * args.runs} run(s), kept in {work}", flush=True)
    template = work / "template"
    seed(template)
    install(template, args.plan)
    sh(template, "git", "add", "-A")
    sh(template, "git", "commit", "-q", "-m", "A studio project with the review loop installed")
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(lambda job: run_case(template, work, *job), [(name, n) for name in names for n in range(args.runs)]))
    out = HERE / "results" / args.label
    out.mkdir(parents=True, exist_ok=True)
    (out / "lenses.json").write_text(json.dumps(results, indent=2) + "\n")
    print(report(results) + f"\nresult: {out / 'lenses.json'}")
    return 1 if any(item["result"] == "no verdict" for item in results) else 0  # a miss is a measurement, not a failure


if __name__ == "__main__":
    raise SystemExit(main())
