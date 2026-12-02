"""Read and validate the legacy YAML format for script migration."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from rpa import RpaError
from rpa.keys import parse_chord
from rpa.model import ACTIONS, validate_locator

_TOP_KEYS = {"name", "description", "params", "secrets", "steps"}
_PARAM_KEYS = {"default"}
_SECRET_KEYS = {"env"}
_STEP_KEYS = {
    "id", "act", "launch", "root", "target", "value", "expect", "confirm",
    "sensitive", "allow_coords", "retry", "on_fail", "for_each", "if_present",
}
_ROOT_KEYS = {"window", "browser"}
_TARGET_KEYS = {"locators", "image"}
_CONFIRM_VALUES = {"once", "every_run"}
_ON_FAIL_VALUES = {"halt", "continue"}
_ID_RE = re.compile(r"^[a-z0-9_]+$")
_SECRET_REF_RE = re.compile(r"\{\{\s*secrets\.([A-Za-z0-9_]+)\s*\}\}")


@dataclass(frozen=True)
class Param:
    """A declared workflow parameter. `default` may itself be a template string."""

    default: Any = None


@dataclass(frozen=True)
class SecretRef:
    """A declared secret, resolved from an environment variable at run time only."""

    env: str


@dataclass(frozen=True)
class Step:
    """One workflow step. Exactly one of `act` / `launch` is set."""

    id: str
    act: str | None = None
    launch: str | None = None
    root: dict | None = None
    target: dict | None = None
    value: Any = None
    expect: dict | None = None
    confirm: str | None = None
    sensitive: bool = False
    allow_coords: bool = False
    retry: int = 0
    on_fail: str = "halt"
    for_each: str | None = None
    if_present: dict | None = None


@dataclass(frozen=True)
class Workflow:
    """A parsed, validated workflow."""

    name: str
    description: str = ""
    params: dict[str, Param] = field(default_factory=dict)
    secrets: dict[str, SecretRef] = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)


def _check_unknown(d: dict, allowed: set[str], ctx: str) -> None:
    for key in d:
        if key not in allowed:
            raise RpaError(f"unknown key: {ctx}{key}")


def _iter_strings(obj: Any):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _iter_strings(v)


def _check_secret_refs(obj: Any, ctx: str, declared: set[str]) -> None:
    for text in _iter_strings(obj):
        for secret_name in _SECRET_REF_RE.findall(text):
            if secret_name not in declared:
                raise RpaError(f"{ctx}undeclared secret: secrets.{secret_name}")


def parse_workflow(data: dict) -> Workflow:
    """Validate a raw YAML-loaded dict and build a `Workflow`. Raises `RpaError`."""
    if not isinstance(data, dict):
        raise RpaError("workflow: must be a mapping")
    _check_unknown(data, _TOP_KEYS, "")

    name = data.get("name")
    if not name or not isinstance(name, str):
        raise RpaError("name: is required")
    description = data.get("description", "")

    params: dict[str, Param] = {}
    for pname, pdata in (data.get("params") or {}).items():
        pdata = pdata or {}
        _check_unknown(pdata, _PARAM_KEYS, f"params.{pname}.")
        params[pname] = Param(default=pdata.get("default"))

    secrets: dict[str, SecretRef] = {}
    for sname, sdata in (data.get("secrets") or {}).items():
        sdata = sdata or {}
        _check_unknown(sdata, _SECRET_KEYS, f"secrets.{sname}.")
        env = sdata.get("env")
        if not env:
            raise RpaError(f"secrets.{sname}.env: is required")
        secrets[sname] = SecretRef(env=env)
    declared_secrets = set(secrets)

    steps: list[Step] = []
    seen_ids: set[str] = set()
    launch_ids_so_far: set[str] = set()  # for root.*.launched_by
    for i, sdata in enumerate(data.get("steps") or []):
        ctx = f"steps[{i}]."
        if not isinstance(sdata, dict):
            raise RpaError(f"{ctx[:-1]}: must be a mapping")
        if "code" in sdata:
            raise RpaError("code steps are not supported in v1")
        _check_unknown(sdata, _STEP_KEYS, ctx)

        step_id = sdata.get("id")
        if not isinstance(step_id, str) or not _ID_RE.match(step_id):
            raise RpaError(f"{ctx}id: must match ^[a-z0-9_]+$, got {step_id!r}")
        if step_id in seen_ids:
            raise RpaError(f"{ctx}id: duplicate step id {step_id!r}")
        seen_ids.add(step_id)

        act = sdata.get("act")
        launch = sdata.get("launch")
        if (act is None) == (launch is None):
            raise RpaError(f"{ctx}: exactly one of 'act' or 'launch' is required")
        if act is not None and act not in ACTIONS:
            raise RpaError(f"{ctx}act: unknown action {act!r}")
        if launch is not None:
            launch_ids_so_far.add(step_id)

        root = sdata.get("root")
        if root is not None:
            if not isinstance(root, dict):
                raise RpaError(f"{ctx}root: must be a mapping")
            _check_unknown(root, _ROOT_KEYS, f"{ctx}root.")
            if len(root) != 1:
                raise RpaError(f"{ctx}root: exactly one of 'window' or 'browser' is required")
            if "window" in root:
                _check_unknown(root["window"] or {}, {"title_re", "launched_by"}, f"{ctx}root.window.")
            else:
                _check_unknown(root["browser"] or {}, {"url_re", "launched_by"}, f"{ctx}root.browser.")
            launched_by = (root.get("window") or root.get("browser") or {}).get("launched_by")
            if launched_by is not None and launched_by not in launch_ids_so_far:
                raise RpaError(f"{ctx}root.launched_by: {launched_by!r} is not an earlier launch step")

        target = sdata.get("target")
        if target is not None:
            if not isinstance(target, dict):
                raise RpaError(f"{ctx}target: must be a mapping")
            _check_unknown(target, _TARGET_KEYS, f"{ctx}target.")
            for j, loc in enumerate(target.get("locators") or []):
                try:
                    validate_locator(loc)
                except RpaError as exc:
                    raise RpaError(f"{ctx}target.locators[{j}]: {exc}") from exc

        value = sdata.get("value")
        expect = sdata.get("expect")
        if expect is not None and not isinstance(expect, dict):
            raise RpaError(f"{ctx}expect: must be a mapping")

        confirm = sdata.get("confirm")
        if confirm is not None and confirm not in _CONFIRM_VALUES:
            raise RpaError(f"{ctx}confirm: must be 'once' or 'every_run', got {confirm!r}")

        sensitive = bool(sdata.get("sensitive", False))
        allow_coords = bool(sdata.get("allow_coords", False))
        retry = int(sdata.get("retry", 0))

        on_fail = sdata.get("on_fail", "halt")
        if on_fail not in _ON_FAIL_VALUES:
            raise RpaError(f"{ctx}on_fail: must be 'halt' or 'continue', got {on_fail!r}")

        for_each = sdata.get("for_each")
        if_present = sdata.get("if_present")
        if if_present is not None:
            try:
                validate_locator(if_present)
            except RpaError as exc:
                raise RpaError(f"{ctx}if_present: {exc}") from exc

        if act == "key" and value is not None and "{{" not in str(value):
            parse_chord(value)

        _check_secret_refs(sdata, ctx, declared_secrets)

        steps.append(Step(
            id=step_id, act=act, launch=launch, root=root, target=target, value=value,
            expect=expect, confirm=confirm, sensitive=sensitive, allow_coords=allow_coords,
            retry=retry, on_fail=on_fail, for_each=for_each, if_present=if_present,
        ))

    return Workflow(name=name, description=description, params=params, secrets=secrets, steps=steps)


def load_workflow(path: str | Path) -> Workflow:
    """Read and parse a `workflow.yaml` file."""
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return parse_workflow(data)
