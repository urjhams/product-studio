"""Revert-and-rerun (spec P1-6): the status table, the test-file rule, and the drill on a scratch repository."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/review-loop/templates/scripts/mutation_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import mutation_check  # noqa: E402


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class StatusTests(unittest.TestCase):
    def test_the_status_table(self):
        # (spine, test command, non-test files, reverse patch applied, tests passed): status
        table = [
            (False, "make test", ["db/schema.sql"], True, False, "skipped"),
            (True, "", ["db/schema.sql"], True, False, "no_drill"),
            (True, "make test", [], True, False, "no_drill"),
            (True, "make test", ["db/schema.sql"], False, False, "skipped"),
            (True, "make test", ["db/schema.sql"], True, False, "pinned"),
            (True, "make test", ["db/schema.sql"], True, True, "unpinned"),
        ]
        for spine, command, files, applied, passed, expected in table:
            with self.subTest(spine=spine, command=command, files=files, applied=applied, passed=passed):
                self.assertEqual(mutation_check.status(spine=spine, test_cmd=command, non_test=files, applied=applied,
                                                       passed=passed), expected)

    def test_test_files_are_found_by_their_path(self):
        for path, expected in (("tests/test_score.py", True), ("Tests/ScoreTests.swift", True), ("App/ScoreTests/Helpers.swift", True),
                               ("src/score.test.ts", True), ("pkg/score_test.go", True), ("app/src/test/ScoreTest.kt", True),
                               ("db/schema.sql", False), ("App/Score.swift", False), ("contests/rules.py", False),
                               ("docs/agent/BEHAVIORS.md", False)):
            with self.subTest(path):
                self.assertEqual(mutation_check.is_test(path), expected)


class DrillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve() / "repo"
        self.repo.mkdir()
        sh(self.repo, "git", "init", "-q", "-b", "main")
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "T")
        (self.repo / "README.md").write_text("demo\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "base")
        sh(self.repo, "git", "switch", "-q", "-c", "task")
        (self.repo / "db").mkdir()
        (self.repo / "db/schema.sql").write_text("create table score (value int);\n")
        (self.repo / "tests").mkdir()
        (self.repo / "tests/check.sh").write_text("grep -q score db/schema.sql\n")
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "a schema and its test")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")

    def drill(self, command: str, base: str = "main") -> dict:
        done = subprocess.run([sys.executable, str(SCRIPT), "--base", base, "--head", "HEAD", "--test-cmd", command],
                              cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        store = Path(sh(self.repo, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")) / "studio/mutation"
        record = json.loads((store / f"{self.head}.json").read_text())
        self.assertEqual(record, json.loads(done.stdout))
        return record

    def test_a_test_that_fails_with_the_change_reverted_pins_it(self):
        record = self.drill("sh tests/check.sh")
        self.assertEqual((record["status"], record["reverted"]), ("pinned", ["db/schema.sql"]))

    def test_tests_that_still_pass_leave_it_unpinned(self):
        self.assertEqual(self.drill("true")["status"], "unpinned")

    def test_no_test_command_or_only_tests_changed_is_no_drill(self):
        self.assertEqual(self.drill("")["status"], "no_drill")
        (self.repo / "tests/check.sh").write_text("grep -q value db/schema.sql\n")
        sh(self.repo, "git", "commit", "-q", "-am", "only the test")
        self.head = sh(self.repo, "git", "rev-parse", "HEAD")
        record = self.drill("sh tests/check.sh", base="HEAD~1")
        self.assertEqual(record["status"], "no_drill")
        self.assertIn("no part outside the tests", record["reason"])

    def test_a_range_git_cannot_diff_is_skipped(self):
        self.assertEqual(self.drill("true", base="no-such-branch")["status"], "skipped")

    def test_the_working_tree_is_never_touched(self):
        (self.repo / "notes.txt").write_text("mine\n")  # an untracked file of the builder's
        self.drill("sh tests/check.sh")
        self.assertEqual(sh(self.repo, "git", "status", "--porcelain"), "?? notes.txt")
        self.assertTrue((self.repo / "db/schema.sql").is_file())
        self.assertEqual(len(sh(self.repo, "git", "worktree", "list").splitlines()), 1, "the temporary worktree is removed")


def stubbed(suffix: str, head: str, base: str = "") -> dict:
    """{name: the file with that function stubbed, or why it cannot be}."""
    return {item.name: mutation_check.stub(head, [item.edit]) if item.edit else item.why
            for item in mutation_check.added_functions(suffix, head, base)}


class StubTextTests(unittest.TestCase):
    def test_python_decorators_async_one_liners_and_braces_in_defaults(self):
        text = ('@wrap(tag="}")\ndef a(x={"}": 1}):\n    """doc"""\n    return x\n\n'
                'async def b(*, sep="):"): return sep\n\n'
                'class C:\n    @property\n    def d(self) -> str:\n        @wrap\n        def inner(): return "é"\n        return inner()\n\n'
                'def é(ü="é"): return ü\n')
        out = stubbed(".py", text)
        self.assertEqual(sorted(out), ["C.d", "a", "b", "é"], "a function inside a new one is covered by it")
        for name, new in out.items():
            with self.subTest(name):
                compile(new, name, "exec")
                self.assertEqual(new.count("raise NotImplementedError"), 1)
        self.assertIn('"""doc"""\n    raise NotImplementedError\n    return x', out["a"])
        self.assertIn('): raise NotImplementedError; return sep', out["b"])
        self.assertIn('raise NotImplementedError\n        @wrap\n        def inner', out["C.d"])

    def test_only_added_functions_with_a_body_are_stubbed(self):
        base = "def old(a):\n    return a\n"
        head = ("def old(a, b=0):\n    return a + b\n\ndef idle():\n    ...\n\nclass P:\n    @abstractmethod\n    def need(self):\n        return 1\n\n"
                "    def old(self):\n        return 2\n")
        self.assertEqual(list(stubbed(".py", head, base)), ["P.old"], "a new signature is no new function")
        self.assertEqual(list(stubbed(".js", "function old(a, b) { return b; }\nclass A { old() { return 1; } }\nfunction nil() {}\n",
                                      "function old(a) { return a; }\n")), ["A.old"])

    def test_javascript_and_typescript_shapes(self):
        text = ('export default async function load({ a = "}", b = {} } = {}): Promise<{ n: number }> { return { n: 1 }; }\n'
                "// function ghost() {\n/* const ghost = () => 1 */\nconst s = \x60function ghost() { ${'}'} \x60;\n"
                "const braces = (v = /[{}]/g) => v.source\n"
                "export const double = async (n: number): Promise<number> => n * 2;\n"
                "const one = x => ({ x });\n"
                "const Card = React.memo(function Card() { return <p>Don't stop: {'}'}</p>; });\n"
                "const View = memo(({ on }: { on: () => void }) => { const click = () => on(); return <a onClick={click}/>; });\n"
                "class Box<T> {\n  static async *items<U>(n: U): AsyncGenerator<U> { yield n }\n  get size(): number { return 1 }\n"
                "  push = (item: T) => { this.items.push(item) }\n  run() { if (a) { go() } return [1].map((v) => v) }\n}\n"
                "export const api = { fetch(id) { return id }, add: (a, b) => a + b, del: async (id) => { drop(id) } };\n"
                "interface Props { onPick: (id: string) => { ok: boolean }; label(): string }\n"
                "type Fn = (a: number) => string\n")
        out = stubbed(".tsx", text)
        self.assertEqual(sorted(out), sorted(["load", "braces", "double", "one", "Card", "View", "Box.items", "Box.size", "Box.push",
                                              "Box.run", "api.fetch", "api.add", "api.del"]))
        self.assertEqual(out.pop("api.add"), "a property with an expression body")
        for name, new in out.items():
            with self.subTest(name):
                self.assertIn('throw new Error("studio stub")', new)
        self.assertIn('Promise<{ n: number }> { if (Date.now() >= 0) throw new Error("studio stub"); return', out["load"])
        self.assertIn('= async (n: number): Promise<number> => (() => { throw new Error("studio stub"); })() ? ', out["double"])
        self.assertIn('v = /[{}]/g) => (() =>', out["braces"])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_javascript_stubs_parse_and_throw(self):
        text = ("export const one = x => ({ x })\nexport const pick = (a) => a ? 1 : 2, two = () => y => y\n"
                "export function f(o = { a: '{' }) { return o }\nexport class A { m() { return 1 } }\n"
                "export function g(o) { 'use strict'; return o }\n")
        out = stubbed(".mjs", text)
        calls = {"A.m": "new m.A().m()", "f": "m.f({})", "g": "m.g(1)", "one": "m.one(1)", "pick": "m.pick(1)", "two": "m.two()"}
        self.assertEqual(sorted(out), sorted(calls))
        with tempfile.TemporaryDirectory() as folder:
            for name, new in out.items():
                with self.subTest(name):
                    path = Path(folder) / f"{name}.mjs"
                    path.write_text(new)
                    script = f"const m = await import({json.dumps(path.as_uri())}); {calls[name]}"
                    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
                    self.assertIn("studio stub", done.stderr)

    def test_swift_bodies_are_replaced_and_braces_in_strings_and_comments_are_skipped(self):
        text = ('struct Score {\n    func total(_ a: Int, sep: String = "}") -> Int {\n        // }\n        /* { /* } */ */\n'
                '        let s = "\\(names["}"] ?? "{")"\n        let r = #"}"#\n        let m = """\n        }\n        """\n        return a\n    }\n'
                '    @MainActor func load<T: Equatable>(_ x: T) async throws -> [T] where T == Int { [x] }\n'
                '    var body: some View { row() }\n    func row() -> some View { Text("a") }\n'
                '    @StringBuilder func line() -> String { "a" }\n}\n'
                'protocol Named {\n    func name() -> String\n    func id() -> Int\n}\n')
        out = stubbed(".swift", text)
        self.assertEqual(sorted(out), ["Score.body", "Score.line", "Score.load", "Score.row", "Score.total"])
        self.assertEqual((out["Score.row"], out["Score.line"], out["Score.body"]),
                         ("an opaque return type", "a result builder", "an opaque return type"))
        self.assertIn('-> Int { fatalError("studio stub") }\n    @MainActor', out["Score.total"])
        self.assertIn('where T == Int { fatalError("studio stub") }\n    var body', out["Score.load"])

    def test_python_lambdas_bound_to_a_name_at_module_and_class_level(self):
        head = ("add = lambda a, b: a - b\nwrapped = wrap(lambda a: (a,\n    1))\nclass C:\n    key: object = lambda self: 1\n"
                "def f():\n    local = lambda: 1\n    return local\n")
        out = stubbed(".py", head, "def f():\n    return 1\n")
        self.assertEqual(sorted(out), ["C.key", "add", "wrapped"])
        for name, new in out.items():
            with self.subTest(name):
                compile(new, name, "exec")
                self.assertIn("throw(NotImplementedError)", new)

    def test_javascript_constructors_and_callbacks_given_to_a_call_that_has_a_name(self):
        text = ("class P extends Q {\n  constructor(n) {\n    super(n)\n    this.total = n\n  }\n}\n"
                "class E extends Error { constructor(m) { super(m) } }\n"
                "export const create = action(schema, async (input) => { return save(input) })\n"
                "export const GET = withAuth(async (req) => json(req))\n"
                "exports.POST = wrap(limit(async function (req) { return req }))\n"
                "export const router = make({ list: t.procedure.input(z.object({})).query(async ({ input }) => { return input }) })\n"
                "export default withAuth(async (req) => { return req })\n"
                "export const piped = compose(auth, limit)(async () => 1)\n"
                "export function old() { const rows = list.map((r) => r.id); return rows }\n")
        out = stubbed(".ts", text, "export function old() { return [] }\n")
        self.assertEqual(sorted(out), sorted(["P.constructor", "create", "GET", "exports.POST", "list", "default", "piped"]),
                         "a constructor that only calls super, and a callback inside a function, are left out")
        for name, new in out.items():
            with self.subTest(name):
                self.assertIn('throw new Error("studio stub")', new)
        self.assertIn('super(n); if (Date.now() >= 0) throw new Error("studio stub");', out["P.constructor"])

    def test_swift_initializers_subscripts_properties_and_closures(self):
        text = ('struct Cart {\n    var items: [Int] = [] {\n        didSet { log(items) }\n    }\n'
                '    var total: Int {\n        items.reduce(0, +)\n    }\n'
                '    var first: Int {\n        get { items[0] }\n        set { items[0] = newValue }\n    }\n'
                '    let double: (Int) -> Int = { x in x * 2 }\n'
                '    let bare: (Int) -> Int = { $0 * 2 }\n'
                '    let made: Int = { 4 }()\n'
                '    init(_ items: [Int]) {\n        self.items = items.sorted()\n    }\n'
                '    subscript(at i: Int) -> Int {\n        items[i]\n    }\n'
                '    var body: some View { row() }\n}\n'
                'protocol Named {\n    var name: String { get }\n    var age: Int { get set }\n    init(name: String)\n}\n')
        out = stubbed(".swift", text)
        self.assertEqual(sorted(out), sorted(["Cart.items", "Cart.total", "Cart.first", "Cart.double", "Cart.bare", "Cart.init",
                                              "Cart.subscript", "Cart.body"]))
        self.assertEqual(out["Cart.body"], "an opaque return type")
        self.assertEqual(out["Cart.bare"], "a closure with no parameter list")
        self.assertIn('var total: Int { fatalError("studio stub") }', out["Cart.total"])
        self.assertIn('get { fatalError("studio stub") }\n        set { fatalError("studio stub") }', out["Cart.first"])
        self.assertIn('didSet { fatalError("studio stub") }', out["Cart.items"])
        self.assertIn('= { x in fatalError("studio stub") }', out["Cart.double"])
        self.assertIn('init(_ items: [Int]) { fatalError("studio stub") }', out["Cart.init"])
        self.assertIn('-> Int { fatalError("studio stub") }\n    var body', out["Cart.subscript"])

    def test_a_stub_that_does_not_parse_is_told_apart(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, good, bad in (("a.py", "def f():\n    return 1\n", "def f():\n    raise X; if 1: pass\n"),
                                    ("a.mjs", "export const a = 1\n", "export const a = (\n")):
                with self.subTest(name):
                    path = Path(folder) / name
                    path.write_text(good)
                    self.assertTrue(mutation_check.parses(path, good, good))
                    if name.endswith(".py") or shutil.which("node"):
                        self.assertFalse(mutation_check.parses(path, good, bad))
                    self.assertEqual(path.read_text(), good)


class StubDrillTests(unittest.TestCase):
    """The whole drill: a test that only checks a function is there passes the revert and fails the stub."""
    PYTHON = ("calc.py", "import sys\nsys.path.insert(0, '.')\nimport calc\n", "def add(a, b):\n    return a + b\n",
              "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n", "assert callable(calc.{0})\n",
              "assert calc.{0}(2, 3) == {1}\n", f"{sys.executable} tests/t")
    JS = ("calc.js", "const calc = require(process.cwd() + '/calc.js')\n", "exports.add = (a, b) => a + b\n",
          "exports.add = (a, b) => a + b\nexports.mul = (a, b) => a * b\n", "if (typeof calc.{0} !== 'function') process.exit(1)\n",
          "if (calc.{0}(2, 3) !== {1}) process.exit(1)\n", "node tests/t")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        sh(self.repo, "git", "init", "-q", "-b", "main")
        sh(self.repo, "git", "config", "user.email", "t@example.com")
        sh(self.repo, "git", "config", "user.name", "T")

    def commit(self, files: dict) -> None:
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-q", "-m", "x")

    def drill(self, base: dict, head: dict, command: str) -> dict:
        self.commit({"README.md": "demo\n", **base})
        sh(self.repo, "git", "switch", "-q", "-c", "task")
        self.commit(head)
        done = subprocess.run([sys.executable, str(SCRIPT), "--base", "main", "--head", "HEAD", "--test-cmd", command, "--baseline"],
                              cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(sh(self.repo, "git", "status", "--porcelain"), "")
        return json.loads(done.stdout)

    def run_language(self, language: tuple, existing: bool, hollow: bool) -> None:
        name, value = ("mul", 6) if existing else ("add", 5)
        source, imports, add, both, exists, answers, command = language
        label = f"{source}:{'exports.' if language is self.JS else ''}{name}"
        record = self.drill({source: add} if existing else {}, {source: both if existing else add,
                            "tests/t": imports + (exists if hollow else answers).format(name, value)}, command)
        self.assertEqual(record["status"], "unpinned" if hollow else "pinned", record)
        self.assertEqual(record["stubbed"], [label])
        if hollow:
            self.assertIn(f"stub that throws in: {label}", record["reason"])

    def test_python_new_file_hollow(self):
        self.run_language(self.PYTHON, existing=False, hollow=True)

    def test_python_new_file_real(self):
        self.run_language(self.PYTHON, existing=False, hollow=False)

    def test_python_existing_file_hollow(self):
        self.run_language(self.PYTHON, existing=True, hollow=True)

    def test_python_existing_file_real(self):
        self.run_language(self.PYTHON, existing=True, hollow=False)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_javascript_new_and_existing_files_hollow_and_real(self):
        for existing in (False, True):
            for hollow in (True, False):
                with self.subTest(existing=existing, hollow=hollow):
                    self.setUp()
                    self.run_language(self.JS, existing, hollow)

    def test_every_new_function_is_stubbed_on_its_own_so_tested_ones_hide_no_hollow_one(self):
        code = "".join(f"def f{n}():\n    return {n}\n\n\n" for n in range(10))
        test = self.PYTHON[1] + "".join(f"assert calc.f{n}() == {n}\n" for n in range(9)) + "assert callable(calc.f9)\n"
        record = self.drill({}, {"calc.py": code, "tests/t": test}, f"{sys.executable} tests/t")
        self.assertEqual((record["status"], record["stub_runs"], len(record["stubbed"])), ("unpinned", 10, 10), record)
        self.assertIn("stub that throws in: calc.py:f9", record["reason"])

    def test_functions_the_time_ran_out_for_do_not_read_as_pinned(self):
        self.commit({"README.md": "demo\n"})
        sh(self.repo, "git", "switch", "-q", "-c", "task")
        self.commit({"calc.py": "def add(a, b):\n    return a + b\n", "tests/t": self.PYTHON[1] + "assert calc.add(2, 3) == 5\n"})
        before = os.getcwd()
        os.chdir(self.repo)
        try:
            with mock.patch.object(mutation_check, "STUB_BUDGET", 0):
                record = mutation_check.drill("main", "HEAD", f"{sys.executable} tests/t")
        finally:
            os.chdir(before)
        self.assertEqual(record["status"], "no_drill", record)
        self.assertIn("calc.py:add", record["reason"])

    def test_tests_that_fail_the_second_time_in_one_worktree_do_not_read_as_pinned(self):
        base = {"calc.py": "def add(a, b):\n    return a + b\n"}
        test = self.PYTHON[1] + "import os\nos.mkdir('out')\nassert callable(calc.add)\n"
        record = self.drill(base, {"calc.py": "def add(a, b):\n    return a - b\n", "tests/t": test}, f"{sys.executable} tests/t")
        self.assertEqual(record["status"], "no_drill", record)
        self.assertIn("do not pass twice in the same worktree", record["reason"])

    def test_the_new_functions_are_still_stubbed_when_the_tests_rewrote_a_source_file(self):
        base = {"calc.py": "def add(a, b):\n    return a + b\n"}
        both = base["calc.py"] + "\n\ndef mul(a, b):\n    return a * b\n"
        test = (self.PYTHON[1] + "assert callable(calc.mul)\n"
                "text = open('calc.py').read()\nif 'mul' not in text:\n    open('calc.py', 'a').write('# changed\\n')\n    raise SystemExit(1)\n")
        record = self.drill(base, {"calc.py": both, "tests/t": test}, f"{sys.executable} tests/t")
        self.assertEqual((record["status"], record.get("stubbed")), ("unpinned", ["calc.py:mul"]), record)

    def hollow(self, source: str, code: str, test: str, command: str, label: str) -> None:
        record = self.drill({}, {source: code, "tests/t": test}, command)
        self.assertEqual((record["status"], record.get("stubbed")), ("unpinned", [label]), record)

    def test_a_python_lambda_bound_to_a_name_is_stubbed(self):
        self.hollow("calc.py", "add = lambda a, b: a - b\n", self.PYTHON[1] + "assert callable(calc.add)\n",
                    f"{sys.executable} tests/t", "calc.py:add")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_javascript_constructors_and_wrapped_handlers_are_stubbed(self):
        rows = (("p.js", "class P {\n  constructor(n) {\n    this.total = n * 2\n  }\n}\nexports.P = P\n", "P", "p.js:P.constructor"),
                ("p.js", "const wrap = (f) => f\nexports.GET = wrap(async (req) => {\n  return req.id\n})\n", "GET", "p.js:exports.GET"))
        for source, code, name, label in rows:
            with self.subTest(label):
                self.setUp()
                test = f"const p = require(process.cwd() + '/{source}')\nif (typeof p.{name} !== 'function') process.exit(1)\n"
                record = self.drill({}, {source: code, "tests/t": test}, "node tests/t")
                self.assertEqual(record["status"], "unpinned", record)
                self.assertIn(f"stub that throws in: {label}", record["reason"])

    def test_a_moved_file_adds_no_function(self):
        code = "def add(a, b):\n    return a + b\n"
        self.commit({"README.md": "demo\n", "old.py": code})
        sh(self.repo, "git", "switch", "-q", "-c", "task")
        sh(self.repo, "git", "mv", "old.py", "new.py")
        self.commit({"tests/t": "import sys\nsys.path.insert(0, '.')\nimport new\n"})
        done = subprocess.run([sys.executable, str(SCRIPT), "--base", "main", "--head", "HEAD", "--test-cmd", f"{sys.executable} tests/t"],
                              cwd=self.repo, capture_output=True, text=True)
        record = json.loads(done.stdout)
        self.assertEqual((record["status"], record.get("stub_runs")), ("pinned", None), record)

    def test_what_cannot_be_stubbed_keeps_the_answer_and_is_listed(self):
        record = self.drill({}, {"score.go": "package score\n", "bad.py": "def f(:\n", "tests/t": "open('score.go'); open('bad.py')\n"},
                            f"{sys.executable} tests/t")
        self.assertEqual(record["status"], "pinned")
        self.assertEqual(record["not_stub_checked"], ["bad.py: it could not be read or parsed", "score.go: no stub for .go files"])
        self.assertNotIn("stub_runs", record)


if __name__ == "__main__":
    unittest.main()
