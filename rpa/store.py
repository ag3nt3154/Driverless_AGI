"""Read scripts and their last recorded run under .dagi/rpa."""
from __future__ import annotations

import json
import re
from pathlib import Path

from rpa import RpaError


_NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
_RUN_STATUSES = ("ok", "degraded", "halted", "cancelled", "denied")


class WorkflowStore:
    """Script directories and run metadata for an RPA project."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def dir(self, name: str) -> Path:
        """Return the directory, creating `runs/` (and the old `crops/`) beside the script."""
        if not _NAME_RE.fullmatch(name):
            raise RpaError(f"invalid workflow name: {name!r}; expected to match {_NAME_RE.pattern}")
        path = self.root / name
        (path / "crops").mkdir(parents=True, exist_ok=True)
        (path / "runs").mkdir(parents=True, exist_ok=True)
        return path

    def list(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(
            path.name for path in self.root.iterdir()
            if _NAME_RE.fullmatch(path.name) and (path / "script.py").is_file()
        )

    def last_run(self, name: str) -> dict | None:
        if not _NAME_RE.fullmatch(name):
            raise RpaError(f"invalid workflow name: {name!r}")
        path = self.root / name / "state.json"
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise RpaError(f"workflow {name!r}: cannot read state.json: {exc}") from exc
        last_run = state.get("last_run") if isinstance(state, dict) else state
        if not isinstance(state, dict) or (last_run is not None and not isinstance(last_run, dict)):
            raise RpaError(f"workflow {name!r}: invalid run metadata in state.json")
        return last_run

    @staticmethod
    def display_status(last_run: dict | None) -> str:
        if last_run is None:
            return "never run"
        status = last_run.get("status")
        return status if status in _RUN_STATUSES else "error"
