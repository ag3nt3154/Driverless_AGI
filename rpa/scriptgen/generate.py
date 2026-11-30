"""rpa/scriptgen/generate.py — recorded trace -> standalone `script.py` + `provenance.json`.

Deterministic and straight-line: one helper call per recorded act, in order. The script
embeds only the helper templates it needs (`templates/`, copied verbatim between the helper
markers), so it runs with plain `python script.py --arg value` and imports nothing from dagi.
See wiki/design/rpa-scripts.md ("Flow" 2-3, "Script shape").

`params` and `secrets` say which recorded values become `run()` arguments or env secrets:

    params  = {"report_date": {"act": 3, "type": "str", "default": ""}}   # default optional
    secrets = {"PORTAL_PW": {"act": 4}}

`act` is the trace entry's `n` (an int, or a list of them for one value used by several acts).
A param without `default` is a required argument. A value recorded as `${env:NAME}` becomes
`ctx.secret("NAME")` on its own. The recorded literal of a param or secret act is never
written to the script or its provenance.
"""
from __future__ import annotations

import ast
import builtins
import functools
import json
import keyword
import pathlib
import re
from dataclasses import dataclass
from typing import Any

from rpa import RpaError
from rpa.model import ACTIONS, Element
from rpa.safety import is_sensitive
from rpa.trace import _title_re

__all__ = ["GeneratedScript", "ScriptGenError", "generate_script", "HELPER_START", "HELPER_END",
           "TEMPLATES_DIR", "helper_block_text"]

HELPER_START = "# --- dagi helpers (generated; do not edit) ---------------------------------"
HELPER_END = "# --- end dagi helpers ------------------------------------------------------"
TEMPLATES_DIR = pathlib.Path(__file__).parent / "templates"
TEMPLATE_ORDER = ("core", "lock", "uia", "browser")

PARAM_TYPES = {"str": "str", "int": "int", "float": "float", "bool": "bool", "Path": "pathlib.Path",
               "pathlib.Path": "pathlib.Path"}
_PY_TYPES = {"str": str, "int": int, "float": float, "bool": bool}
_VALUE_ACTIONS = {"set_value", "type", "key", "select", "scroll", "upload"}
_ENV_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_EXPECT_ORDER = ("window", "present", "value_equals")
_EXPECT_TIMEOUT = 10
_GENERATED_VAR_RE = re.compile(r"^(launched|win|tab)_\d+$")
_SHORT_SECRET = 4  # shorter secrets are matched as whole strings only (as in core.has_short_secret)


class ScriptGenError(RpaError):
    """The trace or the params/secrets cannot be turned into a script (nothing is guessed)."""


@dataclass(frozen=True)
class GeneratedScript:
    source: str
    provenance: dict

    def write(self, directory) -> pathlib.Path:
        """Write `script.py` and `provenance.json` into `directory`; returns the script path."""
        directory = pathlib.Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        script = directory / "script.py"
        with open(script, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.source)
        with open(directory / "provenance.json", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(self.provenance, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        return script


# -- literals ---------------------------------------------------------------------------

def _lit(value: Any) -> str:
    """A Python literal for JSON-shaped data, byte-stable (dict order kept, `"` strings)."""
    if value is None or isinstance(value, bool):
        return repr(value)
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_lit(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_lit(str(k))}: {_lit(v)}" for k, v in value.items()) + "}"
    raise ScriptGenError(f"cannot write {type(value).__name__} value {value!r} into a script")


def _regex_lit(pattern: str) -> str:
    """A raw string when it round-trips exactly, else an escaped one."""
    if '"' not in pattern and "\n" not in pattern and "\r" not in pattern and not pattern.endswith("\\") \
            and pattern.isprintable():
        return f'r"{pattern}"'
    return _lit(pattern)


def _docstring(text: str) -> str:
    text = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    if text.endswith('"'):
        text += " "
    return f'"""{text}"""'


def _locators_lit(locators: list, indent: str) -> str:
    if len(locators) <= 1:
        return _lit(list(locators))
    inner = "".join(f"{indent}    {_lit(loc)},\n" for loc in locators)
    return "[\n" + inner + indent + "]"


# -- templates --------------------------------------------------------------------------

def _template_text(name: str) -> str:
    return (TEMPLATES_DIR / f"{name}.py").read_text(encoding="utf-8").replace("\r\n", "\n").strip("\n")


def _template_version(text: str, name: str) -> int:
    m = re.search(r"^TEMPLATE_VERSION = (\d+)$", text, re.M)
    if not m:
        raise ScriptGenError(f"template {name} has no TEMPLATE_VERSION")
    return int(m.group(1))


def helper_block_text(templates: "list[str] | tuple[str, ...]") -> tuple[str, int]:
    """The helper block (markers included) for these templates, and its template version."""
    names = [n for n in TEMPLATE_ORDER if n in templates]
    chunks, versions = [], set()
    for name in names:
        text = _template_text(name)
        versions.add(_template_version(text, name))
        chunks.append(f"# --- template: {name} ---\n{text}")
    if len(versions) != 1:
        raise ScriptGenError(f"helper templates disagree on TEMPLATE_VERSION: {sorted(versions)}")
    return HELPER_START + "\n" + "\n\n\n".join(chunks) + "\n" + HELPER_END, versions.pop()


# -- trace reshaping (same rules as rpa/compiler.py) ------------------------------------

def _collapse_duplicate_focus(entries: list[dict]) -> list[dict]:
    """Adjacent `focus` acts on the same locators collapse to one."""
    out: list[dict] = []
    for entry in entries:
        if (out and out[-1].get("kind") == "act" and out[-1].get("action") == "focus"
                and entry.get("kind") == "act" and entry.get("action") == "focus"
                and out[-1].get("locators") == entry.get("locators")
                and out[-1].get("root") == entry.get("root")):
            continue
        out.append(entry)
    return out


def _sensitive(entry: dict) -> bool:
    if entry.get("sensitive") is True:
        return True
    before = entry.get("before") or {}
    element = Element(index=0, role=before.get("role", ""), name=before.get("name", ""), automation_id=None,
                      bbox=(0, 0, 0, 0), value=None, secure=False, interactive=True,
                      path=tuple(before.get("path", [])))
    return is_sensitive(element)


def _root_kind(desc: dict) -> str:
    if "title_re" in desc:
        return "window"
    if "url_re" in desc:
        return "browser"
    raise ScriptGenError(f"trace root has neither title_re nor url_re: {desc!r}")


# -- params and secrets -----------------------------------------------------------------

@functools.cache
def _reserved_names() -> frozenset:
    """Builtins, every top-level name of every template (imports included), run/main/ctx."""
    names = set(dir(builtins)) | {"run", "main", "ctx"}
    for template in TEMPLATE_ORDER:
        for node in ast.parse(_template_text(template)).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names |= {(a.asname or a.name).split(".")[0] for a in node.names}
    return frozenset(names)


def _acts_of(spec: dict, what: str, key: str) -> list[int]:
    acts = spec.get("act") if isinstance(spec, dict) else None
    acts = [acts] if isinstance(acts, int) and not isinstance(acts, bool) else acts
    if not isinstance(acts, list) or not acts or not all(isinstance(a, int) and not isinstance(a, bool)
                                                         for a in acts):
        raise ScriptGenError(f"{what} {key!r}: 'act' must be a trace act number or a list of them")
    return acts


def _plan_values(params: dict, secrets: dict, acts_by_n: dict[int, dict]):
    """act n -> ("param", name) | ("secret", ENV); plus the checked param specs."""
    bound: dict[int, tuple[str, str]] = {}
    specs: dict[str, dict] = {}
    for name, spec in (params or {}).items():
        if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name) or name == "ctx" \
                or name.startswith("_"):
            raise ScriptGenError(f"param name {name!r} is not a usable Python identifier")
        if name in _reserved_names() or _GENERATED_VAR_RE.match(name):
            raise ScriptGenError(f"param name {name!r} clashes with a builtin, a helper or a generated variable")
        unknown = set(spec) - {"act", "type", "default"} if isinstance(spec, dict) else {"<not a dict>"}
        if unknown:
            raise ScriptGenError(f"param {name!r}: unknown field(s) {sorted(unknown)}")
        type_name = spec.get("type", "str")
        if type_name not in PARAM_TYPES:
            raise ScriptGenError(f"param {name!r}: type must be one of {sorted(PARAM_TYPES)}, got {type_name!r}")
        if "default" in spec:
            default = spec["default"]
            expected = _PY_TYPES.get(type_name, str)
            if expected is float and isinstance(default, int) and not isinstance(default, bool):
                default = float(default)
            if not isinstance(default, expected) or (expected is int and isinstance(default, bool)):
                raise ScriptGenError(f"param {name!r}: default {default!r} is not a {type_name}")
        specs[name] = {"type": type_name, **({"default": spec["default"]} if "default" in spec else {})}
        for n in _acts_of(spec, "param", name):
            _bind(bound, acts_by_n, n, ("param", name))
    for env, spec in (secrets or {}).items():
        if not isinstance(env, str) or not _ENV_RE.match(env):
            raise ScriptGenError(f"secret name {env!r} must be an environment variable name")
        if isinstance(spec, dict) and set(spec) - {"act"}:
            raise ScriptGenError(f"secret {env!r}: unknown field(s) {sorted(set(spec) - {'act'})}")
        for n in _acts_of(spec, "secret", env):
            _bind(bound, acts_by_n, n, ("secret", env))
    return bound, specs


def _bind(bound: dict, acts_by_n: dict, n: int, what: tuple[str, str]) -> None:
    entry = acts_by_n.get(n)
    if entry is None:
        raise ScriptGenError(f"{what[0]} {what[1]!r}: no act {n} in the trace")
    if entry["action"] not in _VALUE_ACTIONS:
        raise ScriptGenError(f"{what[0]} {what[1]!r}: act {n} ({entry['action']}) takes no value")
    if n in bound:
        raise ScriptGenError(f"act {n} is bound twice: {bound[n]} and {what}")
    bound[n] = what


# -- generation -------------------------------------------------------------------------

class _Gen:
    def __init__(self, bound: dict, specs: dict, secrets: list[tuple[str, int, str]]):
        self.bound = bound
        self.specs = specs
        self.secrets = secrets  # (ENV, act n, recorded literal) of every declared secret
        self.lines: list[str] = []
        self.launch_vars: dict[int, str] = {}
        self.root_names: dict[tuple, str] = {}
        self.last_root: "tuple | None" = None
        self.kinds: set[str] = set()
        self.locators: list = []

    def emit(self, line: str) -> None:
        self.lines.append("    " + line)

    def launch(self, entry: dict) -> None:
        kind = _root_kind(entry)
        self.kinds.add(kind)
        var = f"launched_{len(self.launch_vars) + 1}"
        if entry.get("launch_id") is not None:
            self.launch_vars[entry["launch_id"]] = var
        self.emit(f"{var} = ctx.launch({_lit(entry['target'])})")
        self.last_root = ("launch", var)

    def root(self, desc: dict) -> str:
        kind = _root_kind(desc)
        self.kinds.add(kind)
        if desc.get("launch_id") in self.launch_vars:
            var = self.launch_vars[desc["launch_id"]]
            self.last_root = ("launch", var)
            return var
        pattern = desc["title_re"] if kind == "window" else desc["url_re"]
        key = (kind, pattern)
        prefix = "win" if kind == "window" else "tab"
        if key not in self.root_names:
            self.root_names[key] = f"{prefix}_{sum(1 for k in self.root_names if k[0] == kind) + 1}"
        var = self.root_names[key]
        if self.last_root != key:  # re-find a root each time the trace switches to it
            helper = f"ctx.window(title_re={_regex_lit(pattern)})" if kind == "window" \
                else f"ctx.tab(url_re={_regex_lit(pattern)})"
            self.emit(f"{var} = {helper}")
            self.last_root = key
        return var

    def value_expr(self, entry: dict) -> tuple[str, "str | None"]:
        """(expression, recorded literal that must not leak) for the act's value."""
        n, value = entry["n"], entry.get("value")
        bound = self.bound.get(n)
        literal = value if isinstance(value, str) else None
        if bound is not None and bound[0] == "secret":
            return f"ctx.secret({_lit(bound[1])})", literal
        if isinstance(value, dict) and "secret_env" in value:
            env = value["secret_env"]
            if not isinstance(env, str) or not _ENV_RE.match(env):
                raise ScriptGenError(f"act {n}: bad secret env name {env!r}")
            if bound is not None:
                raise ScriptGenError(f"act {n} reads secret {env}; it cannot also be param {bound[1]!r}")
            return f"ctx.secret({_lit(env)})", None
        if isinstance(value, dict) and value.get("secret") is True:
            raise ScriptGenError(
                f"act {n}: a password field was recorded with a literal value; declare it in "
                f"secrets (e.g. {{\"MY_PW\": {{\"act\": {n}}}}}) or re-record typing ${{env:NAME}}")
        if bound is not None:
            name = bound[1]
            type_name = self.specs[name]["type"]
            expr = name if type_name == "str" or entry["action"] == "upload" else f"str({name})"
            return expr, literal
        if isinstance(value, dict):
            raise ScriptGenError(f"act {n}: unrecognised recorded value {value!r}")
        return _lit(value), None

    def act(self, entry: dict) -> None:
        n, action = entry.get("n"), entry.get("action")
        if action not in ACTIONS:
            raise ScriptGenError(f"act {n}: action {action!r} has no helper (known: {', '.join(ACTIONS)})")
        root = self.root(entry.get("root") or {})
        locators = list(entry.get("locators") or [])
        sensitive = _sensitive(entry)
        kw = ", sensitive=True" if sensitive else ""
        if action == "close_window" and not locators:
            self.emit(f"ctx.close_window({root}{kw})")
            self.expect(entry, root, None)
            return
        if not locators:
            raise ScriptGenError(f"act {n} ({action}) was recorded without locators")
        self.locators.extend(locators)
        args = [root, _locators_lit(locators, "    ")]
        literal = None
        if action in _VALUE_ACTIONS:
            expr, literal = self.value_expr(entry)
            if not (action in ("scroll", "select") and expr == "None"):
                args.append(expr)
        self.emit(f"ctx.{action}({', '.join(args)}{kw})")
        self.expect(entry, root, literal)

    def expect(self, entry: dict, root: str, literal: "str | None") -> None:
        """At most one wait, chosen like the YAML compiler: window, then present, then value."""
        kind = _root_kind(entry.get("root") or {})
        bound = self.bound.get(entry.get("n"))
        candidates = entry.get("expect_candidates") or []
        for key in _EXPECT_ORDER:
            for cand in candidates:
                if key not in cand:
                    continue
                spec = cand[key]
                if key == "value_equals" and bound is not None and bound[0] == "param" and spec == literal:
                    name = bound[1]
                    arg = name if self.specs[name]["type"] == "str" else f"str({name})"
                    self.emit(f"ctx.wait_text({root}, {arg}, timeout={_EXPECT_TIMEOUT})")
                    return
                if (literal and _mentions(cand, literal)) or any(_mentions(cand, sec) for _, _, sec in self.secrets):
                    continue  # would bake in the recorded param value, or leak a secret
                if key == "window":
                    if kind != "window" or not isinstance(spec, str):
                        continue
                    self.emit(f"ctx.wait_window(title_re={_regex_lit(_title_re(spec))}, timeout={_EXPECT_TIMEOUT})")
                    return
                if key == "present":
                    self.locators.append(spec)
                    self.emit(f"ctx.wait_present({root}, {_lit([spec])}, timeout={_EXPECT_TIMEOUT})")
                    return
                if key == "value_equals":
                    if spec in (None, ""):
                        continue
                    self.emit(f"ctx.wait_text({root}, {_lit(str(spec))}, timeout={_EXPECT_TIMEOUT})")
                    return


def _mentions(obj: Any, secret: str) -> bool:
    """True if any string inside `obj` contains `secret` (equals it, for a short secret)."""
    if isinstance(obj, str):
        return secret in obj if len(secret) >= _SHORT_SECRET else obj == secret
    if isinstance(obj, dict):
        return any(_mentions(k, secret) or _mentions(v, secret) for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return any(_mentions(v, secret) for v in obj)
    return False


def _unregex(text: str) -> str:
    """A title/url pattern read back as text: each digit-run pattern becomes a mark, escapes are dropped."""
    return re.sub(r"\\(.)", r"\1", text.replace(r"\d+", "\x00"))


def _reveals(text: str, secret: str) -> bool:
    if _mentions(text, secret):
        return True
    marked = re.sub(r"\d+", "\x00", secret)
    if len(marked.replace("\x00", "")) < _SHORT_SECRET:
        return False
    return marked in _unregex(text) or secret in _unregex(text)


def _strings(obj: Any):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


def _check_no_secret(source: str, provenance: dict, secrets: list[tuple[str, int, str]]) -> None:
    """Refuse if a declared secret's recorded value (raw, or as a title/url pattern) is in any
    string `run()` contains or in the provenance. The helper block is not scanned: it holds no
    recorded data, and a short secret would always match somewhere in it."""
    run_def = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "run")
    texts = [(f"script.py line {n.lineno}", n.value) for n in ast.walk(run_def)
             if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    texts += [("provenance.json", t) for t in _strings(provenance)]
    for env, n, secret in secrets:
        for where, text in texts:
            if _reveals(text, secret):
                raise ScriptGenError(
                    f"secret {env} (act {n}) also appears in what the recording observed ({where}: a "
                    "locator, title, URL or wait); re-record without showing it on screen, or edit the trace")


def generate_script(entries: list[dict], *, name: str, description: str = "",
                    params: "dict | None" = None, secrets: "dict | None" = None) -> GeneratedScript:
    """Deterministic: the same arguments always give byte-identical `source` and `provenance`."""
    if not isinstance(name, str) or not name.strip() or "\n" in name or "\r" in name:
        raise ScriptGenError(f"script name must be a non-empty single line, got {name!r}")
    description = (description or "").strip()
    body = _collapse_duplicate_focus([e for e in entries if e.get("kind") != "header"])
    acts_by_n = {}
    for e in body:
        if e.get("kind") == "act":
            if e.get("n") in acts_by_n:
                raise ScriptGenError(f"trace has two acts numbered {e.get('n')}")
            acts_by_n[e.get("n")] = e
    bound, specs = _plan_values(params or {}, secrets or {}, acts_by_n)
    declared = sorted((what[1], n, acts_by_n[n]["value"]) for n, what in bound.items()
                      if what[0] == "secret" and isinstance(acts_by_n[n].get("value"), str) and acts_by_n[n]["value"])

    gen = _Gen(bound, specs, declared)
    for entry in body:
        kind = entry.get("kind")
        if kind == "launch":
            gen.launch(entry)
        elif kind == "act":
            gen.act(entry)
        else:
            raise ScriptGenError(f"unknown trace entry kind {kind!r}")

    templates = ["core"]
    if "window" in gen.kinds:
        templates += ["lock", "uia"]
    if "browser" in gen.kinds:
        templates.append("browser")
    block, version = helper_block_text(templates)

    order = sorted(specs, key=lambda p: (min(n for n, b in bound.items() if b == ("param", p)), p))
    sig = ["*"]
    for p in order:
        spec = specs[p]
        annotation = PARAM_TYPES[spec["type"]]
        if "default" in spec:
            default = spec["default"]
            default_lit = f"pathlib.Path({_lit(default)})" if annotation == "pathlib.Path" else _lit(default)
            sig.append(f"{p}: {annotation} = {default_lit}")
        else:
            sig.append(f"{p}: {annotation}")
    sig.append("ctx: Ctx")
    backends = []
    if "window" in gen.kinds:
        backends.append('"window": UiaBackend()')
    if "browser" in gen.kinds:
        backends.append('"browser": BrowserBackend()')

    title = f"{name} — {description}" if description else name
    parts = [
        "#!/usr/bin/env python",
        _docstring(f"{title}\n\nGenerated by dagi from a recording; edit it via rpa_patch."),
        f"# dagi-rpa: template_version={version} templates={','.join(templates)}",
        block,
        "",
        "",
        f"def run({', '.join(sig)}) -> None:",
        "    " + _docstring(description or name),
        *(gen.lines or ["    pass"]),
        "",
        "",
        'if __name__ == "__main__":',
        f"    raise SystemExit(main(run, name={_lit(name)}, backends=lambda: {{{', '.join(backends)}}}))",
        "",
    ]
    source = "\n".join(parts)

    seen, locators = set(), []
    for loc in gen.locators:
        key = json.dumps(loc, sort_keys=True, ensure_ascii=False)
        if key not in seen:
            seen.add(key)
            locators.append(loc)
    locators.sort(key=lambda loc: json.dumps(loc, sort_keys=True, ensure_ascii=False))
    provenance = {"locators": locators, "template_version": version}

    try:
        compile(source, f"<{name}/script.py>", "exec")
    except SyntaxError as exc:  # a generator bug, never the trace's fault
        raise ScriptGenError(f"generated script does not compile: {exc}") from exc
    _check_no_secret(source, provenance, declared)
    return GeneratedScript(source=source, provenance=provenance)
