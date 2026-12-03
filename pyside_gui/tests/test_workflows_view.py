"""Workflows rail compatibility with the script-backed API pending FR-0008."""
from __future__ import annotations

import pytest

import pyside_gui  # noqa: F401 - must be imported before any PySide6 import

from pyside_gui.sidebars.workflows_view import WorkflowsView, _STATUS_COLORS


def _make_script(project, name):
    directory = project / ".dagi" / "rpa" / name
    directory.mkdir(parents=True)
    (directory / "script.py").write_text("def run(*, ctx): pass\n", encoding="utf-8")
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
    assert view._primary_button.text() == "Run"
    with qtbot.waitSignal(view.action_requested, timeout=1000) as signal:
        view._primary_button.click()
    assert signal.args == ["Run workflow `fresh` (rpa_run)."]


def test_selecting_halted_script_offers_repair(view, qtbot):
    view._on_selected(_rows(view)["halted"])
    assert view._primary_button.text() == "Repair"
    with qtbot.waitSignal(view.action_requested, timeout=1000) as signal:
        view._primary_button.click()
    assert signal.args == ["Repair workflow `halted` (rpa_repair)."]


def test_refresh_button_exists_and_reloads(view, project):
    assert view._refresh_button is not None
    _make_script(project, "new")
    view.refresh()
    assert "new" in _rows(view)


def test_corrupt_script_shows_an_error_and_no_action(view, project):
    (project / ".dagi" / "rpa" / "fresh" / "script.py").write_text("def run(:", encoding="utf-8")
    view._on_selected(_rows(view)["fresh"])
    assert not view._primary_button.isEnabled()
    assert "cannot read script.py" in view._last_run_label.text()
