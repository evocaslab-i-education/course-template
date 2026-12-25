"""The functions that a piece of code defines with a body: in a file, or in a code block of a text.

A definition counts at any depth, in a module, a class or an `impl`, and also when it is commented
out. A stub (`todo!()`, `raise NotImplementedError`), an elided body (`...`) and a bare signature do
not count. Python is read with its own parser; code that is not whole falls back to its lines.
"""

from __future__ import annotations

import ast
import re
import textwrap
from typing import NamedTuple


class Definition(NamedTuple):
    """One function: its name, and the type or class it is a method of ("" for none)."""

    name: str
    owner: str
    # Where the name stands in the code (Rust only).
    at: int = 0
    # Its body is a stub or left out.
    stub: bool = False
    # It comes from an excerpt, which may leave out the `impl` or class around a method.
    excerpt: bool = False


class Rebound(NamedTuple):
    """A name that Python code sets without `def`."""

    name: str
    # The class it is set in, or "".
    owner: str
    # What it gets may be a function; a number or the result of a call is none.
    function: bool
    # The module of `from <module> import <name>` without `as`: it may be the exercise itself.
    source: str | None = None


# What holds braces that are not code: comments, strings (raw ones too) and characters.
RUST_QUOTED = re.compile(
    r"""//[^\n]*
    | /\*.*?(?:\*/|\Z)
    | \bb?r(?P<hashes>\#*)".*?(?:"(?P=hashes)|\Z)
    | "(?:\\.|[^"\\])*(?:"|\Z)
    | '(?:\\(?:x[0-9a-fA-F]{2}|u\{[^}]*\}|.)|[^\\'\n])'""",
    re.DOTALL | re.VERBOSE,
)
RUST_TOKEN = re.compile(r"\bfn\s+(?P<fn>\w+)|\b(?P<head>impl\b|trait\s+(?P<trait>\w+))|[{};()\[\]]")
RUST_LEFT_OUT = re.compile(r"\s*(?:/\*[\s.…]*\*/|\.\.\.|…|(?:todo|unimplemented)!\([^()]*\);?)?\s*")
COMMENT_LINE = re.compile(r"^[ \t]*(?://[/!]?|#(?![!\[])) ?(?P<code>.*)$", re.MULTILINE)
PROMPT = re.compile(r"^(?:>>>|\.\.\.) ?", re.MULTILINE)
PYTHON_LINE = re.compile(
    r"""^[ \t]*(?:(?:async[ \t]+)?def[ \t]+(?P<name>\w+)(?P<rest>.*)
    | (?P<other>\w+)[ \t]*=[ \t]*lambda\b)""",
    re.MULTILINE | re.VERBOSE,
)
PYTHON_LEFT_OUT = re.compile(r"[^\n]*:\s*(?:\.\.\.|raise NotImplementedError)")


def blanked(code: str) -> str:
    """Return Rust code with comments, strings and characters as spaces, at the same places."""
    return RUST_QUOTED.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), code)


def implemented_type(head: str) -> str:
    """Return the type of an `impl` from the text before its brace."""
    head = head.replace("->", "  ")
    while (shorter := re.sub(r"<[^<>]*>", " ", head)) != head:
        head = shorter
    head = re.split(r"\bwhere\b", head)[0]
    names: list[str] = re.findall(r"\w+", re.split(r"\bfor\b", head)[-1])
    return names[-1] if names else ""


def rust_definitions(code: str) -> list[Definition]:
    """Return the functions of Rust code, stubs included; a signature without a body is none."""
    plain = blanked(code)
    found: list[Definition] = []
    # One entry per open bracket: the owner of what stands in it.
    owners: list[str] = [""]
    # A function, `impl` or trait whose body did not start yet, and the depth it was named at.
    waiting: tuple[re.Match[str], int] | None = None
    for token in RUST_TOKEN.finditer(plain):
        text = token[0]
        if token["fn"] or token["head"]:
            # `impl` in a signature is a type: the function keeps waiting.
            if token["fn"] or waiting is None:
                waiting = (token, len(owners))
        elif text in "([":
            owners.append(owners[-1])
        elif text in ")]}":
            # An excerpt may close more than it opened.
            owners = owners[:-1] or [""]
        elif waiting and waiting[1] == len(owners):
            head, waiting = waiting[0], None
            if text == "{" and head["fn"]:
                stub = left_out(code, plain, token.end())
                found.append(Definition(head["fn"], owners[-1], head.start("fn"), stub))
                owners.append("")
            elif text == "{":
                name = head["trait"] or implemented_type(plain[head.end() : token.start()])
                owners.append(name)
        elif text == "{":
            owners.append(owners[-1])
    return found


def rust_type(code: str, name: str) -> str:
    """Return the fields of a type that Rust code defines, in a form to compare, or ""."""
    plain = re.sub(r"#\s*\[[^\]]*\]", " ", blanked(code))
    head = re.search(rf"\b(?:struct|enum|union)\s+{re.escape(name)}\b", plain)
    if head is None:
        return ""
    depth, end = 0, len(plain)
    for sign in re.finditer(r"[{}();]", plain[head.end() :]):
        depth += {"{": 1, "(": 1, "}": -1, ")": -1}.get(sign[0], 0)
        if not depth and sign[0] in "};":
            end = head.end() + sign.end()
            break
    text = re.sub(
        r"\bpub\b(?:\s*\((?:crate|super|self|in [^)]*)\))?", " ", plain[head.start() : end]
    )
    return re.sub(r",(?=[)}])", "", re.sub(r"\s+", "", text))


def body_end(plain: str, start: int) -> int:
    """Return where the brace closes a Rust body that starts here; `plain` is `blanked` code."""
    depth = 1
    for brace in re.finditer(r"[{}]", plain[start:]):
        depth += 1 if brace[0] == "{" else -1
        if not depth:
            return start + brace.start()
    return len(plain)


def left_out(code: str, plain: str, start: int) -> bool:
    """Say whether a Rust body that starts here is a stub or not shown."""
    return RUST_LEFT_OUT.fullmatch(code[start : body_end(plain, start)]) is not None


def is_stub(body: list[ast.stmt]) -> bool:
    """Say whether a Python body is only words, `...`, `pass` or `raise NotImplementedError`."""
    return all(
        isinstance(item, ast.Pass)
        or (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant))
        or is_not_implemented(item)
        for item in body
    )


def is_not_implemented(item: ast.stmt) -> bool:
    """Say whether a statement is `raise NotImplementedError`, with a message or without."""
    if not isinstance(item, ast.Raise) or item.cause:
        return False
    error = item.exc.func if isinstance(item.exc, ast.Call) else item.exc
    return isinstance(error, ast.Name) and error.id == "NotImplementedError"


def python_tree(code: str) -> ast.Module | None:
    """Parse Python code, also an indented piece or one with prompts; None when it is not whole."""
    for text in (code, PROMPT.sub("", code)):
        try:
            return ast.parse(textwrap.dedent(text))
        except (SyntaxError, ValueError):
            continue
    return None


def python_definitions(code: str) -> list[Definition]:
    """Return the functions of Python code, stubs included; `name = lambda ...` is one too."""
    tree = python_tree(code)
    if tree is None:
        return [
            Definition(
                m["name"] or m["other"],
                "",
                stub=bool(m["name"] and PYTHON_LEFT_OUT.match(code, m.start("rest"))),
            )
            for m in PYTHON_LINE.finditer(code)
        ]
    found: list[Definition] = []

    def walk(node: ast.AST, owner: str) -> None:
        for item in ast.iter_child_nodes(node):
            inside = owner
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                found.append(Definition(item.name, owner, stub=is_stub(item.body)))
                inside = ""
            elif isinstance(item, ast.ClassDef):
                inside = item.name
            elif isinstance(item, ast.Assign | ast.AnnAssign | ast.NamedExpr) and isinstance(
                item.value, ast.Lambda
            ):
                targets = item.targets if isinstance(item, ast.Assign) else [item.target]
                found.extend(Definition(t.id, owner) for t in targets if isinstance(t, ast.Name))
            walk(item, inside)

    walk(tree, "")
    return found


def is_function_value(value: ast.expr | None) -> bool:
    """Say whether a value may be a function: a name, a lambda, `partial(...)`, not a result."""
    if isinstance(value, ast.Call):
        called = value.func
        name = called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")
        return name in {"partial", "partialmethod", "staticmethod", "classmethod"}
    if isinstance(value, ast.Tuple):
        return any(is_function_value(item) for item in value.elts)
    if isinstance(value, ast.IfExp):
        return is_function_value(value.body) or is_function_value(value.orelse)
    return isinstance(value, ast.Name | ast.Attribute | ast.Lambda)


def set_names(item: ast.AST, owner: str, *, function: bool) -> list[Rebound]:
    """Return the names that one node of Python code sets, without what stands in it."""
    match item:
        case ast.Import():
            return [
                Rebound(alias.asname or alias.name.partition(".")[0], owner, function=False)
                for alias in item.names
            ]
        case ast.ImportFrom():
            source = "." * item.level + (item.module or "")
            return [
                Rebound(name, owner, True, source if alias.name == name else None)  # noqa: FBT003
                for alias in item.names
                for name in [alias.asname or alias.name]
            ]
        case ast.ClassDef():
            return [Rebound(item.name, owner, function=True)]
        case ast.Name(ctx=ast.Store()):
            return [Rebound(item.id, owner, function)]
        case ast.Attribute(ctx=ast.Store()):
            # `Matrix.copy = ...` sets the method from outside.
            of = item.value.id if isinstance(item.value, ast.Name) else ""
            return [Rebound(item.attr, of, function)]
        case _:
            return []


def python_rebound(code: str) -> list[Rebound]:
    """Return the names that Python code sets outside functions: a value, an import, a class."""
    tree = python_tree(code)
    found: list[Rebound] = []

    def walk(node: ast.AST, owner: str, *, function: bool) -> None:
        for item in ast.iter_child_nodes(node):
            inside, value = owner, function
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                continue
            if isinstance(item, ast.ClassDef):
                inside = item.name
            elif isinstance(item, ast.Assign | ast.AnnAssign | ast.NamedExpr):
                value = is_function_value(item.value)
            found.extend(set_names(item, owner, function=function))
            walk(item, inside, function=value)

    if tree is not None:
        walk(tree, "", function=False)
    return found


def definitions(code: str, *, excerpt: bool) -> list[Definition]:
    """Return the functions with a real body that a code defines, commented-out ones included.

    The language is not asked: a label of a code block may be wrong.
    """
    commented = "\n".join(m["code"] for m in COMMENT_LINE.finditer(code))
    return [
        item._replace(excerpt=part)
        for text, part in ((code, excerpt), (commented, True))
        for item in (*rust_definitions(text), *python_definitions(text))
        if not item.stub
    ]
