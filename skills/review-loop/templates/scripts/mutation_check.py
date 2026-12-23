#!/usr/bin/env python3
"""Revert-and-rerun: does a test pin this spine change? (spec P1-6, ported from the glendonize design.)

  mutation_check.py --base <rev> --head <sha> --test-cmd <command>

In a temporary worktree at the head commit, the part of the diff `base...head` outside the test files is
reverse-applied and the test command runs. The working tree is never touched.

  pinned     the tests fail with the change reverted, and with each new function stubbed: a test pins it
  unpinned   the tests still pass: nothing pins it, so the builder is asked (under a delegate grant: a fix slice)
  no_drill   no test command is set, or the diff has no part outside the tests
  skipped    the reverse patch does not apply, or the change is not spine

The status is written to `<git dir>/studio/mutation/<head>.json`, where land.py reads it, and printed as JSON.
land.py runs this for a spine change when `profile.review.mutation` is `required` (production), and, under a live
delegate grant, for every change to product code (with --only, --setup and --baseline).
Without --baseline the tests are assumed green at the head commit: CI or land.py's local run checks that before a merge.

A revert also fails a test that only checks a new function is there. So after a `pinned` revert, each function the
change adds keeps its code and gets a stub that throws (Python, JS and TS: the first statement; Swift: the whole body),
one run each for the first SINGLE_STUBS and one run for all the rest together. Tests that still pass: `unpinned`, and the
reason names the function. A shape that cannot be stubbed, or whose stub does not parse, keeps the revert's answer and is
listed under `not_stub_checked`.

Answers: a spine change that no test pins can be undone by any later change without a failure (glendonize L.13).
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, NamedTuple

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty

STATUSES = ("pinned", "unpinned", "no_drill", "skipped")
# A test file by its path: a test folder (tests/, Tests/, __tests__/, spec/, ScoreTests/) or a test file name
# (test_x.py, x_test.go, ScoreTests.swift, ScoreTest.kt, x.test.ts, x.spec.js).
TEST_PATH = re.compile(r"(?:^|/)(?:[Tt]ests?|__tests__|[Ss]pecs?|[^/]*Tests)/"
                       r"|(?:^|/)(?:test_[^/]*\.py|[^/]*_test\.\w+|[^/]*Tests?\.(?:swift|kt|java)|[^/]*\.(?:test|spec|cy)\.\w+)$")


# --- stubbing the functions a change adds -------------------------------------------
SINGLE_STUBS = 8  # new functions stubbed one at a time; the rest are stubbed together, in one more run
PYTHON, SWIFT, SCRIPT = (".py",), (".swift",), (".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx")
OTHER_CODE = re.compile(r"\.(?:go|kts?|java|rs|rb|c|cc|cpp|cxx|h|hpp|mm?|cs|php|dart|vue|svelte|astro|sh|bash|ps1|scala|exs?|lua"
                        r"|clj|elm|zig|sol|sql)$", re.IGNORECASE)
PARSERS = {**{suffix: ["node", "--check"] for suffix in (".js", ".mjs", ".cjs", ".ts", ".mts", ".cts")},  # .ts: where node reads it
           ".swift": ["swiftc", "-parse"]}
THROW = 'throw new Error("studio stub")'
NOT_METHODS = {"if", "for", "while", "switch", "catch", "with", "function", "return", "await", "new", "typeof", "super",
               "async", "default", "constructor"}  # a throw before super() is a type error in TypeScript


class Function(NamedTuple):
    name: str
    signature: str
    start: int
    end: int
    edit: tuple[int, int, str] | None  # (from, to, new text); None: it cannot be stubbed, and `why` says so
    why: str = ""


def stub(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, new in sorted(edits, reverse=True):
        text = text[:start] + new + text[end:]
    return text


def python_functions(text: str) -> list[Function]:
    lines = text.split("\n")
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)

    def at(line: int, column: int) -> int:  # ast counts columns in bytes
        return starts[line - 1] + len(lines[line - 1].encode()[:column].decode())

    def idle(node: ast.stmt) -> bool:
        if isinstance(node, ast.Raise):
            return "NotImplementedError" in ast.dump(node)
        return isinstance(node, ast.Pass) or isinstance(node, ast.Expr) and getattr(node.value, "value", 0) is Ellipsis

    found: list[Function] = []

    def visit(parent: ast.AST, scope: str) -> None:
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = node.body[1:] if ast.get_docstring(node) is not None else node.body
                never_run = any(re.search(r"'(?:overload|abstractmethod)'", ast.dump(item)) for item in node.decorator_list)
                if not never_run and not all(idle(item) for item in body):
                    first = body[0]
                    decorators = getattr(first, "decorator_list", None)
                    position = at(decorators[0].lineno if decorators else first.lineno, first.col_offset)
                    indent = text[text.rfind("\n", 0, position) + 1:position]
                    raising = "raise NotImplementedError" + ("; " if indent.strip() else "\n" + indent)
                    found.append(Function(scope + node.name, ast.dump(node.args), at(node.lineno, node.col_offset),
                                          at(node.end_lineno, node.end_col_offset), (position, position, raising)))
            named = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            visit(node, f"{scope}{node.name}." if named else scope)

    visit(ast.parse(text), "")
    return found


def mask(text: str, swift: bool = False) -> str:
    """`text` at the same length with comments and the insides of strings, templates and regexes blanked, so that
    brackets can be counted."""
    out = list(text)

    def blank(start: int, end: int) -> None:
        for k in range(start, min(end, len(text))):
            if out[k] != "\n":
                out[k] = " "

    def code(i: int, close: str) -> int:  # to the end, or past the `close` that ends an interpolation
        depth = 0
        while i < len(text):
            end = skip(i)
            if end:
                i = end
                continue
            if close and text[i] == close and not depth:
                return i + 1
            depth += (text[i] in "([{") - (text[i] in ")]}")
            i += 1
        return i

    def skip(i: int) -> int:  # the end of the comment or literal that starts at i, blanked; 0 when none does
        if text.startswith("//", i) and text[i - 1:i] != ":":  # a URL in JSX text is no comment
            end = text.find("\n", i) % (len(text) + 1)
            blank(i, end)
            return end
        if text.startswith("/*", i):
            j, depth = i + 2, 1
            while j < len(text) and depth:
                pair = text[j:j + 2]
                step = 1 if swift and pair == "/*" else -1 if pair == "*/" else 0  # Swift comments nest
                depth, j = depth + step, j + (2 if step else 1)
            blank(i, j)
            return j
        if swift:
            opening = re.compile(r'(#*)("""|")').match(text, i)
            if not opening:
                return 0
            hashes, quote = opening.groups()
            j = opening.end()
            while j < len(text) and not text.startswith(quote + hashes, j):
                if text.startswith("\\" + hashes, j):
                    j += 1 + len(hashes)
                    j = code(j + 1, ")") if text.startswith("(", j) else j + 1
                else:
                    j += 1
            blank(opening.end(), j)
            return j + len(quote + hashes)
        if text[i] == "`":
            j = i + 1
            while j < len(text) and text[j] != "`":
                j = j + 2 if text[j] == "\\" else code(j + 2, "}") if text.startswith("${", j) else j + 1
            blank(i + 1, j)
            return j + 1
        literal = None
        if text[i] in "\"'":  # one line only, so an apostrophe in JSX text opens nothing
            literal = re.compile(r"""(["'])(?:\\.|(?!\1)[^\\\n])*\1""", re.DOTALL).match(text, i)
        elif text[i] == "/":
            before = "".join(out[max(0, i - 200):i]).rstrip()
            if not before or before[-1] in "(,=:[!&|?{;+-*%^~>" or re.search(r"\b(?:return|typeof|case|yield|await)$", before):
                literal = re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/").match(text, i)
        if not literal:
            return 0
        blank(i + 1, literal.end() - 1)
        return literal.end()

    code(0, "")
    return "".join(out)


def brackets(code: str) -> dict[int, int]:
    pairs: dict[int, int] = {}
    stack: list[int] = []
    for i, char in enumerate(code):
        if char in "([{":
            stack.append(i)
        elif char in ")]}" and stack and code[stack[-1]] == "([{"[")]}".index(char)]:
            pairs[stack.pop()] = i
    return pairs


def around(pairs: dict[int, int], position: int) -> list[int]:
    return sorted(start for start, end in pairs.items() if start < position <= end)


def scope_of(code: str, pairs: dict[int, int], position: int) -> tuple[str, bool]:
    """(the names of the classes and objects around a position, whether it stands in a TypeScript type)."""
    names, typed = "", False
    for start in [item for item in around(pairs, position) if code[item] == "{"]:
        header = code[max(code.rfind(mark, 0, start) for mark in "{};(,") + 1:start].strip()
        outer = around(pairs, start)
        typed = typed or bool(re.search(r"\binterface\s|\btype\s+[\w$]+[^=]*=$|<$|^:$|\b(?:const|let|var)\s+[\w$]+\s*:$", header)
                              or header.endswith(":") and outer and code[outer[-1]] == "(")
        label = re.findall(r"\b(?:class|struct|enum|extension|protocol|actor|interface|namespace)\s+([\w$.]+)", header) \
            or re.findall(r"([\w$]+)\s*[:=]$", header)
        names += f"{label[-1]}." if label else ""
    return names, typed


def past_space(code: str, i: int) -> int:
    return re.compile(r"\s*").match(code, i).end()


def after_type(code: str, pairs: dict[int, int], i: int, arrow: bool) -> int:
    """What follows the parameters, past a TypeScript return type: the index of the body's `{` or of the `=>`."""
    j = past_space(code, i)
    if not code.startswith(":", j):
        return j
    j, owed = j + 1, True  # owed: the type is not complete yet
    while j < len(code):
        k = past_space(code, j)
        char = code[k:k + 1]
        if code.startswith("=>", k):
            if arrow:
                return k
            j, owed = k + 2, True
        elif not owed and (char == "{" or "\n" in code[j:k] and char not in "|&"):
            return k
        elif char and char in "([{" and k in pairs:
            j, owed = pairs[k] + 1, False
        elif char == "<":
            depth, j = 0, k
            while j < len(code):
                if code.startswith("=>", j):
                    j += 2
                    continue
                depth += (code[j] == "<") - (code[j] == ">")
                j += 1
                if not depth:
                    break
            owed = False
        elif char and char in "|&.":
            j, owed = k + 1, True
        else:
            word = re.compile(r"[\w$]+").match(code, k)
            if not word:
                return k
            j, owed = word.end(), word[0] in ("keyof", "typeof", "readonly", "extends", "infer", "is", "asserts", "unique", "new")
    return j


def script_functions(text: str) -> list[Function]:
    """JavaScript and TypeScript functions with a name: declarations, methods, and functions given to a name. A callback
    with no name belongs to the function around it."""
    code = mask(text)
    pairs = brackets(code)
    found: dict[int, Function] = {}

    def add(name: str, at: int, params: str, body: int) -> None:  # a body in braces: the throw goes in first
        end = pairs.get(body, body)
        scope, typed = scope_of(code, pairs, at)
        if typed or not code[body + 1:end].strip():
            return
        directive = re.compile(r"""\s*(["'])use [\w ]+\1;?""").match(text, body + 1)
        first = directive.end() if directive else body + 1
        found[first] = Function(scope + name, " ".join(params.split()), at, end,
                                (first, first, f" if (Date.now() >= 0) {THROW};"))

    def parameters(opening: int, arrow: bool) -> tuple[str, int]:
        close = pairs.get(opening)
        return ("", len(code)) if close is None else (text[opening:close], after_type(code, pairs, close + 1, arrow))

    for match in re.finditer(r"(?<![\w$.])function\b\s*\*?\s*(?P<name>[\w$]*)\s*(?:<[^(){};=]*>\s*)?(?=\()", code):
        before = code[max(0, match.start() - 200):match.start()]
        given = re.search(r"([\w$#.]+)\s*[=:]\s*(?:async\s+)?$", before)
        name = match["name"] or (given[1] if given else "default" if re.search(r"\bdefault\s+(?:async\s+)?$", before) else "")
        params, body = parameters(match.end(), arrow=False)
        if name and code.startswith("{", body):
            add(name, match.start(), params, body)

    for match in re.finditer(r"(?<![\w$#.])(?P<name>#?[A-Za-z_$][\w$]*)\s*(?:<[^(){};=]*>\s*)?(?=\()", code):
        before = code[max(0, match.start() - 80):match.start()].rstrip(" \t")
        if match["name"] in NOT_METHODS or not re.search(
                r"(?:^|[{};,*\n]|\b(?:static|async|get|set|public|private|protected|override|readonly))$", before):
            continue
        params, body = parameters(match.end(), arrow=False)
        if code.startswith("{", body):
            add(match["name"], match.start(), params, body)

    given = re.compile(r"(?<![\w$#.])(?P<decl>(?:const|let|var)\s+)?(?P<name>[A-Za-z_$#][\w$#.]*)\??\s*(?::(?:<[^=;(){}\n]*>|[^=;(){}<,\n])*)?"
                       r"(?P<op>[=:])(?![=>])\s*(?:(?:React\.)?(?:memo|forwardRef|useCallback)\s*(?:<[^(){};=]*>)?\(\s*)?"
                       r"(?:async\s*)?(?:<[^(){};=]*>\s*)?(?=\(|[\w$]+\s*=>)")
    default = re.compile(r"\bexport\s+(?P<name>default)\s+(?:async\s*)?(?=\(|[\w$]+\s*=>)")
    for match in [*given.finditer(code), *default.finditer(code)]:
        groups = match.groupdict()
        inside = around(pairs, match.start())
        if groups.get("op") == "=" and not groups.get("decl") and inside and code[inside[-1]] in "([":
            continue  # a default parameter
        if re.search(r"\btype\s+$", code[max(0, match.start() - 20):match.start("name")]):
            continue  # a type alias
        if code.startswith("(", match.end()):
            params, arrow = parameters(match.end(), arrow=True)
        else:
            word = re.compile(r"[\w$]+").match(code, match.end())
            params, arrow = word[0], past_space(code, word.end())
        if not code.startswith("=>", arrow):
            continue
        body = past_space(code, arrow + 2)
        if code.startswith("{", body):
            add(match["name"], match.start(), params, body)
            continue
        scope, typed = scope_of(code, pairs, match.start())
        if typed or re.match(r"(?:void|boolean|string|number|never|unknown|any|Promise)\b", code[body:body + 8]):
            continue
        if groups.get("op") == ":":  # it may as well be a type: nothing is put into it
            edit, why = None, "a property with an expression body"
        else:  # a condition that throws first, whatever the expression after it is; the types stay as they were
            throws = f"(() => {{ {THROW}; }})()"
            edit, why = (arrow + 2, arrow + 2, f" {throws} ? {throws} :"), ""
        found[arrow] = Function(scope + match["name"], " ".join(params.split()), match.start(), body, edit, why)
    return list(found.values())


def swift_functions(text: str) -> list[Function]:
    code = mask(text, swift=True)
    pairs = brackets(code)
    found: list[Function] = []
    for match in re.finditer(r"\bfunc\s+(?P<name>[^\s(<]+)\s*(?:<[^(){};=]*>\s*)?(?=\()", code):
        close = pairs.get(match.end())
        body = -1 if close is None else code.find("{", close + 1)
        between = "" if body < 0 else code[close + 1:body]
        if body < 0 or re.search(r"[};]|(?<![=!<>])=(?!=)|\b(?:func|var|let|init|case)\b", between):
            continue  # a protocol requirement has no body
        end = pairs.get(body)
        inside = "" if end is None else code[body + 1:end].strip()
        if end is not None and (not inside or inside.startswith("fatalError")):
            continue
        header = code[max(code.rfind(mark, 0, match.start()) for mark in "{};") + 1:match.start()]
        why = ("its braces do not pair" if end is None else "an opaque return type" if re.search(r"->\s*some\b", between)
               else "a result builder" if re.search(r"@\w*Builder\b", header) else "")
        edit = None if why else (body + 1, end, ' fatalError("studio stub") ')
        name = scope_of(code, pairs, match.start())[0] + match["name"]
        found.append(Function(name, " ".join(text[match.end():body].split()), match.start(), end or body, edit, why))
    return found


def added_functions(suffix: str, head: str, base: str) -> list[Function]:
    """The functions of `head` that `base`, the file before the change, does not have; one inside another new one is
    covered by it."""
    parse = python_functions if suffix in PYTHON else swift_functions if suffix in SWIFT else script_functions
    new, old = parse(head), parse(base) if base else []
    added: list[Function] = []
    for name in dict.fromkeys(item.name for item in new):
        mine = [item for item in new if item.name == name]
        had = [item.signature for item in old if item.name == name]
        surplus = len(mine) - len(had)
        if surplus > 0:
            added += ([item for item in mine if item.signature not in had] or mine)[-surplus:]
    return [item for item in added if not any(other is not item and other.edit and other.start <= item.start
                                              and item.end <= other.end for other in added)]


def parses(file: Path, text: str, stubbed: str) -> bool:
    """Whether the stubbed file is still a program: a stub that breaks the build would fail the tests and read as
    pinned. Where no parser reads the file (JSX, TSX), the stubs still change no type."""
    suffix = file.suffix.lower()
    if suffix in PYTHON:
        try:
            compile(stubbed, str(file), "exec")
        except (SyntaxError, ValueError):
            return False
        return True
    command = PARSERS.get(suffix)
    if not command or not shutil.which(command[0]):
        return True
    codes = []
    for content in (text, stubbed):
        file.write_bytes(content.encode())
        codes.append(subprocess.run([*command, str(file)], capture_output=True).returncode)
    file.write_bytes(text.encode())
    return codes[0] != 0 or codes[1] == 0  # a file the parser cannot read at all says nothing about the stub


def stub_drill(folder: Path, fork: str, head: str, paths: list[str], passes: Callable[[], bool]) -> dict[str, object]:
    """Stub each function the change adds, in the worktree at the head commit, and run the tests. The record's keys:
    `hollow` (the tests still passed), `stubbed`, `stubbed_together`, `stub_runs`, `not_stub_checked`."""
    found: list[tuple[str, str, tuple[int, int, str]]] = []
    unchecked: list[str] = []
    fields = git("diff", "--name-status", "-z", "-M", "--diff-filter=R", fork, head, cwd=folder).stdout.split("\0")
    moved = dict(zip(fields[2::3], fields[1::3]))  # a moved file's functions are compared with where it was
    for path in paths:
        file = folder / path
        suffix = file.suffix.lower()
        if not file.is_file() or file.is_symlink():
            continue
        if suffix not in PYTHON + SWIFT + SCRIPT:
            if OTHER_CODE.search(path):
                unchecked.append(f"{path}: no stub for {suffix} files")
            continue
        try:
            text = file.read_bytes().decode()
            before = git("show", f"{fork}:{moved.get(path, path)}", cwd=folder)
            added = added_functions(suffix, text, before.stdout if before.returncode == 0 else "")
        except (SyntaxError, ValueError, RecursionError):
            unchecked.append(f"{path}: it could not be read or parsed")
            continue
        for item in added:
            label = f"{path}:{item.name}"
            if not item.edit:
                unchecked.append(f"{label}: {item.why}")
            elif not parses(file, text, stub(text, [item.edit])):
                unchecked.append(f"{label}: the stubbed file does not parse")
            else:
                found.append((path, label, item.edit))
    together = found[SINGLE_STUBS:]
    batches = [[item] for item in found[:SINGLE_STUBS]] + ([together] if together else [])
    hollow: list[str] = []
    for batch in batches:
        originals = {path: (folder / path).read_bytes() for path, _, _ in batch}
        for path, original in originals.items():
            (folder / path).write_bytes(stub(original.decode(), [edit for name, _, edit in batch if name == path]).encode())
        if passes():
            hollow += [label for _, label, _ in batch]
        for path, original in originals.items():
            (folder / path).write_bytes(original)
    record = {"hollow": hollow, "stubbed": [label for _, label, _ in found[:SINGLE_STUBS]],
              "stubbed_together": [label for _, label, _ in together], "stub_runs": len(batches), "not_stub_checked": unchecked}
    return {key: value for key, value in record.items() if value}


def is_test(path: str) -> bool:
    return TEST_PATH.search(path) is not None


def status(*, spine: bool, test_cmd: str, non_test: list[str], applied: bool, passed: bool) -> str:
    """The decision, pure. `applied` and `passed` count only once the earlier rows let the drill run."""
    if not spine:
        return "skipped"
    if not test_cmd.strip() or not non_test:
        return "no_drill"
    if not applied:
        return "skipped"
    return "unpinned" if passed else "pinned"


def git(*args: str, cwd: Path | None = None, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd, input=stdin)


def drill(base: str, head: str, test_cmd: str, *, only: list[str] | None = None, setup: list[str] | None = None,
          baseline: bool = False) -> dict[str, object]:
    """Run the drill on a range and return the record. `only` narrows what is reverted to these files; `setup` commands
    run in the fresh worktree first; with `baseline` the tests must pass there before anything is reverted."""
    record: dict[str, object] = {"head": head, "base": base}
    listed = git("diff", "--name-only", "-z", "--no-renames", f"{base}...{head}", "--")
    if listed.returncode != 0:
        return {**record, "status": "skipped", "reason": f"git could not diff {base}...{head}"}
    non_test = sorted(path for path in listed.stdout.split("\0") if path and not is_test(path) and (not only or path in only))
    record["reverted"] = non_test
    if not test_cmd.strip() or not non_test:
        reason = "no test command is set" if not test_cmd.strip() else "the change has no part outside the tests"
        return {**record, "status": status(spine=True, test_cmd=test_cmd, non_test=non_test, applied=False, passed=False),
                "reason": reason}
    patch = git("--literal-pathspecs", "diff", "--binary", "--no-renames", "--no-color", "--no-ext-diff", f"{base}...{head}", "--", *non_test).stdout
    folder = Path(tempfile.mkdtemp(prefix="studio-mutation-"))
    try:
        if git("worktree", "add", "--detach", "--quiet", str(folder), head).returncode != 0:
            return {**record, "status": "skipped", "reason": f"no worktree could be made at {head[:12]}"}
        quiet = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}  # a cached .pyc could outlive the revert within one second

        def passes(command: str) -> bool:
            return subprocess.run(command, shell=True, capture_output=True, text=True, cwd=folder, env=quiet).returncode == 0
        # A fresh worktree with nothing installed fails whatever is reverted, which would read as pinned.
        failed = next((command for command in [*(setup or []), *([test_cmd] if baseline else [])] if not passes(command)), "")
        if failed:
            return {**record, "status": "no_drill", "reason": f"`{failed}` fails in a fresh worktree at the head commit"}
        applied = git("apply", "-R", "--whitespace=nowarn", "-", cwd=folder, stdin=patch).returncode == 0
        passed = applied and passes(test_cmd)
        result = status(spine=True, test_cmd=test_cmd, non_test=non_test, applied=applied, passed=passed)
        reason = {"pinned": f"`{test_cmd}` fails with the change reverted",
                  "unpinned": f"`{test_cmd}` still passes with the change reverted",
                  "skipped": "the reverse patch does not apply on the head commit"}[result]
        if result == "pinned":
            fork = git("merge-base", base, head).stdout.strip() or base
            if git("apply", "--whitespace=nowarn", "-", cwd=folder, stdin=patch).returncode == 0:  # the head commit again
                stubs = stub_drill(folder, fork, head, non_test, lambda: passes(test_cmd))
            else:
                stubs = {"not_stub_checked": ["every file: the test run changed them, so the change could not be put back"]}
            hollow = stubs.pop("hollow", [])
            record.update(stubs)
            if hollow:
                named = ", ".join(hollow[:8]) + (" and more" if len(hollow) > 8 else "")
                result, reason = "unpinned", f"`{test_cmd}` still passes with a stub that throws in: {named}"
        return {**record, "status": result, "reason": reason}
    finally:
        git("worktree", "remove", "--force", str(folder))
        shutil.rmtree(folder, ignore_errors=True)
        git("worktree", "prune")


def store() -> Path:
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    return Path(common) / "studio" / "mutation"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="the base of the range, such as origin/dev")
    parser.add_argument("--head", required=True, help="the head commit")
    parser.add_argument("--test-cmd", default="", help="profile.gates.test_cmd")
    parser.add_argument("--only", action="append", help="revert only this file (repeat); default: every file that is no test")
    parser.add_argument("--setup", action="append", help="a command to run in the fresh worktree first (repeat)")
    parser.add_argument("--baseline", action="store_true", help="the tests must pass there before anything is reverted")
    args = parser.parse_args()
    head = git("rev-parse", "--verify", "-q", f"{args.head}^{{commit}}").stdout.strip()
    if not head:
        print(f"error: no commit {args.head}", file=sys.stderr)
        return 2
    record = drill(args.base, head, args.test_cmd, only=args.only, setup=args.setup, baseline=args.baseline)
    path = store() / f"{head}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record) + "\n")
    print(json.dumps(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
