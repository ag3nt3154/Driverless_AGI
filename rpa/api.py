"""Read-only script views shared by the RPA CLI and Workflows sidebar."""
from __future__ import annotations

import ast
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import ClassVar

from rpa import RPA_HOME_DIRNAME, RpaError
from rpa.store import WorkflowStore

__all__ = ["Summary", "StepInfo", "Detail", "list_workflows", "workflow_detail"]


@dataclass(frozen=True)
class Summary:
    """One row for a workflow list."""

    name: str
    display_status: str
    last_run_status: str | None
    last_run_at: float | None


@dataclass(frozen=True)
class StepInfo:
    """Legacy sidebar row type, retained until FR-0008."""

    id: str
    act: str | None
    confirm: str | None
    last_rung: int | None


@dataclass(frozen=True)
class Detail:
    """A script's signature, description and last recorded run."""

    name: str
    goal: str
    signature: str
    display_status: str
    last_run: dict | None

    # FR-0008 will replace these sidebar fields. The old widget uses
    # "approved" to route the primary action to Run.
    approval_status: ClassVar[str] = "approved"
    verified: ClassVar[bool] = True
    params: ClassVar[tuple[tuple[str, object], ...]] = ()
    secret_names: ClassVar[tuple[str, ...]] = ()
    steps: ClassVar[tuple[StepInfo, ...]] = ()


def _last_run_at(last_run: dict) -> float | None:
    at = last_run.get("at")
    if isinstance(at, (float, int)):
        return at
    timestamp = last_run.get("time")
    if isinstance(timestamp, str):
        try:
            return datetime.fromisoformat(timestamp).timestamp()
        except (ValueError, OverflowError, OSError):
            pass
    return None


def list_workflows(project: Path) -> list[Summary]:
    """List scripts in name order, keeping unreadable state local to its row."""
    store = WorkflowStore(Path(project) / RPA_HOME_DIRNAME)
    summaries = []
    for name in store.list():
        try:
            last_run = store.last_run(name)
        except RpaError:
            summaries.append(Summary(name, "error", None, None))
            continue
        summaries.append(Summary(
            name,
            store.display_status(last_run),
            (last_run or {}).get("status"),
            _last_run_at(last_run or {}),
        ))
    return summaries


def workflow_detail(project: Path, name: str) -> Detail:
    """Read a script's top-level run signature without importing the script."""
    store = WorkflowStore(Path(project) / RPA_HOME_DIRNAME)
    if name not in store.list():
        raise RpaError(f"workflow {name!r}: not found")
    path = store.root / name / "script.py"
    try:
        tree = ast.parse(path.read_bytes(), filename=str(path))
    except (OSError, SyntaxError, ValueError) as exc:
        raise RpaError(f"workflow {name!r}: cannot read script.py: {exc}") from exc
    run = next((node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "run"), None)
    if run is None:
        raise RpaError(f"workflow {name!r}: script.py has no top-level run()")
    signature = f"run({ast.unparse(run.args)})"
    if run.returns is not None:
        signature += f" -> {ast.unparse(run.returns)}"
    last_run = store.last_run(name)
    return Detail(name, ast.get_docstring(tree) or "", signature, store.display_status(last_run), last_run)


def repair_request(name: str, run_dir: "str | None" = None) -> str:
    """The chat message the GUI's Repair buttons send: the agent fixes the script itself
    (agent-written scripts, wiki/design/rpa-scripts.md); there is no repair tool."""
    where = (f"Its last halt evidence is in {run_dir}." if run_dir
             else f"Its halt evidence is under .dagi/rpa/{name}/runs/ (newest folder).")
    return (f"Repair script `{name}`. {where} Read halt.json, screenshot.png and outline.txt, explore "
            f"the app with computer_use_*, then edit .dagi/rpa/{name}/script.py and rerun it with rpa_run.")
