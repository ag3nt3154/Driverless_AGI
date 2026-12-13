"""tests/test_rpa_tools.py — rpa_run with agent-written scripts (wiki/design/rpa-scripts.md, 2026-12-13).

Scripts are ordinary Python; rpa_run is the one RPA tool left beside computer_use_*."""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from rpa.drivers.fake import FakeDriver
from rpa.model import Root
from tools.rpa import RPA_TOOL_NAMES, RpaRunTool
from tools.ui import (
    ComputerUseInspectWindowTool,
    ComputerUseInteractWithWindowTool,
    ComputerUseListWindowsTool,
    UiSession,
)

_ROOT = Root(id="r1", kind="window", title="MyApp", pid=1, url=None, app="app.exe")

_TREE = [
    {"role": "Button", "name": "OK", "automation_id": "btnOK", "bbox": (0, 0, 50, 20)},
    {"role": "Button", "name": "Send", "automation_id": "btnSend", "bbox": (0, 30, 50, 50)},
    {"role": "Edit", "name": "Password", "automation_id": "pwd", "secure": True, "bbox": (0, 60, 50, 80)},
    {"role": "Edit", "name": "Note", "automation_id": "note", "bbox": (0, 90, 50, 110)},
    {"role": "Button", "name": "Cancel", "automation_id": "btnCancel", "bbox": (0, 120, 50, 140)},
]


class _Cfg:
    def __init__(self, project_path, autonomous: bool = False) -> None:
        self.autonomous = autonomous
        self.display_name = "dagi"
        self.model = "test-model"
        self.project_path = project_path


class _AskSpy:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def on_ask_user(self, question: str, options: list[dict], timeout) -> str:
        self.calls.append((question, options, timeout))
        return "Allow" if "Allow dagi" in question else "Allow once"


def _make_session(tmp_path):
    driver = FakeDriver({"r1": _ROOT}, {"r1": copy.deepcopy(_TREE)})
    session = UiSession(_Cfg(tmp_path), _AskSpy(), uia_driver=driver)
    return session, driver


def _observe(session, root_id, **kwargs) -> str:
    result = ComputerUseInspectWindowTool(session).run(root=root_id, **kwargs)
    output = result.output if hasattr(result, "output") else result
    return output.splitlines()[0]


def _rpa_dir(tmp_path, name="demo"):
    return tmp_path / ".dagi" / "rpa" / name


def test_listing_roots_never_starts_firefox():
    class _LazyBrowser:
        started = False
        def roots(self):
            raise AssertionError("listing started Firefox")
    session = UiSession(_Cfg(None), _AskSpy(), uia_driver=FakeDriver({}, {}), browser_driver=_LazyBrowser())
    ComputerUseListWindowsTool(session).run()


# -- rpa_run (stub scripts speaking the `--confirm dagi` JSON-line protocol) -----------

_STUB_PRELUDE = '''\
import json as _json
import sys as _sys
from pathlib import Path as _Path


def _emit(**obj):
    print(_json.dumps(obj), flush=True)


def _result(status, code, reason=None, run_dir=None, opened=()):
    _emit(dagi_rpa="result", status=status, reason=reason, run_dir=run_dir, opened=list(opened))
    _sys.exit(code)


'''


def _stub(tmp_path, body: str, *, sig: str = 'report_date: str = ""', name: str = "demo"):
    """A hand-written script.py: a `run()` with signature `sig` (for argument checks) and `body`
    as the program that actually runs."""
    directory = _rpa_dir(tmp_path, name)
    directory.mkdir(parents=True, exist_ok=True)
    source = (_STUB_PRELUDE + f"def run(*, {sig}, ctx) -> None:\n    pass\n\n\n"
              + "if __name__ == '__main__':\n" + textwrap.indent(textwrap.dedent(body), "    "))
    (directory / "script.py").write_text(source, encoding="utf-8")
    return directory


def test_rpa_run_passes_args_as_flags_plus_confirm_dagi(tmp_path):
    session, _driver = _make_session(tmp_path)
    directory = _stub(tmp_path, '''
        _Path(__file__).with_name("argv.json").write_text(_json.dumps(_sys.argv[1:]))
        _result("ok", 0)
    ''', sig='report_date: str = "", count: int = 1, dry: bool = False')

    out = RpaRunTool(session).run(name="demo", args={"report_date": "2026-11-29", "count": 3, "dry": True})

    argv = json.loads((directory / "argv.json").read_text())
    assert argv[:2] == ["--report-date", "2026-11-29"]
    assert ["--count", "3"] == argv[2:4] and "--dry" in argv
    assert argv[-2:] == ["--confirm", "dagi"]
    assert "status: ok" in out


def test_rpa_run_refuses_an_argument_the_script_does_not_take(tmp_path):
    session, _driver = _make_session(tmp_path)
    directory = _stub(tmp_path, '''
        _Path(__file__).with_name("ran").write_text("x")
        _result("ok", 0)
    ''')
    out = RpaRunTool(session).run(name="demo", args={"confirm": "allow"})
    assert out.startswith("Error") and "report_date" in out
    assert not (directory / "ran").exists()


def test_rpa_run_unknown_script_is_an_error(tmp_path):
    session, _driver = _make_session(tmp_path)
    assert RpaRunTool(session).run(name="nope").startswith("Error")


_CONFIRM_BODY = '''
    _emit(dagi_rpa="confirm", question='Confirm: click Button "Send"?')
    line = _sys.stdin.readline()
    answer = _json.loads(line).get("answer") if line.strip() else None
    if answer == "allow":
        _result("ok", 0)
    _result("denied", 5, reason="not confirmed")
'''


def test_a_confirm_line_reaches_ask_user_and_allow_continues(tmp_path):
    session, _driver = _make_session(tmp_path)
    _stub(tmp_path, _CONFIRM_BODY)
    out = RpaRunTool(session).run(name="demo", args={})
    [(question, options, _timeout)] = session.callbacks.calls
    assert 'Button "Send"' in question
    assert [o["label"] for o in options] == ["Allow once", "Deny"]
    assert not any(o.get("recommended") for o in options)
    assert "status: ok" in out


def test_a_deny_reply_ends_the_run_denied(tmp_path):
    session, _driver = _make_session(tmp_path)
    session.callbacks.on_ask_user = lambda q, o, t: "Deny"
    _stub(tmp_path, _CONFIRM_BODY)
    out = RpaRunTool(session).run(name="demo", args={})
    assert "status: denied" in out


@pytest.mark.parametrize("how", ["no_asker", "autonomous", "asker_fails", "unattended_cli"])
def test_without_an_answer_the_confirm_is_denied(tmp_path, how):
    session, _driver = _make_session(tmp_path)
    spy = session.callbacks
    if how == "no_asker":
        session.callbacks = None
    elif how == "autonomous":
        session.config.autonomous = True
    elif how == "unattended_cli":
        # The CLI without a TTY keeps the default answerer, which picks the first option
        # ("Allow once"); an approval gate must not take that as a person's yes.
        from agent.log_callbacks import build_cli_callbacks
        session.callbacks = build_cli_callbacks(False)
    else:
        session.callbacks.on_ask_user = lambda q, o, t: (_ for _ in ()).throw(TimeoutError("no answer"))
    _stub(tmp_path, _CONFIRM_BODY)
    out = RpaRunTool(session).run(name="demo", args={})
    assert "status: denied" in out
    assert spy.calls == []


def test_setting_cancel_event_terminates_the_script_and_reports_cancelled(tmp_path):
    session, _driver = _make_session(tmp_path)
    directory = _stub(tmp_path, '''
        import time as _time
        _emit(dagi_rpa="started")
        _time.sleep(60)
        _Path(__file__).with_name("finished").write_text("x")
        _result("ok", 0)
    ''')
    threading.Timer(1.0, session.cancel_event.set).start()
    started = time.monotonic()
    out = RpaRunTool(session).run(name="demo", args={})
    assert time.monotonic() - started < 20
    assert "status: cancelled" in out and "deliberate stop" in out
    assert "Offer the Admiral a repair" not in out
    assert not (directory / "finished").exists()


def test_an_earlier_esc_does_not_stop_the_next_run(tmp_path):
    session, _driver = _make_session(tmp_path)
    ComputerUseInteractWithWindowTool(session).cancel()
    assert session.cancel_event.is_set()
    _stub(tmp_path, '_result("ok", 0)\n')
    out = RpaRunTool(session).run(name="demo", args={})
    assert "status: ok" in out


def test_a_halt_reports_the_evidence_and_halt_json_and_records_last_run(tmp_path):
    session, _driver = _make_session(tmp_path)
    _stub(tmp_path, '''
        run_dir = _Path(__file__).parent / "runs" / "20261130-101500-000"
        run_dir.mkdir(parents=True)
        (run_dir / "halt.json").write_text(_json.dumps(
            {"kind": "NotFound", "reason": "no locator matched", "helper": "click", "line": 42}))
        _result("halted", 2, reason="no locator matched", run_dir=str(run_dir))
    ''')
    out = RpaRunTool(session).run(name="demo", args={})

    run_dir = _rpa_dir(tmp_path) / "runs" / "20261130-101500-000"
    assert "status: halted" in out
    assert f"Step `line 42 (click)` halted: no locator matched. Evidence: {run_dir}. " in out
    assert "offer the Admiral a repair — do not start it unasked" in out and "rpa_repair" not in out
    assert '"helper": "click"' in out  # halt.json is in the result
    state = json.loads((_rpa_dir(tmp_path) / "state.json").read_text(encoding="utf-8"))
    assert state["last_run"]["status"] == "halted"
    assert state["last_run"]["run_dir"] == str(run_dir)
    assert state["last_run"]["reason"] == "no locator matched"
    assert "time" in state["last_run"]


@pytest.mark.parametrize("code,status", [(1, "degraded"), (3, "usage"), (4, "cancelled"), (5, "denied")])
def test_exit_codes_map_to_statuses_without_a_result_line(tmp_path, code, status):
    session, _driver = _make_session(tmp_path)
    _stub(tmp_path, f'_sys.exit({code})\n')
    out = RpaRunTool(session).run(name="demo", args={})
    assert f"status: {status}" in out


def test_a_script_that_crashes_is_reported_as_an_error_with_its_stderr(tmp_path):
    session, _driver = _make_session(tmp_path)
    _stub(tmp_path, 'raise RuntimeError("boom in script")\n')
    out = RpaRunTool(session).run(name="demo", args={})
    assert "status: error" in out and "boom in script" in out


def test_windows_a_script_opened_are_dagis_afterwards(tmp_path):
    """Close them later: a run's launched windows must show up in computer_use_list_windows."""
    session, _driver = _make_session(tmp_path)
    _stub(tmp_path, '_result("ok", 0, opened=[{"kind": "window", "id": "r1", "title": "MyApp"}])\n')
    out = RpaRunTool(session).run(name="demo", args={})
    assert "opened: w:r1" in out
    assert "w:r1 | window" in ComputerUseListWindowsTool(session).run()


def test_rpa_run_releases_dagis_desktop_lock_for_the_script(tmp_path):
    session, _driver = _make_session(tmp_path)
    released = []
    session.lock.release = lambda agent: released.append(agent)
    _stub(tmp_path, '_result("ok", 0)\n')
    RpaRunTool(session).run(name="demo", args={})
    assert released == [session.agent_name]

def test_old_rpa_tools_are_gone():
    import tools.rpa
    assert RPA_TOOL_NAMES == ["rpa_run"]
    for gone in ("RpaApproveTool", "RpaRecordTool", "RpaSaveTool", "RpaPatchTool", "RpaRepairTool"):
        assert not hasattr(tools.rpa, gone), gone


def test_an_agent_written_script_on_dagi_rpa_runs_with_any_import(tmp_path):
    """A real dagi_rpa script (no backend used) with stdlib and third-party imports runs ok."""
    session, _driver = _make_session(tmp_path)
    directory = _rpa_dir(tmp_path, "agent_written")
    directory.mkdir(parents=True)
    (directory / "script.py").write_text(textwrap.dedent('''\
        import json, statistics
        import pytest  # third-party: scripts may import anything
        from dagi_rpa import Ctx, main


        def run(*, ctx: Ctx, values: str = "1,2,3") -> None:
            mean = statistics.mean(int(v) for v in values.split(","))
            (__import__("pathlib").Path(__file__).with_name("mean.json")).write_text(json.dumps(mean))


        if __name__ == "__main__":
            raise SystemExit(main(run, name="agent_written"))
    '''), encoding="utf-8")
    out = RpaRunTool(session).run(name="agent_written", args={"values": "2,4"})
    assert "status: ok" in out, out
    assert "Warning" not in out
    assert json.loads((directory / "mean.json").read_text()) == 3
    state = json.loads((directory / "state.json").read_text(encoding="utf-8"))
    assert state["last_run"]["status"] == "ok"


def test_rpa_run_puts_the_dagi_root_on_pythonpath(tmp_path):
    from agent import DAGI_ROOT
    session, _driver = _make_session(tmp_path)
    directory = _stub(tmp_path, '''
        import os as _os
        _Path(__file__).with_name("pp.txt").write_text(_os.environ.get("PYTHONPATH", ""))
        _result("ok", 0)
    ''')
    RpaRunTool(session).run(name="demo", args={})
    assert str(DAGI_ROOT) in (directory / "pp.txt").read_text().split(__import__("os").pathsep)
