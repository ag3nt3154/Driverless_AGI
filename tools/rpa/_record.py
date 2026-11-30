"""tools/rpa/_record.py — rpa_record / rpa_save: capture a computer-use session as a
trace, then generate a standalone, parameterized `script.py` from it (FR-0004).
"""
from __future__ import annotations

import ast
from pathlib import Path

from agent.base_tool import BaseTool
from rpa import RpaError
from rpa.scriptgen.generate import generate_script
from rpa.store import WorkflowStore
from rpa.trace import Recorder
from tools.ui._session import UiSession

_RPA_SUBPATH = Path(".dagi") / "rpa"


def _store_for(session: UiSession) -> WorkflowStore:
    project_path = getattr(session.config, "project_path", None)
    if project_path is None:
        from agent import DAGI_ROOT
        project_path = DAGI_ROOT
    return WorkflowStore(Path(project_path) / _RPA_SUBPATH)


def _driver_for(session: UiSession):
    def pick(root):
        return session.uia() if root.kind == "window" else session.browser()
    return pick


def _error(exc: RpaError) -> str:
    return f"Error ({type(exc).__name__}): {exc}"


def _run_def(tree: ast.Module) -> "ast.FunctionDef | None":
    return next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run"), None)


def _usage(script: Path, fn: ast.FunctionDef) -> str:
    """`python <script> --flag VALUE [--opt OPT]`, from run()'s keyword parameters."""
    parts = ["python", str(script)]
    for arg, default in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
        if arg.arg == "ctx":
            continue
        flag = "--" + arg.arg.replace("_", "-")
        is_bool = isinstance(arg.annotation, ast.Name) and arg.annotation.id == "bool"
        if is_bool:
            parts.append(f"[{flag}]")
        elif default is None:
            parts.append(f"{flag} {arg.arg.upper()}")
        else:
            parts.append(f"[{flag} {arg.arg.upper()}]")
    return " ".join(parts)


def _secret_envs(tree: ast.Module) -> list[str]:
    names = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "secret"
                and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value not in names):
            names.append(node.args[0].value)
    return names


class RpaRecordTool(BaseTool):
    name = "rpa_record"
    description = (
        "Start recording a workflow: every successful computer_use_interact_with_window, "
        "and every computer_use_list_windows "
        "launch, is appended to a trace until rpa_save. Only one recording runs at "
        "a time; refused if a script or trace already exists for this `name` "
        "(remove it or pick another name)."
    )
    _parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Workflow name (lowercase letters, digits, - or _)."},
            "goal": {"type": "string", "description": "One line describing what this workflow accomplishes."},
        },
        "required": ["name", "goal"],
    }

    def __init__(self, session: UiSession) -> None:
        self.session = session

    def run(self, name: str, goal: str) -> str:
        session = self.session
        if session.recorder is not None:
            return "Error (RpaError): already recording; call rpa_save first"
        store = _store_for(session)
        try:
            if (store.dir(name) / "script.py").exists():
                return (f"Error (RpaError): a script named {name!r} already exists; "
                        "remove it first or pick a different name")
            recorder = Recorder(store, name, goal, driver_for=_driver_for(session))
            recorder.start()
        except RpaError as exc:
            return _error(exc)
        session.recorder = recorder
        return (
            f"recording {name!r}… act with computer_use_list_windows / computer_use_inspect_window / "
            "computer_use_interact_with_window, then call rpa_save."
        )


class RpaSaveTool(BaseTool):
    name = "rpa_save"
    description = (
        "Stop the current recording and generate a standalone Python script from it "
        "(.dagi/rpa/<name>/script.py, plus provenance.json). `params` turns recorded values into "
        "run() arguments / CLI flags: {\"report_date\": {\"act\": 3, \"type\": \"str\", "
        "\"default\": \"...\"}} (`act` is the trace act number, or a list of them; type is "
        "str|int|float|bool|Path; default is optional). `secrets` reads a recorded literal from an "
        "env var instead: {\"PORTAL_PW\": {\"act\": 4}} (values typed as ${env:NAME} already are). "
        "On error the recording stays open — fix the arguments and retry."
    )
    _parameters = {
        "type": "object",
        "properties": {
            "params": {
                "type": "object",
                "description": "Argument name -> {act, type?, default?}: recorded values that become run() arguments.",
            },
            "secrets": {
                "type": "object",
                "description": "ENV_NAME -> {act}: recorded literals the script reads from the environment.",
            },
            "description": {
                "type": "string",
                "description": "One line for the script's docstring and --help (default: the recording goal).",
            },
        },
    }

    def __init__(self, session: UiSession) -> None:
        self.session = session

    def run(self, params: "dict | None" = None, secrets: "dict | None" = None,
            description: "str | None" = None) -> str:
        session = self.session
        recorder = session.recorder
        if recorder is None:
            return "Error (RpaError): not recording; call rpa_record first"

        try:
            generated = generate_script(
                recorder.entries(), name=recorder.name, description=description or recorder.goal,
                params=params or None, secrets=secrets or None,
            )
        except RpaError as exc:
            return _error(exc)  # recorder stays active: fix params/secrets and retry

        directory = _store_for(session).dir(recorder.name)
        script = generated.write(directory)
        recorder.stop()
        session.recorder = None

        tree = ast.parse(generated.source)
        fn = _run_def(tree)
        header = generated.source.splitlines()[fn.lineno - 1].rstrip(":") if fn is not None else "def run(...)"
        lines = [
            f"saved script {recorder.name!r} to {script}",
            f"usage: {_usage(script, fn) if fn is not None else f'python {script}'}",
            f"signature: {header}",
        ]
        envs = _secret_envs(tree)
        if envs:
            lines.append("needs env: " + ", ".join(envs))
        lines.append("Run it with rpa_run(name, args); edit it only through rpa_patch.")
        return "\n".join(lines)
