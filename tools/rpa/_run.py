"""tools/rpa/_run.py — rpa_run: run a saved `script.py` as a subprocess (FR-0004).

The script runs with dagi's own interpreter (the `dagi` env, `sys.executable`) and
`--confirm dagi`: each sensitive action prints a JSON confirm line, answered here through
the session's `ask_user` with no recommended option. Autonomous configs, sessions with no
frontend and failed asks always deny, without asking. A physical Esc (`EscWatcher`) or
dagi's own interrupt sets `cancel_event`, which terminates the subprocess (cancelled, not
a failure). The script's final JSON line carries its status, reason, evidence folder and
the windows it opened; those windows become dagi's (listed and closable afterwards).

`run_legacy_workflow` keeps the old YAML replay for `rpa_patch` until FR-0005 replaces it.
"""
from __future__ import annotations

import ast
import collections
import contextlib
import datetime as _dt
import json
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

from agent.base_tool import BaseTool
from rpa import RpaError
from rpa.hotkey import EscWatcher
from rpa.model import Root
from rpa.safety import is_allow_answer
from rpa.scriptgen.check import check_script
from rpa.scriptgen.generate import ScriptGenError, helper_block_text
from rpa.store import WorkflowStore
from rpa.workflow import Step
from tools.ui._session import UiSession

_RPA_SUBPATH = Path(".dagi") / "rpa"
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_HEADER_RE = re.compile(r"^# dagi-rpa: template_version=(\d+) templates=([\w,]+)\s*$", re.MULTILINE)

#: Exit codes of a generated script (wiki/design/rpa-scripts.md), used when it printed no result line.
_EXIT_STATUS = {0: "ok", 1: "degraded", 2: "halted", 3: "usage", 4: "cancelled", 5: "denied"}
_STOP_GRACE_S = 5.0


def _project_root(session: UiSession) -> Path:
    project_path = getattr(session.config, "project_path", None)
    if project_path is None:
        from agent import DAGI_ROOT
        project_path = DAGI_ROOT
    return Path(project_path) / _RPA_SUBPATH


def _store_for(session: UiSession) -> WorkflowStore:
    return WorkflowStore(_project_root(session))


def _error(exc: RpaError) -> str:
    return f"Error ({type(exc).__name__}): {exc}"


def _can_ask(session: UiSession) -> bool:
    if bool(getattr(session.config, "autonomous", False)):
        return False
    callbacks = session.callbacks
    return callbacks is not None and getattr(callbacks, "on_ask_user", None) is not None


def _ask_allow(session: UiSession, question: str) -> bool:
    """Ask the Admiral (no recommended option). No frontend, autonomous or a failed ask -> deny."""
    if not _can_ask(session):
        return False
    options = [
        {"label": "Allow once", "description": "Perform this one action now."},
        {"label": "Deny", "description": "Do not perform it; the run stops."},
    ]
    try:
        answer = session.callbacks.on_ask_user(question, options, None)
    except Exception:
        return False
    return is_allow_answer(answer, "Allow once")


def _confirm_for(session: UiSession):
    """`confirm` for the legacy `run_workflow` (rpa_patch's re-run until FR-0005)."""

    def confirm(step: Step, question: str) -> bool:
        return _ask_allow(session, question)

    return confirm


# -- the script and its check ---------------------------------------------------------------


def _expected_block(source: str) -> "str | None":
    """The helper block the script's header says it embeds, rebuilt from dagi's templates;
    None when the header is missing or names another template version."""
    match = _HEADER_RE.search(source)
    if match is None:
        return None
    try:
        block, version = helper_block_text(match.group(2).split(","))
    except (ScriptGenError, OSError):
        return None
    return block if version == int(match.group(1)) else None


def _check_warnings(directory: Path) -> list[str]:
    """`check_script` problems of `directory/script.py`, one line each (hand edits are warned, not refused)."""
    source = (directory / "script.py").read_text(encoding="utf-8")
    try:
        provenance = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        provenance = {}
    problems = check_script(source, provenance, old_source=_expected_block(source))
    return [f"{p.kind}" + (f" (line {p.line})" if p.line else "") + f": {p.message}" for p in problems]


_NO_DEFAULT = object()


def _run_params(source: str) -> "dict[str, object] | None":
    """run()'s parameters (ctx excluded) -> default (or `_NO_DEFAULT`); None if there is no run()."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run"), None)
    if fn is None:
        return None
    params: dict[str, object] = {}
    positional = fn.args.posonlyargs + fn.args.args
    defaults = [None] * (len(positional) - len(fn.args.defaults)) + list(fn.args.defaults)
    for arg, default in [*zip(positional, defaults), *zip(fn.args.kwonlyargs, fn.args.kw_defaults)]:
        if arg.arg == "ctx":
            continue
        if default is None:
            params[arg.arg] = _NO_DEFAULT
        else:
            try:
                params[arg.arg] = ast.literal_eval(default)
            except ValueError:
                params[arg.arg] = _NO_DEFAULT
    return params


def _flags(args: dict, params: dict) -> list[str]:
    """`{"report_date": "2026-11-29"}` -> `["--report-date", "2026-11-29"]` (bools as switches)."""
    unknown = [key for key in args if key not in params]
    if unknown:
        takes = ", ".join(params) or "no arguments"
        raise RpaError(f"unknown argument(s) {', '.join(map(repr, unknown))}; the script takes: {takes}")
    flags: list[str] = []
    for key, value in args.items():
        flag = "--" + key.replace("_", "-")
        if value is None:
            continue
        if isinstance(value, bool):
            if value:
                flags.append(flag)
            elif params[key] is True:
                flags.append("--no-" + key.replace("_", "-"))
            continue
        flags += [flag, str(value)]
    return flags


# -- running ------------------------------------------------------------------------------


def _pump(stream, sink) -> None:
    try:
        for line in stream:
            sink(line)
    except (OSError, ValueError):
        pass


def _stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(_STOP_GRACE_S)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _run_script(session: UiSession, script: Path, flags: list[str]) -> "tuple[bool, dict | None, int | None, str]":
    """Run the script; answer its confirm lines. -> (cancelled, result line, exit code, stderr tail)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    proc = subprocess.Popen(
        [sys.executable, "-u", str(script), *flags, "--confirm", "dagi"],
        cwd=str(script.parent), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    lines: "queue.Queue[str | None]" = queue.Queue()
    stderr_tail: "collections.deque[str]" = collections.deque(maxlen=40)
    out_thread = threading.Thread(target=lambda: (_pump(proc.stdout, lines.put), lines.put(None)), daemon=True)
    err_thread = threading.Thread(target=_pump, args=(proc.stderr, stderr_tail.append), daemon=True)
    out_thread.start()
    err_thread.start()

    result, cancelled = None, False
    try:
        while True:
            if session.cancel_event.is_set():
                cancelled = True
                break
            try:
                line = lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                break
            try:
                message = json.loads(line) if line.lstrip().startswith("{") else None
            except ValueError:
                message = None
            if not isinstance(message, dict):
                continue
            kind = message.get("dagi_rpa")
            if kind == "confirm":
                allowed = _ask_allow(session, str(message.get("question") or "Confirm a sensitive action?"))
                try:
                    proc.stdin.write(json.dumps({"answer": "allow" if allowed else "deny"}) + "\n")
                    proc.stdin.flush()
                except OSError:
                    pass
            elif kind == "result":
                result = message
        while not cancelled:
            try:
                proc.wait(0.1)
                break
            except subprocess.TimeoutExpired:
                cancelled = session.cancel_event.is_set()
    finally:
        if proc.poll() is None:
            _stop(proc)
        with contextlib.suppress(OSError):
            proc.stdin.close()
        err_thread.join(2.0)
    return cancelled, result, proc.returncode, "".join(stderr_tail).strip()


def _record_last_run(directory: Path, status: str, reason: "str | None", run_dir: "str | None") -> None:
    path = directory / "state.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    state["last_run"] = {
        "status": status, "reason": reason, "run_dir": run_dir,
        "time": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
    }
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _adopt_opened(session: UiSession, opened: list) -> list[str]:
    """Windows the script opened become dagi's (listed by computer_use_list_windows, closable)."""
    lines = []
    for item in opened:
        if not isinstance(item, dict):
            continue
        root_id, title = str(item.get("id") or ""), str(item.get("title") or "")
        if item.get("kind") != "window" or not root_id:
            lines.append(f"opened (in the script's own browser, not visible to computer_use tools): {title}")
            continue
        try:
            driver = session.uia()
            root = next((r for r in driver.roots() if r.id == root_id), None)
        except Exception:  # noqa: BLE001 — listing must not fail the run report
            driver, root = None, None
        if root is None:
            root = Root(id=root_id, kind="window", title=title, pid=None, url=None, app="")
        session.adopt(root)
        prefixed = session.remember(driver, root) if driver is not None else session.prefixed_id(root)
        lines.append(f"opened: {prefixed} | {root.app} | {root.title}")
    return lines


def _halt_lines(run_dir: "str | None", reason: "str | None") -> list[str]:
    halt: dict = {}
    halt_text = None
    if run_dir:
        try:
            halt_text = (Path(run_dir) / "halt.json").read_text(encoding="utf-8")
            halt = json.loads(halt_text)
        except (OSError, ValueError):
            pass
    where = f"line {halt['line']} ({halt.get('helper') or 'run'})" if halt.get("line") else "unknown"
    lines = [
        f"Step `{where}` halted: {reason or halt.get('reason') or 'halted'}. Evidence: {run_dir}. "
        "Offer the Admiral a repair (rpa_repair) — do not start it unasked."
    ]
    if halt_text:
        lines.append("halt.json:\n" + halt_text.strip())
    return lines


class RpaRunTool(BaseTool):
    name = "rpa_run"
    description = (
        "Run a saved script (.dagi/rpa/<name>/script.py) as a subprocess, with no model calls. "
        "`args` are run()'s arguments, passed as CLI flags ({\"report_date\": \"2026-11-29\"} -> "
        "--report-date 2026-11-29). Sensitive actions ask the Admiral each time. Esc stops it. "
        "On HALT, offer the Admiral a repair (rpa_repair) — never start it unasked."
    )
    _parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Script name."},
            "args": {"type": "object", "description": "run() argument name -> value."},
        },
        "required": ["name"],
    }

    def __init__(self, session: UiSession) -> None:
        self.session = session

    def run(self, name: str, args: "dict | None" = None) -> str:
        session = self.session
        session.cancel_event.clear()  # an ESC from an earlier turn must not stop this run
        if not isinstance(name, str) or not _NAME_RE.match(name):
            return f"Error (RpaError): invalid script name {name!r}"
        directory = _project_root(session) / name
        script = directory / "script.py"
        if not script.is_file():
            hint = (" (it is a YAML workflow; it runs again once migrated to a script)"
                    if (directory / "workflow.yaml").exists() else "")
            return f"Error (RpaError): unknown script {name!r}{hint}"

        source = script.read_text(encoding="utf-8")
        params = _run_params(source)
        try:
            flags = _flags(dict(args or {}), params if params is not None else {})
        except RpaError as exc:
            return _error(exc)

        lines = [f"Warning: {warning}" for warning in _check_warnings(directory)]
        if lines:
            lines.insert(0, f"Warning: {name!r} does not pass the script check (hand-edited?); running it anyway.")

        with contextlib.suppress(Exception):
            session.note_existing_windows()
        with contextlib.suppress(Exception):
            session.lock.release(session.agent_name)  # the script takes the desktop lock itself

        try:
            # Esc in the driven app (not only in dagi's window) stops the run.
            watcher = EscWatcher(session.cancel_event.set) if session.watch_escape else contextlib.nullcontext()
            with watcher:
                cancelled, result, code, stderr = _run_script(session, script, flags)
        except OSError as exc:
            return f"Error (RpaError): could not start {script}: {exc}"

        if cancelled:
            status, reason, run_dir = "cancelled", "stopped by the Admiral (Esc)", None
        elif result is not None:
            status = str(result.get("status") or "error")
            reason, run_dir = result.get("reason"), result.get("run_dir")
        elif code in _EXIT_STATUS and "Traceback (most recent call last)" not in stderr:
            status, reason, run_dir = _EXIT_STATUS[code], None, None
        else:
            status, reason, run_dir = "error", f"exit code {code}", None

        lines += _adopt_opened(session, (result or {}).get("opened") or [])
        lines.append(f"status: {status}")
        if reason and status not in ("cancelled", "halted"):
            lines.append(f"reason: {reason}")
        if status == "cancelled":
            lines.append(
                "Stopped: the Admiral pressed Esc during the run. This was a deliberate stop, "
                "not a failure — do not offer a repair or re-run unless asked."
            )
        elif status == "halted":
            lines += _halt_lines(run_dir, reason)
        elif status == "denied":
            lines.append("A sensitive action was not confirmed, so the run stopped before it.")
        elif status in ("usage", "error") and stderr:
            lines.append("stderr:\n" + stderr)

        with contextlib.suppress(OSError):
            _record_last_run(directory, status, reason, run_dir)
        return "\n".join(lines)


def run_legacy_workflow(session: UiSession, name: str, *, params: "dict | None" = None,
                        from_step: "str | None" = None, verify: bool = False) -> str:
    """The pre-FR-0004 YAML replay, used only by rpa_patch's re-run until FR-0005."""
    from rpa.interpreter import run_workflow

    session.cancel_event.clear()
    store = _store_for(session)
    if name not in store.list():
        return f"Error (RpaError): unknown workflow {name!r}"

    lines: list[str] = []
    drivers = {"window": session.uia(), "browser": session.browser()}
    with contextlib.suppress(RpaError):
        session.note_existing_windows()
    try:
        watcher = EscWatcher(session.cancel_event.set) if session.watch_escape else contextlib.nullcontext()
        with watcher:
            result = run_workflow(
                store, name, drivers=drivers, params=params or {}, confirm=_confirm_for(session),
                start_at=from_step, verify=verify, lock=session.lock, agent=session.agent_name,
                cancelled=session.cancel_event.is_set,
            )
    except RpaError as exc:
        return _error(exc)

    for root in result.launched:
        session.adopt(root)
        driver = drivers["window" if root.kind == "window" else "browser"]
        lines.append(f"opened: {session.remember(driver, root)} | {root.app} | {root.title}")

    lines.append(f"status: {result.status}")
    lines.append(f"steps: {len(result.steps)}")
    for log in result.steps:
        rung = f" (rung {log.rung_index})" if log.rung_index else ""
        lines.append(f"  {log.step_id}: {log.status}{rung}")

    if result.status == "cancelled":
        lines.append(
            f"Stopped: the Admiral pressed Esc during step `{result.halted_step}`. This was a "
            "deliberate stop, not a failure — do not offer a repair or re-run unless asked."
        )
    elif result.status == "halted":
        lines.append(
            f"Step `{result.halted_step}` halted: {result.reason}. Evidence: {result.run_dir}. "
            "Offer the Admiral a repair (rpa_repair) — do not start it unasked."
        )
    elif verify and result.status == "ok":
        lines.append("Verified.")
    return "\n".join(lines)
