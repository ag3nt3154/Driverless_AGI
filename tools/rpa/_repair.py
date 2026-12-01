"""tools/rpa/_repair.py — rpa_repair / rpa_patch: fix a halted (or refactor a saved) `script.py`
with a unified diff the Admiral approves in chat (FR-0005).

The model never adds a locator it did not observe: a diff may only use locators already in
`provenance.json`, or ones it names as `new_locators: [{root, obs, index}]` — elements shown by
computer_use_inspect_window this session — which this tool resolves live (session lookup +
observation + rebind, exactly like computer_use_interact_with_window) and expands with
`generate_locators`. `rpa.scriptgen.patch` applies and checks the diff; nothing is written
without an explicit allow, and nothing re-runs automatically.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from agent.base_tool import BaseTool
from rpa import RpaError
from rpa.observe import rebind
from rpa.resolver import generate_locators
from rpa.safety import is_allow_answer
from rpa.scriptgen.patch import preview_patch, write_patch
from tools.rpa._run import _NAME_RE, _can_ask, _project_root
from tools.ui._session import UiSession
from tools.ui._tools import _element_index

__all__ = ["RpaRepairTool", "RpaPatchTool"]

_TARGET_DESC_KEYS = {"root", "obs", "index"}
_CONTEXT_LINES = 8


def _error(exc: RpaError) -> str:
    return f"Error ({type(exc).__name__}): {exc}"


def _fence_diff(diff_text: str) -> str:
    """Fence `diff_text` as a ```diff block, with a longer fence than any
    backtick run already inside it (the page renders ask_user questions as
    markdown, so an unfenced diff mangles)."""
    longest = max((len(run) for run in re.findall(r"`+", diff_text)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}diff\n{diff_text.rstrip(chr(10))}\n{ticks}"


def _script_dir(session: UiSession, name) -> Path:
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise RpaError(f"invalid script name {name!r}")
    directory = _project_root(session) / name
    if not (directory / "script.py").is_file():
        raise RpaError(f"unknown script {name!r}")
    return directory


def _locators_from(session: UiSession, desc, field: str) -> list:
    """`{root, obs, index}` -> the element's generated locators, resolved live. Any
    other form is refused: a locator must come from a computer_use_inspect_window
    observation, never a literal the model invented."""
    if not isinstance(desc, dict):
        raise RpaError(f"rpa_patch: {field} must be a mapping with root/obs/index")
    extra = set(desc) - _TARGET_DESC_KEYS
    if extra:
        raise RpaError(
            f"rpa_patch: {field} may only have root/obs/index, got extra key(s) {sorted(extra)}; "
            "a locator must come from a computer_use_inspect_window observation, not a literal"
        )
    missing = _TARGET_DESC_KEYS - set(desc)
    if missing:
        raise RpaError(f"rpa_patch: {field} is missing {sorted(missing)}")

    root_id, obs_id, index = desc["root"], desc["obs"], desc["index"]
    found = session.lookup(root_id)
    if found is None:
        raise RpaError(f"rpa_patch: unknown root {root_id!r}; call computer_use_list_windows first")
    driver, root_obj = found

    before_outline = session.store.get(obs_id)
    if before_outline.root.id != root_obj.id or before_outline.root.kind != root_obj.kind:
        raise RpaError(f"rpa_patch: observation {obs_id!r} does not belong to root {root_id!r}")

    element = rebind(session.store, obs_id, _element_index(index), driver, root_obj)
    locators = generate_locators(driver, root_obj, element)
    if not locators:
        raise RpaError(f"rpa_patch: could not generate any locator for {field}")
    return locators


def _latest_halt(directory: Path) -> "tuple[Path, dict] | None":
    """The newest `runs/<ts>/halt.json` (run folders are named by time), parsed."""
    runs = directory / "runs"
    if not runs.is_dir():
        return None
    for run_dir in sorted((p for p in runs.iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True):
        path = run_dir / "halt.json"
        if path.is_file():
            try:
                return run_dir, json.loads(path.read_text(encoding="utf-8"))
            except ValueError:
                return run_dir, {}
    return None


def _numbered(source: str, line: "int | None") -> str:
    lines = source.splitlines()
    if not isinstance(line, int) or not 1 <= line <= len(lines):
        return ""
    lo, hi = max(1, line - _CONTEXT_LINES), min(len(lines), line + _CONTEXT_LINES)
    width = len(str(hi))
    return "\n".join(f"{'>' if n == line else ' '}{n:>{width}}| {lines[n - 1]}" for n in range(lo, hi + 1))


class RpaRepairTool(BaseTool):
    name = "rpa_repair"
    description = (
        "Show the latest halt of a script: the halted call's line, helper, locators and reason, the "
        "evidence files, and the script lines around it. Explore read-only first with "
        "computer_use_list_windows/computer_use_inspect_window, then fix it with rpa_patch — never "
        "edit script.py with file tools, and never approve the result yourself."
    )
    _parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Script name."},
        },
        "required": ["name"],
    }

    def __init__(self, session: UiSession) -> None:
        self.session = session

    def run(self, name: str) -> str:
        try:
            directory = _script_dir(self.session, name)
        except RpaError as exc:
            return _error(exc)
        found = _latest_halt(directory)
        if found is None:
            return f"Error (RpaError): no halt recorded for {name!r}; nothing to repair"
        run_dir, halt = found

        line = halt.get("line")
        lines = [
            f"script: {directory / 'script.py'}",
            f"halted: {halt.get('kind') or 'Halt'} in ctx.{halt.get('helper') or '?'}(...) at line {line}",
            f"reason: {halt.get('reason')}",
            f"locators: {json.dumps(halt.get('locators'), ensure_ascii=False)}",
        ]
        if halt.get("root"):
            lines.append(f"root: {json.dumps(halt['root'], ensure_ascii=False)}")
        lines.append(f"run dir: {run_dir}")
        for evidence in ("halt.json", "screenshot.png", "outline.txt"):
            if (run_dir / evidence).is_file():
                lines.append(f"{evidence.split('.')[0]}: {run_dir / evidence}")
        excerpt = _numbered((directory / "script.py").read_text(encoding="utf-8"), line)
        if excerpt:
            lines += ["", "script lines around the halt:", excerpt]
        lines += ["", (
            "Explore read-only first with computer_use_list_windows/computer_use_inspect_window to "
            "find the fix. Then call rpa_patch with a unified diff of script.py. A new locator must "
            'come from an observation: pass {"root": <root id>, "obs": "obs_N", "index": <int>} in '
            "new_locators and write the locators it resolves to (rpa_patch reports them if the diff "
            "does not match). Never edit script.py with file tools, never edit the dagi helper block, "
            "and never approve the patch yourself."
        )]
        return "\n".join(lines)


class RpaPatchTool(BaseTool):
    name = "rpa_patch"
    description = (
        "Change a saved script with a unified diff of its script.py (repair after a halt, or a "
        "refactor: arguments, loops, `if ctx.exists(...)`, helper functions). The diff may only use "
        "locators already in provenance.json or observed now: list each new element as "
        "`{\"root\": <root id>, \"obs\": \"obs_N\", \"index\": <int>}` in `new_locators` (from "
        "computer_use_inspect_window) and write the locators those resolve to. Refused with the "
        "list of problems on: an unobserved locator, an edit inside the helper block, a disallowed "
        "import or call. Otherwise shows the diff and asks the Admiral before writing; it never "
        "re-runs the script — offer rpa_run afterwards."
    )
    _parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Script name."},
            "diff": {"type": "string", "description": "Unified diff of script.py (--- / +++ / @@ hunks)."},
            "new_locators": {
                "type": "array",
                "description": "Elements observed this session whose locators the diff uses: {root, obs, index}.",
                "items": {"type": "object"},
            },
        },
        "required": ["name", "diff"],
    }

    def __init__(self, session: UiSession) -> None:
        self.session = session

    def run(self, name: str, diff: str, new_locators: "list | None" = None) -> str:
        session = self.session
        try:
            directory = _script_dir(session, name)
        except RpaError as exc:
            return _error(exc)
        if not _can_ask(session):
            return "Error (RpaError): a patch requires asking the Admiral; refused (autonomous or no frontend)"

        source = (directory / "script.py").read_bytes().decode("utf-8")
        try:
            provenance = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            provenance = {"locators": []}
        try:
            if new_locators is not None and not isinstance(new_locators, list):
                raise RpaError("rpa_patch: new_locators must be a list of {root, obs, index}")
            observed: list = []
            for i, desc in enumerate(new_locators or []):
                observed += _locators_from(session, desc, f"new_locators[{i}]")
            preview = preview_patch(source, provenance, diff if isinstance(diff, str) else "",
                                    extra_locators=observed)
        except RpaError as exc:
            return _error(exc)

        if preview.problems:
            lines = [f"Error (RpaError): patch refused; {name!r} is unchanged:"]
            lines += [f"- {p.kind}" + (f" (line {p.line})" if p.line else "") + f": {p.message}"
                      for p in preview.problems]
            if observed:
                lines.append("new_locators resolved to: "
                             + ", ".join(json.dumps(loc, ensure_ascii=False) for loc in observed))
            return "\n".join(lines)
        if preview.unchanged:
            return f"no change: this diff leaves {name!r} as it is; nothing to approve"

        question = f"Patch script {name!r}?"
        if preview.sensitive_removed:
            question += ("\n\nThis patch REMOVES a confirm gate — these actions will no longer ask "
                         "before they run:\n" + "\n".join(f"- {m}" for m in preview.sensitive_removed))
        question += f"\n\n{_fence_diff(preview.diff_text)}"
        options = [
            {"label": "Apply patch", "description": "Write this change to script.py."},
            {"label": "Reject", "description": "Do not change the script."},
        ]
        try:
            answer = session.callbacks.on_ask_user(question, options, None)
        except Exception:
            return "not patched"
        if not is_allow_answer(answer, "Apply patch"):
            return "not patched"

        try:
            write_patch(directory, preview)
        except (RpaError, OSError) as exc:
            return f"Error ({type(exc).__name__}): {exc}"
        return (f"patched {name!r}:\n{preview.diff_text}\n"
                "Not re-run. Offer the Admiral to run it with rpa_run — do not run it unasked.")
