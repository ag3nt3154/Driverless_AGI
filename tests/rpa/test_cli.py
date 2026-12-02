"""The CLI lists and inspects scripts and redirects callers of the old command."""
from __future__ import annotations

from rpa.__main__ import main


def test_list_only_scripts_and_their_last_runs(tmp_path, capsys):
    root = tmp_path / ".dagi" / "rpa"
    for name, filename in (("fresh", "script.py"), ("migrated", "script.py"), ("old", "workflow.yaml")):
        directory = root / name
        directory.mkdir(parents=True)
        (directory / filename).touch()
    (root / "migrated" / "state.json").write_text(
        '{"status": "approved", "last_run": {"status": "halted", "time": "1970-01-01T00:00:02+00:00"}}',
        encoding="utf-8",
    )

    assert main(["--project", str(tmp_path), "list"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "fresh | never run | last run: unknown",
        "migrated | halted | last run: 2",
    ]


def test_show_reads_the_signature_without_running_code(tmp_path, capsys):
    directory = tmp_path / ".dagi" / "rpa" / "demo"
    directory.mkdir(parents=True)
    (directory / "script.py").write_text(
        '"""Export reports."""\nraise RuntimeError("do not run")\n'
        'def run(*, report_date: str, ctx: Ctx) -> None:\n    pass\n',
        encoding="utf-8",
    )

    assert main(["--project", str(tmp_path), "show", "demo"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "demo", "Export reports.", "run(*, report_date: str, ctx: Ctx) -> None", "status: never run",
    ]


def test_retired_run_points_to_the_script(capsys):
    assert main(["run", "demo", "--param", "date=2026-12-01"]) == 3
    assert "script.py --help" in capsys.readouterr().err


def test_help_lists_the_current_commands(capsys):
    assert main(["--help"]) == 0
    assert "{list,show,migrate}" in capsys.readouterr().out
