#!/usr/bin/env python3
"""Revert-and-rerun: does a test pin this spine change? (spec P1-6, ported from the glendonize design.)

  mutation_check.py --base <rev> --head <sha> --test-cmd <command>

In a temporary worktree at the head commit, the part of the diff `base...head` outside the test files is
reverse-applied and the test command runs. The working tree is never touched.

  pinned     the tests fail with the change reverted and with each new function stubbed, and pass again at the end
  unpinned   the tests still pass: nothing pins it, so the builder is asked (under a delegate grant: a fix slice)
  no_drill   no test command is set, the diff has no part outside the tests, or the drill cannot tell: the tests do
             not pass twice in one worktree, or the time ran out before every new function was stubbed
  skipped    the reverse patch does not apply, or the change is not spine

The status is written to `<git dir>/studio/mutation/<head>.json`, where land.py reads it, and printed as JSON.
land.py runs this for a spine change when `profile.review.mutation` is `required` (production), and, under a live
delegate grant, for every change to product code (with --only, --setup and --baseline).
Without --baseline the tests are assumed green at the head commit: CI or land.py's local run checks that before a merge.

A revert also fails a test that only checks a new function is there. So after a `pinned` revert, each function the
change adds keeps its code and gets a stub that throws (Python, JS and TS: the first statement, or the body of a lambda
or expression arrow; Swift: the whole body), one run each. Tests that still pass: `unpinned`, and the reason names the
function. A shape that cannot be stubbed, or whose stub does not parse, keeps the revert's answer and is listed under
`not_stub_checked`.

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
import time
from pathlib import Path
from typing import Callable, NamedTuple

sys.dont_write_bytecode = True  # a __pycache__ beside this script would make the tree look dirty

STATUSES = ("pinned", "unpinned", "no_drill", "skipped")
# A test file by its path: a test folder (tests/, Tests/, __tests__/, spec/, ScoreTests/) or a test file name
# (test_x.py, x_test.go, ScoreTests.swift, ScoreTest.kt, x.test.ts, x.spec.js).
TEST_PATH = re.compile(r"(?:^|/)(?:[Tt]ests?|__tests__|[Ss]pecs?|[^/]*Tests)/"
                       r"|(?:^|/)(?:test_[^/]*\.py|[^/]*_test\.\w+|[^/]*Tests?\.(?:swift|kt|java)|[^/]*\.(?:test|spec|cy)\.\w+)$")


# The list of BH- tests whose code is not written yet (D-095). Reverted, it would excuse the very test that pins the change.
WAITING_FILE = "docs/agent/waiting-tests.txt"


# --- stubbing the functions a change adds -------------------------------------------
STUB_BUDGET = 25 * 60  # seconds after the drill starts; a new function not stubbed by then is not read as pinned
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

    def lambdas(node: ast.AST | None) -> list[ast.Lambda]:  # the value itself, or what a call that makes it is given
        if isinstance(node, ast.Call):
            return [item for argument in [*node.args, *(key.value for key in node.keywords)] for item in lambdas(argument)]
        return [node] if isinstance(node, ast.Lambda) else []

    def bound(node: ast.AST, scope: str) -> None:  # `name = lambda ...`: a function with no `def`
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            name = target.id if isinstance(target, ast.Name) else target.attr if isinstance(target, ast.Attribute) else ""
            for item in lambdas(node.value) if name else []:
                body = (at(item.body.lineno, item.body.col_offset), at(item.body.end_lineno, item.body.end_col_offset))
                found.append(Function(scope + name, ast.dump(item.args), at(item.lineno, item.col_offset),
                                      at(item.end_lineno, item.end_col_offset), (*body, "(_ for _ in ()).throw(NotImplementedError)")))

    def visit(parent: ast.AST, scope: str, local: bool = False) -> None:
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and not local:  # inside a function it is part of that one
                bound(node, scope)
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
            visit(node, f"{scope}{node.name}." if named else scope,
                  local or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))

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
    """JavaScript and TypeScript functions with a name: declarations, methods, constructors, functions given to a name,
    and, outside every function, the callbacks of a call that is given to a name. Any other callback belongs to the
    function around it."""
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
        found.setdefault(first, Function(scope + name, " ".join(params.split()), at, end,
                                         (first, first, f" if (Date.now() >= 0) {THROW};")))

    def arrow_function(name: str, at: int, params: str, arrow: int, typeable: bool) -> None:
        body = past_space(code, arrow + 2)
        if code.startswith("{", body):
            add(name, at, params, body)
            return
        scope, typed = scope_of(code, pairs, at)
        if typed or re.match(r"(?:void|boolean|string|number|never|unknown|any|Promise)\b", code[body:body + 8]):
            return
        if typeable:  # it may as well be a type: nothing is put into it
            edit, why = None, "a property with an expression body"
        else:  # a condition that throws first, whatever the expression after it is; the types stay as they were
            throws = f"(() => {{ {THROW}; }})()"
            edit, why = (arrow + 2, arrow + 2, f" {throws} ? {throws} :"), ""
        found.setdefault(arrow, Function(scope + name, " ".join(params.split()), at, body, edit, why))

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

    for match in re.finditer(r"(?<![\w$#.])constructor\s*(?=\()", code):
        params, body = parameters(match.end(), arrow=False)
        end = pairs.get(body)
        if not code.startswith("{", body) or end is None:
            continue
        parent = re.compile(r"(?<![\w$.])super\s*(?=\()").search(code, body + 1, end)
        if not parent:
            add("constructor", match.start(), params, body)
            continue
        after = pairs.get(parent.end(), end) + 1  # TypeScript allows nothing before super(), so the throw follows it
        if code[after:end].strip(" \t\r\n;"):  # a constructor that only calls super has nothing of its own
            scope = scope_of(code, pairs, match.start())[0]
            own = around(pairs, parent.start())[-1] == body
            found[after] = Function(scope + "constructor", " ".join(params.split()), match.start(), end,
                                    (after, after, f"; if (Date.now() >= 0) {THROW};") if own else None,
                                    "" if own else "super() is not a statement of the constructor")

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
        if code.startswith("=>", arrow):
            arrow_function(match["name"], match.start(), params, arrow, groups.get("op") == ":")

    # A handler wrapped in a call (`exports.GET = withAuth(async (req) => ...)`, a chain such as
    # `procedure.input(s).query(...)`) has no name of its own: it is stubbed under the name the call's answer gets.
    functions = [(item.start, item.end) for item in found.values()]
    call = re.compile(r"\s*(?:await\s+)?(?:new\s+)?[A-Za-z_$][\w$.]*\s*(?:<[^(){};=]*>\s*)?(?=\()")

    def callbacks(name: str, at: int, opening: int) -> None:  # each function among the arguments of one call
        close = pairs.get(opening, opening)
        start = i = opening + 1
        while i <= close:
            if i == close or code[i] == ",":
                argument(name, at, past_space(code, start))
                start = i + 1
            i = pairs[i] + 1 if i in pairs and i < close else i + 1

    def argument(name: str, at: int, i: int) -> None:
        head = re.compile(r"(?:async\s+)?function\b\s*\*?\s*[\w$]*\s*(?=\()").match(code, i)
        if head:
            params, body = parameters(head.end(), arrow=False)
            if code.startswith("{", body):
                add(name, at, params, body)
            return
        head = re.compile(r"(?:async\b\s*)?(?:<[^(){};=]*>\s*)?(?=\(|[\w$]+\s*=>)").match(code, i)
        if head and code.startswith("(", head.end()):
            params, arrow = parameters(head.end(), arrow=True)
            if code.startswith("=>", arrow):
                arrow_function(name, at, params, arrow, False)
                return
        word = head and re.compile(r"[\w$]+").match(code, head.end())
        if word and code.startswith("=>", past_space(code, word.end())):
            arrow_function(name, at, word[0], past_space(code, word.end()), False)
        elif call.match(code, i):
            chain(name, at, call.match(code, i).end())

    def chain(name: str, at: int, opening: int) -> None:
        while opening in pairs:
            callbacks(name, at, opening)
            # the next call of a chain (`.query(...)`) or of a curried one (`compose(a)(...)`)
            more = re.compile(r"\s*(?:\??\.\s*[\w$]+\s*(?:<[^(){};=]*>\s*)?)?(?=\()").match(code, pairs[opening] + 1)
            if not more:
                return
            opening = more.end()

    named = re.compile(r"(?<![\w$#.])(?:(?:const|let|var)\s+)?(?P<name>[A-Za-z_$#][\w$#.]*)\??\s*(?::(?:<[^=;(){}\n]*>|[^=;(){}<,\n])*)?"
                       r"(?P<op>[=:])(?![=>])" + f"(?={call.pattern})")
    for match in [*named.finditer(code), *re.finditer(r"\bexport\s+(?P<name>default)(?=\s)" + f"(?={call.pattern})", code)]:
        if not any(start < match.start() <= end for start, end in functions):  # else it is part of that function
            chain(match["name"], match.start(), call.match(code, match.end()).end())
    return list(found.values())


def swift_functions(text: str) -> list[Function]:
    """Functions, initializers, subscripts, computed properties, property observers and closure properties."""
    code = mask(text, swift=True)
    pairs = brackets(code)
    found: list[Function] = []
    stubbed = ' fatalError("studio stub") '

    def header(at: int) -> str:
        return code[max(code.rfind(mark, 0, at) for mark in "{};") + 1:at]

    def add(name: str, signature: str, at: int, body: int, edit: tuple[int, int, str] | None, why: str) -> None:
        name = scope_of(code, pairs, at)[0] + name
        found.append(Function(name, " ".join(signature.split()), at, pairs.get(body, body), edit, why))

    def idle(body: int, end: int | None) -> bool:
        inside = "" if end is None else code[body + 1:end].strip()
        return end is not None and (not inside or inside.startswith("fatalError"))

    def reason(body: int, result: str, at: int) -> str:
        return ("its braces do not pair" if body not in pairs else "an opaque return type" if re.search(r"(?:->|:)\s*some\b", result)
                else "a result builder" if re.search(r"@\w*Builder\b", header(at)) else "")

    for match in re.finditer(r"\bfunc\s+(?P<name>[^\s(<]+)\s*(?:<[^(){};=]*>\s*)?(?=\()"
                             r"|(?<![\w.])(?P<other>init[?!]?|subscript)\s*(?:<[^(){};=]*>\s*)?(?=\()", code):
        close = pairs.get(match.end())
        body = -1 if close is None else code.find("{", close + 1)
        between = "" if body < 0 else code[close + 1:body]
        if body < 0 or re.search(r"[};]|(?<![=!<>])=(?!=)|\b(?:func|var|let|init|case)\b", between):
            continue  # a protocol requirement has no body
        end = pairs.get(body)
        if idle(body, end):
            continue
        name = match["name"] or match["other"].rstrip("?!")
        if name == "subscript" and end is not None and re.match(r"\s*(?:(?:non)?mutating\s+)?(?:get|set)\b", code[body + 1:end]):
            edit = accessors(text, code, pairs, body, stubbed)
            if edit:
                add(name, text[match.end():body], match.start(), body, edit, "")
            continue
        why = reason(body, between, match.start())
        add(name, text[match.end():body], match.start(), body, None if why else (body + 1, end, stubbed), why)

    functions = [(item.start, item.end) for item in found]  # a property inside one of these is part of it

    def local(at: int) -> bool:
        return any(start < at <= end for start, end in functions)

    for match in re.finditer(r"(?<![\w.])var\s+(?P<name>\w+)\s*:", code):  # a computed property: `var x: T {`
        i, body = match.end(), -1
        while i < len(code) and code[i] not in "=;}":
            if code[i] == "{":
                body = i
            if code[i] == "{" or code[i] == "\n" and not code.startswith("{", past_space(code, i)):
                break
            i = pairs[i] + 1 if code[i] in "([" and i in pairs else i + 1
        end = pairs.get(body)
        if body < 0 or local(match.start()) or idle(body, end):
            continue
        kind = code[match.end():body]
        if end is not None and re.match(r"\s*(?:@\w+\s+)*(?:(?:non)?mutating\s+)?(?:get|set|_read|_modify)\b", code[body + 1:end]):
            edit = accessors(text, code, pairs, body, stubbed)
            if edit:  # none: `{ get set }`, a protocol requirement
                add(match["name"], kind, match.start(), body, edit, "")
            continue
        if end is not None and re.match(r"\s*(?:willSet|didSet)\b", code[body + 1:end]):
            continue  # an observed property: the next pass
        why = reason(body, ":" + kind, match.start())
        add(match["name"], kind, match.start(), body, None if why else (body + 1, end, stubbed), why)

    for match in re.finditer(r"(?<![\w.])(?:willSet|didSet)\s*(?:\(\s*\w+\s*\))?\s*(?=\{)", code):
        body, end = match.end(), pairs.get(match.end())
        names = re.findall(r"\bvar\s+(\w+)", code[:match.start()])
        if end is not None and names and not local(match.start()) and code[body + 1:end].strip():
            found.append(Function(scope_of(code, pairs, match.start())[0].rstrip(".") + f".{names[-1]}", "", match.start(), end,
                                  (body + 1, end, stubbed), ""))

    for match in re.finditer(r"(?<![\w.])(?:let|var)\s+(?P<name>\w+)\s*(?P<type>:[^={}\n]*(?:->[^={}\n]*)?)?=\s*(?=\{)", code):
        body, end = match.end(), pairs.get(match.end())
        if end is None or local(match.start()) or idle(body, end) or code.startswith("(", past_space(code, end + 1)):
            continue  # `{ ... }()` is a value made once, not a function
        takes = re.compile(r"\s*(?:\[[^\]]*\]\s*)?(?:\([^{}]*?\)|_|\w+(?:\s*,\s*\w+)*)(?:\s+(?:async|throws))*"
                           r"(?:\s*->\s*[^{}\n]+?)?\s*\bin\b").match(code, body + 1, end)
        # Without its parameters or a type to read them from, a body that only traps does not type-check.
        why = "" if takes and (match["type"] or "->" in takes[0]) else "a closure with no parameter list"
        add(match["name"], match["type"] or "", match.start(), body, None if why else (takes.end(), end, stubbed), why)
    return found


def accessors(text: str, code: str, pairs: dict[int, int], body: int, stubbed: str) -> tuple[int, int, str] | None:
    """One edit that stubs each accessor with a body of its own, so a setter stays a setter; None when none has one."""
    end = pairs[body]
    inner = [(match.end(), pairs[match.end()]) for match in re.finditer(
        r"(?<![\w.])(?:get|set|_read|_modify)\b(?:\s*\(\s*\w+\s*\))?(?:\s+(?:async|throws))*\s*(?=\{)", code[:end])
        if match.start() > body and match.end() in pairs and around(pairs, match.start())[-1] == body]
    if not inner:
        return None
    first, last, parts = inner[0][0] + 1, inner[-1][1], []
    for (opening, close), after in zip(inner, [*inner[1:], None]):
        parts += [stubbed, text[close:after[0] + 1] if after else ""]
    return first, last, "".join(parts)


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


def stub_drill(folder: Path, fork: str, head: str, paths: list[str], passes: Callable[[], bool],
               deadline: float) -> dict[str, object]:
    """Stub each function the change adds, in the worktree at the head commit, and run the tests once for each: one run
    for several would pass for a hollow one beside a tested one. The record's keys: `hollow` (the tests still passed),
    `stubbed`, `stub_runs`, `not_run` (the time ran out first), `not_stub_checked`."""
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
    hollow: list[str] = []
    stubbed: list[str] = []
    for path, label, edit in found:
        if time.monotonic() > deadline:
            break
        original = (folder / path).read_bytes()
        (folder / path).write_bytes(stub(original.decode(), [edit]).encode())
        if passes():
            hollow.append(label)
        (folder / path).write_bytes(original)
        stubbed.append(label)
    record = {"hollow": hollow, "stubbed": stubbed, "stub_runs": len(stubbed),
              "not_run": [label for _, label, _ in found[len(stubbed):]], "not_stub_checked": unchecked}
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
    deadline = time.monotonic() + STUB_BUDGET
    listed = git("diff", "--name-only", "-z", "--no-renames", f"{base}...{head}", "--")
    if listed.returncode != 0:
        return {**record, "status": "skipped", "reason": f"git could not diff {base}...{head}"}
    non_test = sorted(path for path in listed.stdout.split("\0") if path and not is_test(path) and path != WAITING_FILE
                      and (not only or path in only))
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

            if git("apply", "--whitespace=nowarn", "-", cwd=folder, stdin=patch).returncode != 0:  # the head commit again
                git("reset", "--quiet", "--hard", head, cwd=folder)  # the test run changed these files: take the commit's
                git("--literal-pathspecs", "clean", "-fdq", "--", *non_test, cwd=folder)  # a file the revert brought back
            stubs = stub_drill(folder, fork, head, non_test, lambda: passes(test_cmd), deadline)
            hollow, not_run = stubs.pop("hollow", []), stubs.pop("not_run", [])
            record.update(stubs)

            def named(labels: list[str]) -> str:
                return ", ".join(labels[:8]) + (" and more" if len(labels) > 8 else "")
            if hollow:
                result, reason = "unpinned", f"`{test_cmd}` still passes with a stub that throws in: {named(hollow)}"
            elif not_run:
                result, reason = "no_drill", (f"the time ran out before these new functions were stubbed, so nothing shows a "
                                              f"test pins them: {named(not_run)}; land the change in smaller parts")
            # A test that fails on a second run in the same folder would have failed every run above, whatever it pins.
            elif not passes(test_cmd):
                result, reason = "no_drill", (f"`{test_cmd}` passed once and then failed with the change back: the tests "
                                              "do not pass twice in the same worktree")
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
    try:
        import heavy
    except ImportError:  # land.py runs this file alone, from a temporary folder, inside its own turn and session
        sys.exit(main())
    with heavy.turn("revert-and-rerun"), heavy.session("revert-and-rerun"):
        sys.exit(main())
