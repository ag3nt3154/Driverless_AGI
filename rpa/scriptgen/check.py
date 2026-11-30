"""rpa/scriptgen/check.py — what a model edit to `script.py` may not do.

Replaces the YAML rule "cleanup never invents a locator" (D8) for scripts. `check_script`
parses the script with `ast` and reports:

- `locator_not_in_provenance`: a locator literal that was never observed (`provenance.json`);
- `dynamic_locator`: a locator that cannot be checked because it is built at run time (computed
  keys, `dict(...)`, a comprehension, item assignment, or locator text inside a string);
- `malformed_locator`: a locator dict with more than one key (a backend reads only the first);
- `import_not_allowed` / `forbidden_call`: code outside the small allowed set;
- `helper_block_missing` / `helper_block_changed`: the embedded helpers were edited;
- `sensitive_removed` (report only): a `sensitive=True` confirm gate was dropped, so the
  caller can say so when it asks the Admiral to approve the diff.

Only code outside the helper block is checked; the block itself must match `old_source`.
Every dict literal with a locator-kind key counts as a locator, wherever it is (a list in a
variable, a loop), not only one written inline in a helper call; anything else that could build
one at run time is refused. The check is a guard for edits the Admiral reviews as a diff, not a
sandbox. Callers must pass `old_source` (FR-0004 does): without it the helper block is not compared.
"""
from __future__ import annotations

import ast
import json
import re
from collections import Counter
from dataclasses import dataclass

from rpa.scriptgen.generate import HELPER_END, HELPER_START

__all__ = ["Problem", "check_script", "extract_locators", "ALLOWED_STDLIB", "ALLOWED_THIRD_PARTY",
           "LOCATOR_KINDS", "REPORT_ONLY"]

LOCATOR_KINDS = frozenset({"uia", "css", "aria", "coords", "ocr", "image"})
REPORT_ONLY = frozenset({"sensitive_removed"})

#: Modules the script body may import. Process, file-system-wide, network and dynamic-import
#: modules (subprocess, os, shutil, socket, urllib, ctypes, importlib, ...) are left out on
#: purpose: the helper block already does the one launch a script needs.
ALLOWED_STDLIB = frozenset({
    "__future__", "datetime", "time", "calendar", "zoneinfo", "pathlib", "re", "csv", "math",
    "decimal", "fractions", "statistics", "string", "textwrap", "itertools", "functools", "collections",
    "dataclasses", "typing", "enum", "random", "uuid",
})  # no json: it would turn a string into an unchecked locator
#: Third-party packages the backends use (wiki/design/rpa-scripts.md, "Script shape").
ALLOWED_THIRD_PARTY = frozenset({"uiautomation", "selenium", "mss", "PIL", "psutil"})
_FORBIDDEN_CALLS = frozenset({"__import__", "eval", "exec", "compile"})
_HELPERS = frozenset({
    "click", "double_click", "right_click", "set_value", "type", "key", "select", "scroll", "upload",
    "focus", "close_window", "exists", "wait_present", "wait_gone",
})


@dataclass(frozen=True)
class Problem:
    kind: str
    message: str
    line: "int | None" = None

    @property
    def blocking(self) -> bool:
        """False for problems that are only reported (the caller mentions them in the ask)."""
        return self.kind not in REPORT_ONLY


def _block_lines(source: str) -> "tuple[int, int] | None":
    """1-based (start, end) line numbers of the helper markers, or None if either is missing."""
    start = end = None
    for i, line in enumerate(source.splitlines(), start=1):
        if line.rstrip() == HELPER_START and start is None:
            start = i
        elif line.rstrip() == HELPER_END and start is not None and end is None:
            end = i
    return (start, end) if start is not None and end is not None else None


def _block_text(source: str) -> "str | None":
    span = _block_lines(source)
    if span is None:
        return None
    return "\n".join(source.splitlines()[span[0] - 1:span[1]])


def _outside(tree: ast.AST, span: "tuple[int, int] | None"):
    for node in ast.walk(tree):
        line = getattr(node, "lineno", None)
        if line is None or (span is not None and span[0] <= line <= span[1]):
            continue
        yield node


_LOCATOR_TEXT_RE = re.compile(r"""["'](?:uia|css|aria|coords|ocr|image)["']\s*:""")


def _locator_nodes(tree, span):
    """(line, locator dict | None, problem kind) for every locator, or anything that could build one.

    The kind is "" for a checkable literal locator, else `dynamic_locator` / `malformed_locator`.
    """
    nodes = list(_outside(tree, span))
    literal_keys = set()  # the key node of each single-key literal locator
    for node in nodes:
        if isinstance(node, ast.Dict):
            keys = node.keys
            if any(k is None or not isinstance(k, ast.Constant) for k in keys):
                yield node.lineno, None, "dynamic_locator"
                continue
            if not any(k.value in LOCATOR_KINDS for k in keys):
                continue
            if len(keys) != 1:
                yield node.lineno, None, "malformed_locator"
                continue
            literal_keys.add(id(keys[0]))
            try:
                yield node.lineno, ast.literal_eval(node), ""
            except ValueError:
                yield node.lineno, None, "dynamic_locator"
        elif isinstance(node, ast.DictComp):
            yield node.lineno, None, "dynamic_locator"
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict":
            yield node.lineno, None, "dynamic_locator"
        elif isinstance(node, ast.keyword) and node.arg in LOCATOR_KINDS:
            yield node.lineno, None, "dynamic_locator"
    for node in nodes:
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in literal_keys:
            if node.value in LOCATOR_KINDS or _LOCATOR_TEXT_RE.search(node.value):
                yield node.lineno, None, "dynamic_locator"


def _key(locator) -> str:
    return json.dumps(locator, sort_keys=True, ensure_ascii=False)


def extract_locators(source: str) -> list[dict]:
    """Every literal locator in the script outside the helper block, in source order."""
    tree = ast.parse(source)
    found = sorted((item for item in _locator_nodes(tree, _block_lines(source)) if item[1] is not None),
                   key=lambda item: item[0])
    return [loc for _, loc, _ in found]


def _sensitive_calls(tree, span) -> Counter:
    calls: Counter = Counter()
    for node in _outside(tree, span):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in _HELPERS):
            continue
        if not any(kw.arg == "sensitive" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                   for kw in node.keywords):
            continue
        target = node.args[1] if len(node.args) > 1 else next(
            (kw.value for kw in node.keywords if kw.arg == "locators"), node.args[0] if node.args else None)
        calls[(node.func.attr, ast.unparse(target) if target is not None else "")] += 1
    return calls


def _import_problems(tree, span) -> list[Problem]:
    problems = []
    for node in _outside(tree, span):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = ["." * node.level + (node.module or "")] if node.level else [node.module or ""]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if name.startswith(".") or top not in ALLOWED_STDLIB | ALLOWED_THIRD_PARTY:
                problems.append(Problem("import_not_allowed", f"import of {name!r} is not allowed in a script",
                                        node.lineno))
    return problems


def check_script(source: str, provenance: dict, *, old_source: "str | None" = None) -> list[Problem]:
    """Problems in `source` (an edited script.py), checked against its provenance and old text."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [Problem("syntax_error", f"script does not parse: {exc.msg}", exc.lineno)]
    span = _block_lines(source)
    problems: list[Problem] = []
    if span is None:
        problems.append(Problem("helper_block_missing", "the dagi helper block markers are missing or edited"))
    elif old_source is not None and _block_text(source) != _block_text(old_source):
        problems.append(Problem("helper_block_changed", "the dagi helper block was edited", span[0]))

    observed = {_key(loc) for loc in (provenance or {}).get("locators") or []}
    for line, loc, kind in sorted(_locator_nodes(tree, span), key=lambda item: (item[0], item[2])):
        if kind == "malformed_locator":
            problems.append(Problem(kind, "a locator must have exactly one key (uia/css/aria/coords/ocr/image)",
                                    line))
        elif kind:
            problems.append(Problem(kind, "a locator built at run time cannot be checked against the "
                                    "recording; write it as a literal", line))
        elif _key(loc) not in observed:
            problems.append(Problem("locator_not_in_provenance",
                                    f"locator {_key(loc)} was never observed in a recording", line))

    problems += _import_problems(tree, span)
    for node in _outside(tree, span):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
            problems.append(Problem("forbidden_call", f"{node.func.id}() is not allowed in a script", node.lineno))

    if old_source is not None:
        try:
            old_tree = ast.parse(old_source)
        except SyntaxError:
            old_tree = None
        if old_tree is not None:
            new_calls = _sensitive_calls(tree, span)
            for (helper, target), count in sorted(_sensitive_calls(old_tree, _block_lines(old_source)).items()):
                if new_calls[(helper, target)] < count:
                    problems.append(Problem("sensitive_removed",
                                            f"sensitive=True was removed from ctx.{helper}(..., {target})"))
    return problems
