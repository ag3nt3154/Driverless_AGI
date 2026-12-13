"""Workflows rail details and actions for saved scripts."""
from __future__ import annotations

import json

import pytest

import pyside_gui  # noqa: F401 - must be imported before any PySide6 import

from pyside_gui.sidebars.workflows_view import WorkflowsView, _STATUS_COLORS


def _make_script(project, name, source="def run(*, ctx): pass\n"):
    directory = project / ".dagi" / "rpa" / name
    directory.mkdir(parents=True)
    (directory / "script.py").write_text(source, encoding="utf-8")
    return directory


@pytest.fixture
def project(tmp_path):
    _make_script(tmp_path, "fresh")
    directory = _make_script(tmp_path, "halted")
    (directory / "state.json").write_text(
        '{"last_run": {"status": "halted", "reason": "target not found"}}', encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def view(qtbot, project):
    widget = WorkflowsView()
    qtbot.addWidget(widget)
    widget.set_project(project)
    widget.refresh()
    return widget


def _rows(view):
    items = (view._list.item(i) for i in range(view._list.count()))
    return {item.data(view._NAME_ROLE): item for item in items}


def test_refresh_lists_scripts_sorted(view):
    assert list(_rows(view)) == ["fresh", "halted"]


def test_rows_show_script_status(view):
    items = _rows(view)
    assert "halted" in items["halted"].text()
    assert "never run" in items["fresh"].text()
    assert items["halted"].foreground().color().name() == _STATUS_COLORS["halted"]


def test_selecting_fresh_script_offers_run(view, qtbot):
    view._on_selected(_rows(view)["fresh"])
    assert view._run_button.text() == "Run…"
    assert view._repair_button.isHidden()
    view._run_button.click()
    with qtbot.waitSignal(view.action_requested, timeout=1000) as signal:
        view._submit_run_button.click()
    assert signal.args == ["Run script `fresh` with args {} (rpa_run)."]
    assert view._run_form.isHidden()


def test_run_form_preloads_defaults_and_rejects_non_integer(view, project, qtbot):
    _make_script(
        project,
        "report",
        '"""Export the daily report."""\n'
        'raise AssertionError("loading details must not import this script")\n'
        'def run(*, ctx, report_date: str = "", count: "int" = 1): pass\n',
    )
    view.refresh()
    view._on_selected(_rows(view)["report"])
    assert view._description_label.text() == "Export the daily report."
    assert "report_date: str = ''" in view._params_label.text()
    assert "count: 'int' = 1" in view._params_label.text()
    view._run_button.click()
    assert not view._run_form.isHidden()
    date, count = (view._run_fields[name] for name in ("report_date", "count"))
    assert date.text() == ""
    assert count.text() == "1"
    date.setText("2026-12-03")
    count.setText("1.5")
    with qtbot.assertNotEmitted(view.action_requested):
        view._submit_run_button.click()
    assert "count must be an integer" in view._form_error_label.text()
    count.setText("4")
    with qtbot.waitSignal(view.action_requested, timeout=1000) as signal:
        view._submit_run_button.click()
    assert signal.args == [
        'Run script `report` with args {"report_date": "2026-12-03", "count": 4} (rpa_run).'
    ]


def test_selecting_halted_script_offers_repair(view, qtbot):
    view._on_selected(_rows(view)["halted"])
    assert not view._run_button.isHidden()
    assert not view._repair_button.isHidden()
    assert view._last_run_label.text() == "Last run: halted (target not found)"
    with qtbot.waitSignal(view.action_requested, timeout=1000) as signal:
        view._repair_button.click()
    [message] = signal.args
    assert message.startswith("Repair script `halted`.") and "rpa_repair" not in message
    view._on_selected(_rows(view)["fresh"])
    assert view._repair_button.isHidden()


def test_run_form_handles_bool_float_and_path_default(view, project, qtbot):
    _make_script(
        project,
        "export",
        'from pathlib import Path\n'
        'def run(*, ctx, dry_run: bool = True, scale: float = 0.5, '
        'target: Path = Path("out")): pass\n',
    )
    view.refresh()
    view._on_selected(_rows(view)["export"])
    view._run_button.click()
    dry_run, scale, target = (view._run_fields[name] for name in ("dry_run", "scale", "target"))
    assert dry_run.isChecked()
    assert scale.text() == "0.5"
    assert target.placeholderText() == "Path('out')"
    dry_run.setChecked(False)
    scale.setText("nan")
    with qtbot.assertNotEmitted(view.action_requested):
        view._submit_run_button.click()
    assert "scale must be a finite number" in view._form_error_label.text()
    scale.setText("1.25")
    with qtbot.waitSignal(view.action_requested, timeout=1000) as signal:
        view._submit_run_button.click()
    message, = signal.args
    payload = message.removeprefix("Run script `export` with args ").removesuffix(" (rpa_run).")
    assert json.loads(payload) == {"dry_run": False, "scale": 1.25}


def test_open_folder_opens_selected_script_directory(view, project, monkeypatch):
    opened = []

    def open_url(url):
        opened.append(url.toLocalFile())
        return True

    monkeypatch.setattr("pyside_gui.sidebars.workflows_view.QDesktopServices.openUrl", open_url)
    view._on_selected(_rows(view)["fresh"])
    view._open_folder_button.click()
    assert opened == [(project / ".dagi" / "rpa" / "fresh").as_posix()]


def test_refresh_button_exists_and_reloads(view, project):
    assert view._refresh_button is not None
    _make_script(project, "new")
    view.refresh()
    assert "new" in _rows(view)


def test_corrupt_script_shows_an_error_and_no_action(view, project):
    (project / ".dagi" / "rpa" / "fresh" / "script.py").write_text("def run(:", encoding="utf-8")
    view._on_selected(_rows(view)["fresh"])
    assert view._run_button.isHidden()
    assert view._repair_button.isHidden()
    assert view._open_folder_button.isHidden()
    assert "cannot read script.py" in view._last_run_label.text()
