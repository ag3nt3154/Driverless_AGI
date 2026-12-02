"""rpa/scriptgen/migrate.py — convert a YAML workflow (`workflow.yaml`) to a standalone `script.py`.

One-way and done once per workflow (FR-0006), so YAML support can be removed (FR-0007). The
script does what `rpa/interpreter.py` does with the same workflow, with the same helper back end
the recorder's generator uses (`generate.py`): see wiki/design/rpa-scripts.md ("Migration").

Mapping, per step (in this order, innermost first):

- `act` -> `ctx.<act>(root, [locators], value, sensitive=True?, allow_coords=True?)`;
  `confirm:` or `sensitive: true` -> `sensitive=True`; `expect` -> one wait after it.
- `retry: N` -> a `for attempt in range(N + 1)` loop around act + expect that catches `Halt`
  and sleeps 1 s between attempts, as the interpreter does (it re-acts when the expect times
  out, which a helper kwarg cannot do). `on_fail: continue` -> `try: ... except (Halt, Denied):
  pass` around that. The root lookup stays outside both: a missing root halts, as before.
- `if_present` -> `if ctx.exists(root, [locator]):`; `for_each: "{{ p }}"` -> `for item in ...`
  around the whole step (root lookup included, once per item, as the interpreter does).
- `launch` -> `launched_N = ctx.launch(target)`; `root.*.launched_by` -> that variable;
  otherwise `ctx.window(title_re=...)` / `ctx.tab(url_re=...)` is looked up again on every step.
- params -> keyword-only `run()` args (type from the default; no default = required); template
  defaults (`{{ yesterday | date(...) }}`) -> Python expressions; secrets -> `ctx.secret(ENV)`,
  all read at the start of `run()` (the interpreter also fails before any step on a missing one).
- `{{ today }}` / `{{ yesterday }}` are the run's UTC date, as in the interpreter.
- `{{ run_dir }}` -> `runs/<UTC timestamp>` next to the script (the interpreter's run folder).

Anything with no faithful equivalent raises `MigrateError` naming it; nothing is approximated
silently. `target.image` is dropped: the interpreter never read it either.
"""
from __future__ import annotations

import json
import keyword
import math
import os
import pathlib
import re
from typing import Any

from rpa import RpaError
from rpa.model import ACTIONS, validate_locator
from rpa.scriptgen.check import check_script
from rpa.scriptgen.generate import (
    PARAM_TYPES,
    GeneratedScript,
    ScriptGenError,
    _docstring,
    _GENERATED_VAR_RE,
    _lit,
    _locators_lit,
    _regex_lit,
    _reserved_names,
    helper_block_text,
)
from rpa.scriptgen._legacy_yaml import Step, Workflow, load_workflow

__all__ = ["MigrateError", "migrate_workflow", "migrate_dir", "migrate_project"]

_TEMPLATE_RE = re.compile(r"\{\{\s*(.+?)\s*\}\}")  # legacy YAML interpolation
_SINGLE_RE = re.compile(r"^\{\{\s*([A-Za-z0-9_]+)\s*\}\}$")  # as the interpreter's for_each
_DATE_FILTER_RE = re.compile(r"^date\((.*)\)$")
_VALUE_ACTIONS = {"set_value", "type", "key", "select", "scroll", "upload"}
_EXPECT_DEFAULT_TIMEOUT = 10
_RETRY_BACKOFF = 1.0
#: Names the migrated `run()` body uses itself; a param or secret may not take them.
_BODY_NAMES = frozenset({"item", "attempt", "today", "run_dir", "datetime", "deadline", "secrets"})
_UTC_NOW = "datetime.datetime.now(datetime.timezone.utc)"
_WAIT_VALUE_EQUALS = """\
def _wait_value_equals(ctx, root, locators, wanted, timeout, allow_coords):
    ctx._mark("wait_value_equals", root, locators)

    def matches():
        try:
            element, _ = ctx._find(root, locators, allow_coords)
        except (Ambiguous, NotFound):
            return False
        return element["value"] == wanted

    ctx._poll(matches, timeout, "expect.value_equals")


"""


class MigrateError(ScriptGenError):
    """The workflow has a feature with no faithful script equivalent (the message names it)."""


def _template_in_data(value: Any, where: str) -> bool:
    try:
        return "{{" in json.dumps(value)
    except (TypeError, ValueError) as exc:
        raise MigrateError(f"{where}: {exc}") from exc


def _usable_name(name: Any, what: str) -> str:
    if not isinstance(name, str) or not name.isidentifier() or keyword.iskeyword(name) or name.startswith("_"):
        raise MigrateError(f"{what} name {name!r} is not a usable Python identifier")
    if name in _reserved_names() or name in _BODY_NAMES or _GENERATED_VAR_RE.match(name):
        raise MigrateError(f"{what} name {name!r} clashes with a builtin, a helper or a name the script uses")
    return name


class _Migrator:
    def __init__(self, workflow: Workflow):
        self.wf = workflow
        self.kinds: set[str] = set()
        self.locators: list = []
        self.uses_today = False
        self.uses_run_dir = False
        self.uses_datetime = False
        self.uses_value_equals = False
        self.launch_vars: dict[str, tuple[str, str]] = {}  # step id -> (var, kind)
        self.root_vars: dict[tuple, str] = {}
        self.params: dict[str, str] = {}  # name -> type name
        self.secret_vars: dict[str, str] = {}  # secret name -> variable

    # -- templates ------------------------------------------------------------------------

    def _name_expr(self, name: str, *, in_default: bool, loop: bool) -> tuple[str, bool]:
        """(Python expression, is it a str?) for one template name, as `render` resolves it."""
        if name in ("today", "yesterday"):
            self.uses_datetime = True
            today = f"{_UTC_NOW}.date()" if in_default else "today"
            if not in_default:
                self.uses_today = True
            if name == "today":
                return today, False
            return f"({today} - datetime.timedelta(days=1))", False
        if in_default:  # the interpreter renders defaults with nothing but today/yesterday
            raise MigrateError(f"a param default uses {{{{ {name} }}}}; only today/yesterday render there")
        if name.startswith("secrets."):
            secret = name.partition(".")[2]
            if secret not in self.secret_vars:
                raise MigrateError(f"template uses undeclared secret {name!r}")
            return self.secret_vars[secret], True
        if name == "item" and loop:
            return "item", True
        if name == "run_dir":
            self.uses_run_dir = True
            return "run_dir", False
        if name in self.params:
            return name, self.params[name] == "str"
        raise MigrateError(f"template name {{{{ {name} }}}} is not a param, secret, item, run_dir, today "
                           "or yesterday here")

    def text(self, text: Any, *, in_default: bool = False, loop: bool = False) -> str:
        """A Python expression for `text` as the interpreter renders it (a literal if no template)."""
        if not isinstance(text, str) or "{{" not in text:
            if isinstance(text, (dict, list)) and _template_in_data(text, "structured value"):
                raise MigrateError(f"a template inside a structured value {text!r}")
            return _lit(text)
        parts: list[tuple[str, bool]] = []
        secret_used = False
        pos = 0
        for match in _TEMPLATE_RE.finditer(text):
            if match.start() > pos:
                parts.append((_lit(text[pos:match.start()]), True))
            pieces = [p.strip() for p in match.group(1).split("|")]
            expr, is_str = self._name_expr(pieces[0], in_default=in_default, loop=loop)
            secret_used = secret_used or pieces[0].startswith("secrets.")
            for flt in pieces[1:]:
                m = _DATE_FILTER_RE.match(flt)
                if m is None:
                    raise MigrateError(f"unknown template filter {flt!r}")
                if pieces[0] not in ("today", "yesterday") or len(pieces) > 2:
                    raise MigrateError(f"date() filter on {pieces[0]!r} (only today/yesterday are dates)")
                expr, is_str = f"{expr}.strftime({_lit(m.group(1).strip().strip(chr(39) + chr(34)))})", True
            parts.append((expr, is_str))
            pos = match.end()
        if pos < len(text):
            parts.append((_lit(text[pos:]), True))
        if len(parts) == 1:
            expr, is_str = parts[0]
            return expr if is_str else f"str({expr})"
        joined = " + ".join(e if s else f"str({e})" for e, s in parts)
        return f"Secret({joined})" if secret_used else joined

    def locators_of(self, locs: Any, where: str) -> list:
        if locs is None:
            return []
        if not isinstance(locs, list):
            raise MigrateError(f"{where}: locators must be a list")
        for loc in locs:
            if not isinstance(loc, dict):
                raise MigrateError(f"{where}: locator must be a mapping, got {loc!r}")
            try:
                validate_locator(loc)
            except RpaError as exc:
                raise MigrateError(f"{where}: {exc}") from exc
            if _template_in_data(loc, where):
                raise MigrateError(f"{where}: a templated locator {loc!r} cannot be checked against provenance")
        self.locators.extend(locs)
        return locs

    # -- roots ----------------------------------------------------------------------------

    def root(self, step: Step, loop: bool) -> tuple[list[str], str, str]:
        """(lines that find the root, its variable, its kind) for an act step."""
        spec = step.root
        if not spec:
            raise MigrateError(f"step {step.id!r}: an act step without a root")
        kind = "window" if "window" in spec else "browser"
        sub = spec[kind] or {}
        self.kinds.add(kind)
        launched_by = sub.get("launched_by")
        if launched_by is not None:
            var, launch_kind = self.launch_vars[launched_by]
            if launch_kind != kind:
                raise MigrateError(f"step {step.id!r}: root.{kind}.launched_by {launched_by!r} launched a {launch_kind}")
            return [], var, kind
        pattern_key = "title_re" if kind == "window" else "url_re"
        pattern = sub.get(pattern_key)
        if pattern is not None and not isinstance(pattern, str):
            raise MigrateError(f"step {step.id!r}: root.{kind}.{pattern_key} must be text")
        pattern = pattern or ""
        expr = self.text(pattern, loop=loop) if "{{" in pattern else _regex_lit(pattern)
        key = (kind, expr)
        prefix = "win" if kind == "window" else "tab"
        if key not in self.root_vars:
            self.root_vars[key] = f"{prefix}_{sum(1 for k in self.root_vars if k[0] == kind) + 1}"
        var = self.root_vars[key]
        call = f"ctx.window(title_re={expr})" if kind == "window" else f"ctx.tab(url_re={expr})"
        return [f"{var} = {call}"], var, kind

    # -- expect ---------------------------------------------------------------------------

    def expect(self, step: Step, root: str, loop: bool, *, locators: str = "[]") -> list[str]:
        """At most one wait: the interpreter checks only the first key of `expect`."""
        expect = step.expect or {}
        keys = [k for k in expect if k != "timeout"]
        if not keys:
            return []
        key, spec = keys[0], expect[keys[0]]
        timeout = expect.get("timeout", _EXPECT_DEFAULT_TIMEOUT)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise MigrateError(f"step {step.id!r}: expect.timeout {timeout!r} is not a number")
        if isinstance(timeout, float) and not math.isfinite(timeout):
            raise MigrateError(f"step {step.id!r}: expect.timeout {timeout!r} must be finite")
        where = f"step {step.id!r}: expect.{key}"
        if key in ("present", "gone"):
            [loc] = self.locators_of([spec], where)
            return [f"ctx.wait_{key}({root}, {_lit([loc])}, timeout={timeout})"]
        if key == "window":
            pattern = spec.get("title_re") if isinstance(spec, dict) else spec
            if pattern is None or pattern == "":
                return []  # the interpreter treats an empty pattern as met
            if not isinstance(pattern, str):
                raise MigrateError(f"{where}: title_re must be text, got {pattern!r}")
            self.kinds.add("window")
            expr = self.text(pattern, loop=loop) if "{{" in pattern else _regex_lit(pattern)
            return [f"ctx.wait_window(title_re={expr}, timeout={timeout})"]
        if key in ("text", "value_equals"):
            wanted = spec.get("contains" if key == "text" else "value") if isinstance(spec, dict) else spec
            if not isinstance(wanted, str):
                raise MigrateError(f"{where}: {wanted!r} is not text")
            wanted_expr = self.text(wanted, loop=loop)
            if key == "value_equals":
                self.uses_value_equals = True
                return [f"_wait_value_equals(ctx, {root}, {locators}, {wanted_expr}, "
                        f"timeout={timeout}, allow_coords={step.allow_coords})"]
            return [f"ctx.wait_text({root}, {wanted_expr}, timeout={timeout})"]
        if key == "file_exists":
            path = spec.get("path") if isinstance(spec, dict) else spec
            if not isinstance(path, str):
                raise MigrateError(f"{where}: {path!r} is not a path")
            path_expr = self.text(path, loop=loop)
            return [
                f"deadline = time.monotonic() + {timeout}",
                f"while not pathlib.Path({path_expr}).exists():",
                "    if time.monotonic() >= deadline:",
                f"        raise Halt({_lit(f'expect.file_exists timed out after {timeout}s')})",
                "    ctx.sleep(ctx.poll_s)",
            ]
        raise MigrateError(f"{where}: unknown expect kind")

    # -- steps ----------------------------------------------------------------------------

    def step(self, step: Step) -> list[str]:
        loop = step.for_each is not None
        if step.launch is not None:
            block = self.launch(step, loop)
        else:
            block = self.act(step, loop)
        if loop:
            block = [f"for item in {self.for_each(step)}:", *_indent(block)]
        return [f"# {step.id}", *block]

    def for_each(self, step: Step) -> str:
        if not isinstance(step.for_each, str):
            raise MigrateError(f"step {step.id!r}: for_each must be text")
        match = _SINGLE_RE.match(step.for_each.strip())
        name = match.group(1) if match else None
        if name not in self.params or self.params[name] != "str":
            raise MigrateError(f"step {step.id!r}: for_each {step.for_each!r} must name a text or list param")
        return f"[line for line in {name}.splitlines() if line]"

    def launch(self, step: Step, loop: bool) -> list[str]:
        target = step.launch
        if not isinstance(target, str):
            raise MigrateError(f"step {step.id!r}: launch target must be text")
        literal = target.split("{{", 1)[0]
        if re.match(r"^https?://", literal):
            kind = "browser"
        elif "{{" in target or re.match(r"^(about|file):", literal):
            raise MigrateError(f"step {step.id!r}: launch {target!r} — the script would not know whether "
                               "it opens a window or a browser tab the way the interpreter decides")
        else:
            kind = "window"
        self.kinds.add(kind)
        var = f"launched_{len(self.launch_vars) + 1}"
        self.launch_vars[step.id] = (var, kind)
        lines = [f"{var} = ctx.launch({self.text(target, loop=loop)})"]
        waits = self.expect(step, var, loop)
        if waits and step.on_fail == "continue":  # only the expect may fail and continue
            waits = ["try:", *_indent(waits), "except Halt:", "    pass  # on_fail: continue"]
        return lines + waits

    def act(self, step: Step, loop: bool) -> list[str]:
        if step.act not in ACTIONS:
            raise MigrateError(f"step {step.id!r}: action {step.act!r} has no helper")
        find, root, _kind = self.root(step, loop)
        locs = self.locators_of((step.target or {}).get("locators"), f"step {step.id!r}: target")
        kw = ""
        if step.sensitive or step.confirm:
            kw += ", sensitive=True"
        if step.allow_coords:
            kw += ", allow_coords=True"

        if step.act == "close_window" and not locs:
            # The interpreter closes the root here before looking at if_present/retry.
            body = [f"ctx.close_window({root}{kw})"]
            if step.on_fail == "continue":  # a refused confirm still halts; a failed close continues
                body = ["try:", *_indent(body), "except Halt:", "    pass  # on_fail: continue"]
            return find + body

        locators = _locators_lit(locs, "    ")
        args = [root, locators]
        if step.act in _VALUE_ACTIONS:
            args.append(self.text(step.value, loop=loop))
        body = [f"ctx.{step.act}({', '.join(args)}{kw})", *self.expect(step, root, loop, locators=locators)]
        if step.retry > 0:
            attempts = step.retry + 1
            body = [
                f"for attempt in range({attempts}):",
                "    try:",
                *_indent(body, 2),
                "        break",
                "    except Halt:",
                f"        if attempt == {attempts - 1}:",
                "            raise",
                f"        ctx.sleep({_RETRY_BACKOFF})",
            ]
        if step.on_fail == "continue":
            body = ["try:", *_indent(body), "except (Halt, Denied):", "    pass  # on_fail: continue"]
        if step.if_present is not None:
            [probe] = self.locators_of([step.if_present], f"step {step.id!r}: if_present")
            coords = ", allow_coords=True" if step.allow_coords else ""
            body = [f"if ctx.exists({root}, {_lit([probe])}{coords}):", *_indent(body)]
        return find + body

    # -- the script -----------------------------------------------------------------------

    def signature(self) -> list[str]:
        sig = ["*"]
        for name, param in self.wf.params.items():
            _usable_name(name, "param")
            default = param.default
            if default is None:
                self.params[name] = "str"
                sig.append(f"{name}: str")
                continue
            if isinstance(default, list):
                if not all(isinstance(v, str) and "\n" not in v and v for v in default):
                    raise MigrateError(f"param {name!r}: a list default must hold non-empty one-line strings")
                default = "\n".join(default)
            if isinstance(default, bool):
                type_name = "bool"
            elif isinstance(default, (int, float)):
                type_name = type(default).__name__
            elif isinstance(default, str):
                type_name = "str"
            else:
                raise MigrateError(f"param {name!r}: default {default!r} cannot be a command-line argument")
            self.params[name] = type_name
            literal = self.text(default, in_default=True) if isinstance(default, str) else _lit(default)
            sig.append(f"{name}: {PARAM_TYPES[type_name]} = {literal}")
        sig.append("ctx: Ctx")
        return sig

    def build(self) -> GeneratedScript:
        wf = self.wf
        sig = self.signature()
        prelude = []
        for name, ref in wf.secrets.items():
            var = _usable_name(f"secret_{name}", "secret")
            if var in self.params:
                raise MigrateError(f"secret {name!r}: variable {var!r} clashes with a param")
            self.secret_vars[name] = var
            prelude.append(f"{var} = ctx.secret({_lit(ref.env)})")
        body: list[str] = []
        for step in wf.steps:
            body += self.step(step)
        if self.uses_today:
            prelude.insert(0, f"today = {_UTC_NOW}.date()")
        if self.uses_run_dir:
            self.uses_datetime = True
            prelude.insert(0, 'run_dir = pathlib.Path(__file__).resolve().parent / "runs" / '
                              f'({_UTC_NOW}.strftime("%Y%m%dT%H%M%S%f") + "Z")')

        templates = ["core"]
        if "window" in self.kinds:
            templates += ["lock", "uia"]
        if "browser" in self.kinds:
            templates.append("browser")
        block, version = helper_block_text(templates)
        backends = []
        if "window" in self.kinds:
            backends.append('"window": UiaBackend()')
        if "browser" in self.kinds:
            backends.append('"browser": BrowserBackend()')

        if wf.description is not None and not isinstance(wf.description, str):
            raise MigrateError("workflow description must be text")
        description = (wf.description or "").strip()
        title = f"{wf.name} — {description}" if description else wf.name
        run_lines = [*prelude, *([""] if prelude and body else []), *body] or ["pass"]
        parts = [
            "#!/usr/bin/env python",
            _docstring(f"{title}\n\nMigrated by dagi from workflow.yaml; edit it via rpa_patch."),
            f"# dagi-rpa: template_version={version} templates={','.join(templates)}",
            block,
            *(["import datetime"] if self.uses_datetime else []),
            "",
            "",
            *(_WAIT_VALUE_EQUALS.splitlines() if self.uses_value_equals else []),
            f"def run({', '.join(sig)}) -> None:",
            "    " + _docstring(description or wf.name),
            *("    " + line if line else "" for line in run_lines),
            "",
            "",
            'if __name__ == "__main__":',
            f"    raise SystemExit(main(run, name={_lit(wf.name)}, backends=lambda: {{{', '.join(backends)}}}))",
            "",
        ]
        source = "\n".join(parts)

        seen, locators = set(), []
        for loc in self.locators:
            key = json.dumps(loc, sort_keys=True, ensure_ascii=False)
            if key not in seen:
                seen.add(key)
                locators.append(loc)
        locators.sort(key=lambda loc: json.dumps(loc, sort_keys=True, ensure_ascii=False))
        provenance = {"locators": locators, "template_version": version}

        try:
            compile(source, f"<{wf.name}/script.py>", "exec")
        except SyntaxError as exc:  # a migrator bug, never the workflow's fault
            raise MigrateError(f"migrated script does not compile: {exc}") from exc
        problems = [p for p in check_script(source, provenance) if p.blocking]
        if problems:
            raise MigrateError("migrated script fails its check: "
                               + "; ".join(f"{p.kind}: {p.message}" for p in problems))
        return GeneratedScript(source=source, provenance=provenance)


def _indent(lines: list[str], levels: int = 1) -> list[str]:
    pad = "    " * levels
    return [pad + line if line else line for line in lines]


def migrate_workflow(workflow: Workflow) -> GeneratedScript:
    """`workflow` as a script; raises `MigrateError` naming the first unfaithful feature."""
    return _Migrator(workflow).build()


# -- files ----------------------------------------------------------------------------------

def migrate_dir(directory, *, force: bool = False) -> tuple[bool, str]:
    """Migrate `<directory>/workflow.yaml` in place -> (migrated?, one line for the report).

    Writes `script.py` + `provenance.json`, then renames `workflow.yaml` to `workflow.yaml.bak`.
    With `force`, an existing `script.py` is replaced, from `workflow.yaml.bak` if the YAML was
    already migrated. Nothing is written when the workflow is refused.
    """
    directory = pathlib.Path(directory)
    name = directory.name
    yaml_path, bak_path = directory / "workflow.yaml", directory / "workflow.yaml.bak"
    if (directory / "script.py").exists() and not force:
        return False, f"skipped {name}: script.py already exists (use --force to replace it)"
    source_path = yaml_path if yaml_path.is_file() else bak_path if force and bak_path.is_file() else None
    if source_path is None:
        return False, f"skipped {name}: no workflow.yaml"
    try:
        generated = migrate_workflow(load_workflow(source_path))
    except RpaError as exc:
        return False, f"skipped {name}: {exc}"
    except (OSError, ValueError) as exc:  # unreadable file or broken YAML
        return False, f"skipped {name}: cannot read {source_path.name}: {exc}"
    script = generated.write(directory)
    if source_path == yaml_path:
        os.replace(yaml_path, bak_path)
    return True, f"migrated {name} -> {script}"


def migrate_project(rpa_root, names: "list[str] | None", *, force: bool = False) -> list[tuple[bool, str]]:
    """`migrate_dir` for each named workflow, or (names=None) every folder under `rpa_root` with a
    workflow.yaml or a workflow.yaml.bak (already migrated: reported as skipped), in name order."""
    rpa_root = pathlib.Path(rpa_root)
    if names is None:
        names = sorted(p.name for p in rpa_root.iterdir() if p.is_dir() and (
            (p / "workflow.yaml").is_file() or (p / "workflow.yaml.bak").is_file())) \
            if rpa_root.is_dir() else []
    return [migrate_dir(rpa_root / name, force=force) for name in names]
