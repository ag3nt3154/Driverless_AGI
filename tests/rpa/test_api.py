"""Read-only RPA sidebar API over script and state files."""
from __future__ import annotations

import json

import pytest

from rpa import RpaError
from rpa.api import list_workflows, workflow_detail


def _script(project, name, source="def run(*, ctx): pass\n"):
    directory = project / ".dagi" / "rpa" / name
    directory.mkdir(parents=True)
    (directory / "script.py").write_text(source, encoding="utf-8")
    return directory


def test_missing_project_is_empty_and_lookup_does_not_create_a_folder(tmp_path):
    assert list_workflows(tmp_path) == []
    with pytest.raises(RpaError, match="not found"):
        workflow_detail(tmp_path, "missing")
    assert not (tmp_path / ".dagi").exists()


@pytest.mark.parametrize("status", ["ok", "degraded", "halted", "cancelled", "denied"])
def test_reads_the_last_run_from_existing_state(tmp_path, status):
    directory = _script(tmp_path, "example")
    last = {"status": status, "reason": None, "at": 123.0}
    (directory / "state.json").write_text(json.dumps({"last_run": last}), encoding="utf-8")

    row, = list_workflows(tmp_path)
    assert (row.name, row.display_status, row.last_run_status, row.last_run_at) == ("example", status, status, 123.0)
    detail = workflow_detail(tmp_path, "example")
    assert (detail.signature, detail.display_status, detail.last_run) == ("run(*, ctx)", status, last)


def test_corrupt_state_does_not_break_other_rows(tmp_path):
    broken = _script(tmp_path, "broken")
    (broken / "state.json").write_text('{"last_run": []}', encoding="utf-8")
    _script(tmp_path, "valid")
    assert [(row.name, row.display_status) for row in list_workflows(tmp_path)] == [
        ("broken", "error"), ("valid", "never run"),
    ]
    with pytest.raises(RpaError, match="invalid run metadata"):
        workflow_detail(tmp_path, "broken")


def test_bad_script_is_reported_on_lookup(tmp_path):
    _script(tmp_path, "broken", "def run(:\n")
    with pytest.raises(RpaError, match="cannot read script.py"):
        workflow_detail(tmp_path, "broken")
