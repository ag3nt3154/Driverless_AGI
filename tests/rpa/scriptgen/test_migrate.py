"""FR-0006: `python -m rpa migrate` — workflow.yaml -> script.py (rpa/scriptgen/migrate.py).

The behavioural check runs the same workflow twice on the same fake UI: once through the YAML
interpreter (`run_workflow`) and once as the migrated script (its `main`, with a script backend
that wraps the same `FakeDriver` class), and compares the acts both performed, in order.
"""
from __future__ import annotations

import importlib.util
import inspect
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
import yaml

from rpa import RpaError
from rpa.__main__ import main as rpa_main
from rpa.drivers.fake import FakeDriver
from rpa.interpreter import run_workflow
from rpa.model import Root
from rpa.scriptgen.check import check_script
from rpa.scriptgen.migrate import MigrateError, migrate_workflow
from rpa.store import WorkflowStore
from rpa.workflow import load_workflow, parse_workflow, render

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "sales_export.yaml"
SECRET = "canary-Portal-Pw-7e1d"


# -- fakes: one FakeDriver world, driven by the interpreter or by a script ------------------

class LoggedFake(FakeDriver):
    """FakeDriver that writes every act to a shared log, and can change the UI after an act."""

    def __init__(self, roots, trees, log, on_act=None):
        super().__init__(roots, trees)
        self.log = log
        self.on_act = on_act

    def act(self, root, element, action, value=None):
        super().act(root, element, action, value)
        self.log.append((root.id, element.name, action, self.acts[-1][3]))
        if self.on_act is not None:
            self.on_act(root, element, action)

    def close_root(self, root):
        super().close_root(root)
        self.log.append((root.id, None, "close_window", None))


class ScriptBackend:
    """The script backend protocol (templates/core.py) over a dagi `Driver`."""

    def __init__(self, driver):
        self.driver = driver

    def _root(self, root_id):
        for root in self.driver.roots():
            if root.id == root_id:
                return root
        raise RpaError(f"no root {root_id}")

    @staticmethod
    def _el(e):
        return {"index": e.index, "role": e.role, "name": e.name, "automation_id": e.automation_id,
                "value": e.value, "secure": e.secure, "bbox": e.bbox, "path": list(e.path), "_element": e}

    @staticmethod
    def _rd(r):
        return {"id": r.id, "title": r.title, "app": r.app, "url": r.url}

    def roots(self):
        return [self._rd(r) for r in self.driver.roots()]

    def launch(self, target):
        return self._rd(self.driver.launch(target))

    def find(self, root_id, locator):
        return [self._el(e) for e in self.driver.find(self._root(root_id), locator)]

    def outline(self, root_id):
        return [self._el(e) for e in self.driver.outline(self._root(root_id)).elements]

    def act(self, root_id, element, action, value=None):
        self.driver.act(self._root(root_id), element["_element"], action, value)

    def close_root(self, root_id):
        self.driver.close_root(self._root(root_id))

    def needs_lock(self, action):
        return False

    def needs_lock_to_observe(self, root_id):
        return False

    def screenshot(self, root_id):
        return None

    def close(self):
        pass


def _win(rid, title, app="app.exe"):
    return Root(id=rid, kind="window", title=title, pid=1, url=None, app=app)


def _sales_world(log):
    """The UI sales_export.yaml was written against."""
    trees = {
        "w:main": [{"role": "Button", "name": "Export", "automation_id": "btnExport"},
                   {"role": "Window", "name": "Export"}],
        "w:export": [{"role": "Window", "name": "Export", "children": [
            {"role": "Edit", "name": "Report date"},
            {"role": "Button", "name": "Export"},
        ]}],
        "w:ff": [],
        "t:1": [{"role": "textbox", "name": "Password", "css": "#password", "secure": True},
                {"role": "button", "name": "Upload report"},
                {"role": "text", "name": "Upload complete"}],
    }

    def on_act(root, element, action):
        if root.id == "w:export" and element.role == "Button" and action == "click":
            trees["w:export"].clear()  # the Export dialog's content goes away

    window = LoggedFake({"SalesApp.exe": _win("w:main", "Sales Reporting - Q4", "SalesApp.exe"),
                         "w:export": _win("w:export", "Export", "SalesApp.exe"),
                         "w:ff": _win("w:ff", "Sales Portal - Mozilla Firefox", "firefox.exe")},
                        trees, log, on_act)
    tab = Root(id="t:1", kind="browser", title="Sales Portal", pid=None,
               url="https://portal.example.com/upload", app="https://portal.example.com")
    browser = LoggedFake({"https://portal.example.com/upload": tab}, trees, log)
    return {"window": window, "browser": browser}


def _no_sleep(_seconds):
    return None


def _run_yaml(tmp_path, data, drivers, *, params=None, environ=None, sleep=_no_sleep):
    store = WorkflowStore(tmp_path / "yaml" / ".dagi" / "rpa")
    store.save(parse_workflow(data), status="draft")
    return run_workflow(store, data["name"], drivers=drivers, params=params, environ=environ or {},
                        confirm=lambda step, question: True, verify=True, sleep=sleep)


def _write_script(tmp_path, data):
    directory = tmp_path / "script" / ".dagi" / "rpa" / data["name"]
    migrate_workflow(parse_workflow(data)).write(directory)
    return directory / "script.py"


def _load(script):
    spec = importlib.util.spec_from_file_location(f"migrated_{script.parent.name}", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_script(script, drivers, argv=()):
    module = _load(script)
    return module.main(module.run, argv=[*argv, "--confirm", "allow", "--runs-dir", str(script.parent / "ev")],
                       backends=lambda: {k: ScriptBackend(d) for k, d in drivers.items()}, lock=None)


_RUN_DIR_RE = re.compile(r"^.*[\\/]runs[\\/]\d{8}T\d{12}Z")


def _normalised(log):
    return [(r, n, a, _RUN_DIR_RE.sub("<run_dir>", v) if isinstance(v, str) else v) for r, n, a, v in log]


def _sales_data():
    return yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))


# -- acceptance: sales_export ---------------------------------------------------------------

def test_sales_export_script_does_what_run_workflow_does(tmp_path, monkeypatch):
    data = _sales_data()

    yaml_log: list = []
    result = _run_yaml(tmp_path, data, _sales_world(yaml_log), params={"report_date": "2026-11-30"},
                       environ={"PORTAL_PW": SECRET})
    assert result.status == "ok", result.reason

    monkeypatch.setenv("PORTAL_PW", SECRET)
    script_log: list = []
    code = _run_script(_write_script(tmp_path, data), _sales_world(script_log),
                       ["--report-date", "2026-11-30"])
    assert code == 0

    assert _normalised(script_log) == _normalised(yaml_log)
    assert [a for _, _, a, _ in yaml_log] == ["click", "set_value", "click", "set_value", "upload"]
    assert _normalised(yaml_log)[4][3] == "<run_dir>/export.csv"


def test_sales_export_compiles_passes_its_check_and_help_lists_the_param(tmp_path):
    workflow = load_workflow(FIXTURE)
    generated = migrate_workflow(workflow)
    compile(generated.source, "script.py", "exec")
    assert [p for p in check_script(generated.source, generated.provenance) if p.blocking] == []
    assert generated.source.startswith("#!/usr/bin/env python")
    assert "# dagi-rpa: template_version=" in generated.source

    script = generated.write(tmp_path / "sales_export")
    out = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "--report-date" in out.stdout


def test_template_default_is_the_same_date_the_interpreter_renders(tmp_path):
    script = _write_script(tmp_path, _sales_data())
    default = inspect.signature(_load(script).run).parameters["report_date"].default
    today = datetime.now(timezone.utc).date()
    assert default == render("{{ yesterday | date('%Y-%m-%d') }}", {}, now=today)


def test_mappings_in_the_source():
    source = migrate_workflow(load_workflow(FIXTURE)).source
    body = source.split("\ndef run(", 1)[1]
    assert 'ctx.secret("PORTAL_PW")' in body
    assert SECRET not in source
    # confirm: + sensitive: -> sensitive=True on both gated steps
    assert body.count("sensitive=True") == 2
    # retry: 2 + on_fail: continue on open_export_dialog -> try/except around a retry loop
    assert "for attempt in range(3):" in body and "except (Halt, Denied):" in body


def test_provenance_holds_the_yaml_locators():
    generated = migrate_workflow(load_workflow(FIXTURE))
    locators = generated.provenance["locators"]
    for loc in ({"uia": {"automation_id": "btnExport"}}, {"uia": {"role": "Window", "name": "Export"}},
                {"uia": {"role": "Edit", "name": "Report date"}}, {"css": "#password"},
                {"aria": {"role": "button", "name": "Upload report"}}):
        assert loc in locators


def test_a_secret_in_env_never_reaches_the_generated_files(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTAL_PW", SECRET)
    project = _project_with(tmp_path, "sales_export", FIXTURE.read_text(encoding="utf-8"))
    assert rpa_main(["--project", str(project), "migrate", "sales_export"]) == 0
    for path in (project / ".dagi" / "rpa" / "sales_export").rglob("*"):
        if path.is_file():
            assert SECRET.encode() not in path.read_bytes(), path


# -- step features, compared with the interpreter ------------------------------------------

def _main_world(log, tree):
    trees = {"w:1": tree}
    d = LoggedFake({"w:1": _win("w:1", "Main")}, trees, log)
    return {"window": d, "browser": d}, trees


def _step(**kw):
    return {"id": "s", "act": "click", "root": {"window": {"title_re": "Main"}},
            "target": {"locators": [{"uia": {"automation_id": "btn"}}]}, **kw}


_BTN = {"role": "Button", "name": "Go", "automation_id": "btn"}


def _both(tmp_path, data, tree, *, params=None, argv=()):
    yaml_log, script_log = [], []
    drivers, _ = _main_world(yaml_log, [dict(n) for n in tree])
    result = _run_yaml(tmp_path, data, drivers, params=params)
    drivers, _ = _main_world(script_log, [dict(n) for n in tree])
    code = _run_script(_write_script(tmp_path, data), drivers, argv)
    return result, yaml_log, code, script_log


def test_for_each_over_a_newline_param(tmp_path):
    data = {"name": "fe", "params": {"rows": {"default": "a\nb"}},
            "steps": [_step(act="set_value", value="row {{ item }}", for_each="{{ rows }}")]}
    result, yaml_log, code, script_log = _both(tmp_path, data, [_BTN], params={"rows": "x\n\ny\nz"},
                                               argv=["--rows", "x\n\ny\nz"])
    assert result.status == "ok" and code == 0
    assert script_log == yaml_log
    assert [v for *_, v in yaml_log] == ["row x", "row y", "row z"]


def test_for_each_over_a_list_default(tmp_path):
    data = {"name": "fe2", "params": {"rows": {"default": ["p", "q"]}},
            "steps": [_step(act="set_value", value="{{ item }}", for_each="{{ rows }}")]}
    result, yaml_log, code, script_log = _both(tmp_path, data, [_BTN])
    assert result.status == "ok" and code == 0
    assert script_log == yaml_log and [v for *_, v in yaml_log] == ["p", "q"]


@pytest.mark.parametrize("tree", [[], [_BTN]], ids=["absent", "present"])
def test_if_present(tmp_path, tree):
    data = {"name": "ip", "steps": [_step(if_present={"uia": {"automation_id": "btn"}})]}
    result, yaml_log, code, script_log = _both(tmp_path, data, tree)
    assert result.status == "ok" and code == 0
    assert script_log == yaml_log and len(yaml_log) == len(tree)


def test_on_fail_continue_moves_on(tmp_path):
    data = {"name": "of", "steps": [
        _step(id="missing", target={"locators": [{"uia": {"automation_id": "nope"}}]}, on_fail="continue"),
        _step(id="ok"),
    ]}
    result, yaml_log, code, script_log = _both(tmp_path, data, [_BTN])
    assert result.status == "ok" and code == 0
    assert script_log == yaml_log and len(yaml_log) == 1


def test_without_on_fail_continue_a_missing_element_halts(tmp_path):
    data = {"name": "halt", "steps": [_step(target={"locators": [{"uia": {"automation_id": "nope"}}]}),
                                      _step(id="never")]}
    result, yaml_log, code, script_log = _both(tmp_path, data, [_BTN])
    assert result.status == "halted" and code == 2
    assert script_log == yaml_log == []


@pytest.mark.parametrize(("value", "status", "exit_code"), [("5", "ok", 0), ("15", "halted", 2)])
def test_value_equals_requires_an_exact_match_on_the_steps_element(tmp_path, value, status, exit_code):
    data = {"name": "exact", "steps": [
        _step(expect={"value_equals": {"value": "5"}, "timeout": 0}),
    ]}
    tree = [{**_BTN, "value": value}, {"role": "Edit", "name": "Other", "value": "5"}]
    result, yaml_log, code, script_log = _both(tmp_path, data, tree)
    assert result.status == status
    assert code == exit_code
    assert script_log == yaml_log


def test_retry_acts_once_the_element_appears(tmp_path, monkeypatch):
    data = {"name": "rt", "steps": [_step(retry=1)]}

    yaml_log: list = []
    drivers, trees = _main_world(yaml_log, [])
    result = _run_yaml(tmp_path, data, drivers, sleep=lambda s: trees["w:1"].append(dict(_BTN)))
    assert result.status == "ok"

    script_log: list = []
    drivers, trees = _main_world(script_log, [])
    import time
    monkeypatch.setattr(time, "sleep", lambda s: trees["w:1"].append(dict(_BTN)))
    assert _run_script(_write_script(tmp_path, data), drivers) == 0
    assert script_log == yaml_log and len(yaml_log) == 1


def test_launched_by_and_close_window(tmp_path):
    data = {"name": "lc", "steps": [
        {"id": "start", "launch": "app.exe"},
        {"id": "go", "act": "click", "root": {"window": {"launched_by": "start"}},
         "target": {"locators": [{"uia": {"automation_id": "btn"}}]}},
        {"id": "bye", "act": "close_window", "root": {"window": {"launched_by": "start"}}},
    ]}
    yaml_log, script_log = [], []
    for log, run in ((yaml_log, "yaml"), (script_log, "script")):
        trees = {"w:9": [dict(_BTN)]}
        d = LoggedFake({"app.exe": _win("w:9", "Whatever title")}, trees, log)
        drivers = {"window": d, "browser": d}
        if run == "yaml":
            assert _run_yaml(tmp_path, data, drivers).status == "ok"
        else:
            assert _run_script(_write_script(tmp_path, data), drivers) == 0
    assert script_log == yaml_log
    assert [a for _, _, a, _ in yaml_log] == ["click", "close_window"]


# -- refusals -------------------------------------------------------------------------------

@pytest.mark.parametrize("data, reason", [
    ({"name": "t1", "params": {"who": {"default": "x"}},
      "steps": [_step(target={"locators": [{"uia": {"name": "{{ who }}"}}]})]}, "locator"),
    ({"name": "t2", "steps": [_step(act="set_value", value="{{ nobody }}")]}, "nobody"),
    ({"name": "t3", "params": {"report-date": {"default": "x"}}, "steps": [_step()]}, "report-date"),
    ({"name": "t4", "params": {"n": {"default": 3}}, "steps": [_step(for_each="{{ n }}")]}, "for_each"),
    ({"name": "t5", "steps": [{"id": "s", "act": "click",
                               "target": {"locators": [{"uia": {"automation_id": "btn"}}]}}]}, "root"),
])
def test_unfaithful_workflows_are_refused_with_a_reason(data, reason):
    with pytest.raises(MigrateError, match=reason):
        migrate_workflow(parse_workflow(data))


# -- CLI ------------------------------------------------------------------------------------

def _project_with(tmp_path, name, text):
    project = tmp_path / "proj"
    directory = project / ".dagi" / "rpa" / name
    directory.mkdir(parents=True)
    (directory / "workflow.yaml").write_text(text, encoding="utf-8")
    return project


def test_cli_migrates_once_then_skips_without_force(tmp_path, capsys):
    project = _project_with(tmp_path, "sales_export", FIXTURE.read_text(encoding="utf-8"))
    directory = project / ".dagi" / "rpa" / "sales_export"

    assert rpa_main(["--project", str(project), "migrate", "sales_export"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("migrated sales_export")
    assert (directory / "script.py").is_file() and (directory / "provenance.json").is_file()
    assert (directory / "workflow.yaml.bak").is_file() and not (directory / "workflow.yaml").exists()

    before = (directory / "script.py").read_bytes()
    assert rpa_main(["migrate", "sales_export", "--project", str(project)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("skipped sales_export") and "--force" in out
    assert (directory / "script.py").read_bytes() == before

    (directory / "script.py").write_text("# hand edit\n", encoding="utf-8")
    assert rpa_main(["migrate", "sales_export", "--force", "--project", str(project)]) == 0
    assert capsys.readouterr().out.startswith("migrated sales_export")
    assert (directory / "script.py").read_bytes() == before  # re-migrated from workflow.yaml.bak


def test_cli_all_reports_each_workflow(tmp_path, capsys):
    project = _project_with(tmp_path, "sales_export", FIXTURE.read_text(encoding="utf-8"))
    bad = project / ".dagi" / "rpa" / "bad"
    bad.mkdir()
    (bad / "workflow.yaml").write_text(yaml.safe_dump(
        {"name": "bad", "steps": [_step(target={"locators": [{"css": "{{ x }}"}]})]}), encoding="utf-8")
    (project / ".dagi" / "rpa" / "firefox-profile").mkdir()

    code = rpa_main(["migrate", "--all", "--project", str(project)])
    lines = capsys.readouterr().out.splitlines()
    assert code == 1
    assert len(lines) == 2
    assert lines[0].startswith("skipped bad:") and "locator" in lines[0]
    assert lines[1].startswith("migrated sales_export")
    assert (bad / "workflow.yaml").is_file() and not (bad / "script.py").exists()


@pytest.mark.parametrize(("step", "field"), [
    (_step(expect={"window": 5}), "expect.window"),
    (_step(expect={"window": {"title_re": 5}}), "expect.window"),
    (_step(expect={"present": None}), "expect.present"),
    (_step(expect={"present": {"uia": {"name": date(2026, 12, 1)}}}), "expect.present"),
    (_step(expect={"gone": []}), "expect.gone"),
    (_step(root={"window": {"title_re": 5}}), "root.window.title_re"),
    (_step(expect={"window": "Export", "timeout": float("inf")}), "expect.timeout"),
    (_step(expect={"window": "Export", "timeout": float("nan")}), "expect.timeout"),
])
def test_cli_all_skips_malformed_workflows_and_continues(tmp_path, capsys, step, field):
    data = {"name": "bad", "steps": [step]}
    project = _project_with(tmp_path, "bad", yaml.safe_dump(data))
    _project_with(tmp_path, "sales_export", FIXTURE.read_text(encoding="utf-8"))
    directory = project / ".dagi" / "rpa" / "bad"

    with pytest.raises(MigrateError, match=re.escape(field)):
        migrate_workflow(parse_workflow(data))
    assert rpa_main(["migrate", "--all", "--project", str(project)]) == 1
    skipped, migrated = capsys.readouterr().out.splitlines()
    assert skipped.startswith("skipped bad:") and field in skipped
    assert migrated.startswith("migrated sales_export")
    assert sorted(path.name for path in directory.iterdir()) == ["workflow.yaml"]


def test_cli_unknown_name_and_missing_target_are_usage_errors(tmp_path, capsys):
    project = tmp_path / "empty"
    project.mkdir()
    assert rpa_main(["migrate", "nope", "--project", str(project)]) == 3
    assert rpa_main(["migrate", "--project", str(project)]) == 3
    assert rpa_main(["migrate", "x", "--all", "--project", str(project)]) == 3
