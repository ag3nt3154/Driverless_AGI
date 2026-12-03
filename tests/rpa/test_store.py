"""Script directory validation and layout used by the recorder."""
from __future__ import annotations

import pytest

from rpa import RpaError
from rpa.store import WorkflowStore


def test_dir_creates_recorder_layout(tmp_path):
    store = WorkflowStore(tmp_path)
    directory = store.dir("sales_export")
    assert (directory / "crops").is_dir()
    assert (directory / "runs").is_dir()
    assert store.list() == []


@pytest.mark.parametrize("name", ["../outside", "", "one/two", "trailing\n"])
def test_invalid_names_cannot_create_directories(tmp_path, name):
    with pytest.raises(RpaError, match="invalid workflow name"):
        WorkflowStore(tmp_path).dir(name)
    assert list(tmp_path.iterdir()) == []
