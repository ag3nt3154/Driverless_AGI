"""tests/test_rpa_tools.py — rpa_record / rpa_save / rpa_run through UiSession + FakeDriver,
end to end with the real computer_use_interact_with_window tool (FR-0004: scripts, no approval)."""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import textwrap
import threading
import time

import pytest

from rpa.drivers.fake import FakeDriver
from rpa.model import Root
from rpa.store import WorkflowStore
from rpa.workflow import parse_workflow
from tools.rpa import RPA_TOOL_NAMES, RpaRecordTool, RpaRunTool, RpaSaveTool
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


def _record_note(session, value="hello"):
    """Record: launch r1, set the Note field to `value`."""
    RpaRecordTool(session).run(name="demo", goal="fill the note")
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")
    out = ComputerUseInteractWithWindowTool(session).run(
        root="w:r1", target=3, action="set_value", obs=obs, value=value)
    assert out.startswith("ok"), out


def _trace_acts(tmp_path):
    lines = (_rpa_dir(tmp_path) / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if json.loads(line)["kind"] == "act"]


# -- rpa_record / rpa_save ---------------------------------------------------


def test_rpa_record_refuses_when_already_recording(tmp_path):
    session, _driver = _make_session(tmp_path)
    out1 = RpaRecordTool(session).run(name="demo", goal="export")
    assert out1.startswith("recording")
    out2 = RpaRecordTool(session).run(name="other", goal="x")
    assert out2.startswith("Error")


def test_rpa_save_without_recording_is_an_error(tmp_path):
    session, _driver = _make_session(tmp_path)
    out = RpaSaveTool(session).run()
    assert out.startswith("Error")


def test_record_then_save_writes_a_runnable_parameterized_script(tmp_path):
    session, _driver = _make_session(tmp_path)
    _record_note(session)
    [act] = _trace_acts(tmp_path)

    result = RpaSaveTool(session).run(params={"note_text": {"act": act["n"], "default": "hello"}},
                                     description="Fill the note")

    directory = _rpa_dir(tmp_path)
    script = directory / "script.py"
    assert script.is_file() and (directory / "provenance.json").is_file()
    assert not (directory / "workflow.yaml").exists()
    assert session.recorder is None
    assert str(script) in result
    assert "--note-text" in result                         # the CLI usage line
    assert 'def run(*, note_text: str = "hello", ctx: Ctx) -> None' in result  # the run() signature
    provenance = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
    assert {"uia": {"automation_id": "note"}} in provenance["locators"]

    proc = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "--note-text" in proc.stdout


def test_failed_or_refused_act_adds_nothing_to_the_trace(tmp_path):
    session, _driver = _make_session(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    RpaRecordTool(session).run(name="demo", goal="g")
    obs = _observe(session, "w:r1")
    result = ComputerUseInteractWithWindowTool(session).run(root="w:r1", target=999, action="click", obs=obs)
    assert result.startswith("Error")
    assert _trace_acts(tmp_path) == []
    RpaSaveTool(session).run()
    source = (_rpa_dir(tmp_path) / "script.py").read_text(encoding="utf-8")
    assert "ctx.click(" not in source


def test_secure_value_is_an_env_secret_and_the_canary_is_in_no_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DAGI_TEST_PW", "s3cr3t-canary")
    session, _driver = _make_session(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    RpaRecordTool(session).run(name="demo", goal="g")
    obs = _observe(session, "w:r1")
    ComputerUseInteractWithWindowTool(session).run(
        root="w:r1", target=2, action="set_value", obs=obs, value="${env:DAGI_TEST_PW}")

    result = RpaSaveTool(session).run()

    directory = _rpa_dir(tmp_path)
    for path in directory.rglob("*"):
        if path.is_file():
            assert "s3cr3t" not in path.read_text(encoding="utf-8", errors="replace"), path
    assert "s3cr3t" not in result
    assert 'ctx.secret("DAGI_TEST_PW")' in (directory / "script.py").read_text(encoding="utf-8")
    assert "DAGI_TEST_PW" in result  # the result names the env var the script needs


def test_send_button_is_generated_with_sensitive_true(tmp_path):
    session, _driver = _make_session(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    RpaRecordTool(session).run(name="demo", goal="g")
    obs = _observe(session, "w:r1")
    ComputerUseInteractWithWindowTool(session).run(root="w:r1", target=1, action="click", obs=obs)
    RpaSaveTool(session).run()
    source = (_rpa_dir(tmp_path) / "script.py").read_text(encoding="utf-8")
    run_body = source.split("def run(", 1)[1]
    assert "sensitive=True" in run_body


def test_duplicate_recording_name_refused_unless_removed(tmp_path):
    session, _driver = _make_session(tmp_path)
    _record_note(session)
    RpaSaveTool(session).run()

    assert RpaRecordTool(session).run(name="demo", goal="again").startswith("Error")

    shutil.rmtree(_rpa_dir(tmp_path))
    assert RpaRecordTool(session).run(name="demo", goal="again").startswith("recording")


def test_rpa_save_error_keeps_recording_active(tmp_path):
    session, _driver = _make_session(tmp_path)
    _record_note(session)

    result = RpaSaveTool(session).run(params={"note_text": {"act": 999}})
    assert result.startswith("Error")
    assert session.recorder is not None
    assert not (_rpa_dir(tmp_path) / "script.py").exists()

    assert RpaSaveTool(session).run().startswith("saved script")
    assert session.recorder is None


def test_rpa_save_has_no_cleanup_parameter(tmp_path):
    session, _driver = _make_session(tmp_path)
    assert "cleanup" not in RpaSaveTool(session)._parameters["properties"]
    assert set(RpaSaveTool(session)._parameters["properties"]) == {"params", "secrets", "description"}


def test_same_trace_saved_twice_is_byte_identical_script(tmp_path):
    session, _driver = _make_session(tmp_path)
    _record_note(session)
    RpaSaveTool(session).run()
    first = (_rpa_dir(tmp_path) / "script.py").read_bytes()

    shutil.rmtree(_rpa_dir(tmp_path))
    session2, _driver2 = _make_session(tmp_path)
    _record_note(session2)
    RpaSaveTool(session2).run()
    assert (_rpa_dir(tmp_path) / "script.py").read_bytes() == first


def test_an_act_that_closes_its_own_root_is_still_recorded(tmp_path, monkeypatch):
    from rpa import RpaError
    session, driver = _make_session(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    RpaRecordTool(session).run(name="demo", goal="close it")
    obs = _observe(session, "w:r1")
    real_act = driver.act

    def act_then_vanish(root, el, action, value=None):
        real_act(root, el, action, value)
        monkeypatch.setattr(driver, "outline", lambda *a, **k: (_ for _ in ()).throw(RpaError("gone")))

    monkeypatch.setattr(driver, "act", act_then_vanish)
    out = ComputerUseInteractWithWindowTool(session).run(root="w:r1", target=4, action="close_window", obs=obs)
    assert out.startswith("ok: close_window")
    acts = _trace_acts(tmp_path)
    assert [a["action"] for a in acts] == ["close_window"] and acts[0]["expect_candidates"] == []


def test_locators_come_from_the_ui_before_the_act(tmp_path, monkeypatch):
    """The click makes a second "OK" appear; the recorded role+name locator must still
    be the one that was unique when the button was clicked."""
    session, driver = _make_session(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    RpaRecordTool(session).run(name="demo", goal="click ok")
    obs = _observe(session, "w:r1")
    real_act = driver.act

    def act_then_add_twin(root, el, action, value=None):
        real_act(root, el, action, value)
        driver._trees["r1"].insert(0, {"role": "Button", "name": "OK", "bbox": (0, 200, 50, 220)})

    monkeypatch.setattr(driver, "act", act_then_add_twin)
    ComputerUseInteractWithWindowTool(session).run(root="w:r1", target=0, action="click", obs=obs)
    [act] = _trace_acts(tmp_path)
    assert {"uia": {"automation_id": "btnOK"}} in act["locators"]
    assert {"uia": {"role": "Button", "name": "OK"}} in act["locators"]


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


def _stub(tmp_path, body: str, *, sig: str = 'report_date: str = ""', locators=None, name: str = "demo"):
    """A hand-written script.py: a `run()` with signature `sig` (for argument checks) and `body`
    as the program that actually runs."""
    directory = _rpa_dir(tmp_path, name)
    directory.mkdir(parents=True, exist_ok=True)
    source = (_STUB_PRELUDE + f"def run(*, {sig}, ctx) -> None:\n    pass\n\n\n"
              + "if __name__ == '__main__':\n" + textwrap.indent(textwrap.dedent(body), "    "))
    (directory / "script.py").write_text(source, encoding="utf-8")
    (directory / "provenance.json").write_text(json.dumps({"locators": locators or [], "template_version": 1}),
                                               encoding="utf-8")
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


@pytest.mark.parametrize("how", ["no_asker", "autonomous", "asker_fails"])
def test_without_an_answer_the_confirm_is_denied(tmp_path, how):
    session, _driver = _make_session(tmp_path)
    spy = session.callbacks
    if how == "no_asker":
        session.callbacks = None
    elif how == "autonomous":
        session.config.autonomous = True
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


def test_a_hand_edited_script_with_an_unknown_locator_runs_with_a_warning(tmp_path):
    session, _driver = _make_session(tmp_path)
    directory = _stub(tmp_path, '''
        GHOST = [{"uia": {"automation_id": "ghost"}}]
        _Path(__file__).with_name("ran").write_text("x")
        _result("ok", 0)
    ''', locators=[{"uia": {"automation_id": "btnOK"}}])
    out = RpaRunTool(session).run(name="demo", args={})
    assert (directory / "ran").exists()
    warning = next(line for line in out.splitlines() if line.startswith("Warning"))
    assert "locator_not_in_provenance" in out and "ghost" in out
    assert "status: ok" in out and out.index(warning) < out.index("status: ok")


def test_a_generated_script_has_no_check_warning(tmp_path):
    session, _driver = _make_session(tmp_path)
    _record_note(session)
    RpaSaveTool(session).run()
    from tools.rpa._run import _check_warnings
    directory = _rpa_dir(tmp_path)
    assert _check_warnings(directory) == []
    source = (directory / "script.py").read_text(encoding="utf-8")
    (directory / "script.py").write_text(source.replace("def find_unique(", "def find_unique2("),
                                         encoding="utf-8")
    assert any("helper_block_changed" in w for w in _check_warnings(directory))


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
    assert f"Step `line 42 (click)` halted: no locator matched. Evidence: {run_dir}. " \
           "Offer the Admiral a repair (rpa_repair) — do not start it unasked." in out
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


def test_rpa_approve_is_gone():
    import tools.rpa
    assert "rpa_approve" not in RPA_TOOL_NAMES
    assert not hasattr(tools.rpa, "RpaApproveTool")


# -- rpa_repair / rpa_patch (Subtask 17) -------------------------------------


def _patch_wf(name: str = "demo") -> dict:
    return {
        "name": name,
        "steps": [
            {
                "id": "click_ok",
                "act": "click",
                "root": {"window": {"title_re": "MyApp"}},
                "target": {"locators": [{"uia": {"automation_id": "btnOK"}}]},
            },
            {
                "id": "send_it",
                "act": "click",
                "confirm": "once",
                "root": {"window": {"title_re": "MyApp"}},
                "target": {"locators": [{"uia": {"automation_id": "btnSend"}}]},
            },
        ],
    }


def _save_patch_wf(tmp_path) -> WorkflowStore:
    store = WorkflowStore(tmp_path / ".dagi" / "rpa")
    store.save(parse_workflow(_patch_wf()), status="draft")
    return store


def _record_halt(store, name, step_id, reason="no locator matched"):
    import json as _json
    run_dir = store.dir(name) / "runs" / "20261012T000000Z"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(
        _json.dumps({"name": name, "status": "halted", "halted_step": step_id, "reason": reason}),
        encoding="utf-8",
    )
    store.record_run(name, "halted", reason=reason, run_dir=run_dir, verify=False)


def _ask_router(answers):
    def on_ask_user(question, options, timeout):
        for keyword, answer in answers:
            if keyword in question:
                return answer
        return "Deny"
    return on_ask_user


def test_rpa_repair_errors_for_a_non_halted_workflow(tmp_path):
    session, _driver = _make_session(tmp_path)
    _save_patch_wf(tmp_path)
    from tools.rpa import RpaRepairTool

    out = RpaRepairTool(session).run(name="demo")
    assert out.startswith("Error")


def test_rpa_repair_shows_halted_step_and_instructions(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    _record_halt(store, "demo", "click_ok")
    from tools.rpa import RpaRepairTool

    out = RpaRepairTool(session).run(name="demo")
    assert "halted step: click_ok" in out
    assert "no locator matched" in out
    assert "computer_use_inspect_window" in out
    assert "never approve" in out


def test_rpa_patch_rejects_literal_locator_without_asking(tmp_path):
    session, _driver = _make_session(tmp_path)
    _save_patch_wf(tmp_path)
    ask_spy = session.callbacks  # _AskSpy records every call
    from tools.rpa import RpaPatchTool

    ops = [{
        "op": "replace_step", "step_id": "click_ok",
        "step": {"target": {"locators": [{"uia": {"automation_id": "btnCancel"}}]}},
    }]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    assert out.startswith("Error")
    assert ask_spy.calls == []


def test_rpa_patch_question_fences_the_diff(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")
    seen = []

    def deny_after_seeing(question, options, timeout):
        seen.append(question)
        return "Reject"

    session.callbacks.on_ask_user = deny_after_seeing
    from tools.rpa import RpaPatchTool
    ops = [{
        "op": "replace_step", "step_id": "click_ok",
        "step": {"target": {"root": "w:r1", "obs": obs, "index": 4}},
    }]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    assert out == "not patched"
    assert "```diff\n" in seen[0]
    assert seen[0].rstrip().endswith("```")


def test_rpa_patch_reject_leaves_yaml_byte_identical(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")
    before_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")

    session.callbacks.on_ask_user = lambda q, o, t: "Reject"
    from tools.rpa import RpaPatchTool
    ops = [{
        "op": "replace_step", "step_id": "click_ok",
        "step": {"target": {"root": "w:r1", "obs": obs, "index": 4}},
    }]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    after_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    assert out == "not patched"
    assert before_yaml == after_yaml


def test_rpa_patch_autonomous_refuses_without_asking(tmp_path):
    session, _driver = _make_session(tmp_path)
    session.config.autonomous = True
    store = _save_patch_wf(tmp_path)
    before_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    from tools.rpa import RpaPatchTool

    out = RpaPatchTool(session).run(name="demo", ops=[{"op": "delete_step", "step_id": "send_it"}])

    assert out.startswith("Error")
    after_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    assert before_yaml == after_yaml


def test_rpa_patch_no_frontend_refuses_without_asking(tmp_path):
    driver = FakeDriver({"r1": _ROOT}, {"r1": copy.deepcopy(_TREE)})
    session = UiSession(_Cfg(tmp_path), None, uia_driver=driver)
    store = _save_patch_wf(tmp_path)
    before_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    from tools.rpa import RpaPatchTool

    out = RpaPatchTool(session).run(name="demo", ops=[{"op": "delete_step", "step_id": "send_it"}])

    assert out.startswith("Error")
    after_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    assert before_yaml == after_yaml


def test_rpa_patch_approve_writes_patched_yaml_from_observation_and_reruns(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")

    session.callbacks.on_ask_user = _ask_router([
        ("Patch workflow", "Approve and re-run"),
        ("Confirm click", "Allow once"),
    ])
    from tools.rpa import RpaPatchTool
    ops = [{
        "op": "replace_step", "step_id": "click_ok",
        "step": {"target": {"root": "w:r1", "obs": obs, "index": 4}},
    }]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    workflow = store.load("demo")
    assert workflow.steps[0].target["locators"][0] == {"uia": {"automation_id": "btnCancel"}}
    assert out.startswith("patched 'demo':")
    assert "status: ok" in out
    assert "Verified" in out


def test_rpa_patch_changed_confirm_step_needs_second_confirm_cancel_writes_nothing(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")
    store.mark_verified("demo")
    store.approve("demo")
    assert "send_it" in store.state("demo")["approved_hash_by_step"]

    session.callbacks.on_ask_user = _ask_router([
        ("changes confirm step", "Cancel"),
        ("Patch workflow", "Approve and re-run"),
    ])
    from tools.rpa import RpaPatchTool
    ops = [{
        "op": "replace_step", "step_id": "send_it",
        "step": {"target": {"root": "w:r1", "obs": obs, "index": 4}},
    }]
    before_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    after_yaml = (store.dir("demo") / "workflow.yaml").read_text(encoding="utf-8")
    assert out == "not patched"
    assert before_yaml == after_yaml
    assert "send_it" in store.state("demo")["approved_hash_by_step"]


def test_rpa_patch_changed_confirm_step_approved_clears_hash_and_reruns(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")
    store.mark_verified("demo")
    store.approve("demo")

    session.callbacks.on_ask_user = _ask_router([
        ("changes confirm step", "Confirm change"),
        ("Patch workflow", "Approve and re-run"),
        ("Confirm click", "Allow once"),
    ])
    from tools.rpa import RpaPatchTool
    ops = [{
        "op": "replace_step", "step_id": "send_it",
        "step": {"target": {"root": "w:r1", "obs": obs, "index": 4}},
    }]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    workflow = store.load("demo")
    assert workflow.steps[1].target["locators"][0] == {"uia": {"automation_id": "btnCancel"}}
    assert "send_it" not in store.state("demo")["approved_hash_by_step"]
    assert "status: ok" in out


@pytest.mark.parametrize("fields", [
    {"expect": {"present": {"uia": {"automation_id": "btnDelete"}}}},
    {"expect": {"gone": {"uia": {"automation_id": "btnDelete"}}, "timeout": 5}},
    {"if_present": {"uia": {"automation_id": "btnDelete"}}},
])
def test_rpa_patch_rejects_literal_locators_in_expect_and_if_present(tmp_path, fields):
    session, _driver = _make_session(tmp_path)
    _save_patch_wf(tmp_path)
    from tools.rpa import RpaPatchTool

    ops = [{"op": "replace_step", "step_id": "click_ok", "step": fields}]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    assert out.startswith("Error"), out
    assert session.callbacks.calls == []


def test_rpa_patch_resolves_expect_and_if_present_from_an_observation(tmp_path):
    session, _driver = _make_session(tmp_path)
    store = _save_patch_wf(tmp_path)
    ComputerUseListWindowsTool(session).run(launch="r1")
    obs = _observe(session, "w:r1")
    seen = []

    def deny_after_seeing(question, options, timeout):
        seen.append(question)
        return "Reject"

    session.callbacks.on_ask_user = deny_after_seeing
    from tools.rpa import RpaPatchTool
    descriptor = {"root": "w:r1", "obs": obs, "index": 4}
    ops = [{"op": "replace_step", "step_id": "click_ok", "step": {
        "expect": {"present": descriptor, "timeout": 5}, "if_present": descriptor,
    }}]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    assert out == "not patched"
    assert "btnCancel" in seen[0]  # the diff shows the generated locator
    assert "timeout: 5" in seen[0]


def test_rpa_patch_refuses_root_changes(tmp_path):
    session, _driver = _make_session(tmp_path)
    _save_patch_wf(tmp_path)
    from tools.rpa import RpaPatchTool

    ops = [{"op": "replace_step", "step_id": "click_ok",
            "step": {"root": {"window": {"title_re": ".*"}}}}]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    assert out.startswith("Error") and "root" in out
    assert session.callbacks.calls == []


def test_rpa_patch_with_no_change_does_not_ask(tmp_path):
    session, _driver = _make_session(tmp_path)
    _save_patch_wf(tmp_path)
    from tools.rpa import RpaPatchTool

    ops = [{"op": "replace_step", "step_id": "click_ok", "step": {"act": "click"}}]
    out = RpaPatchTool(session).run(name="demo", ops=ops)

    assert "no change" in out
    assert session.callbacks.calls == []
