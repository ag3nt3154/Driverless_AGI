"""Acceptance check 5 (wiki/design/rpa-scripts.md): an agent-style script on dagi_rpa reads a
label-anchored value from a real Qt window, transforms it in plain Python and pastes it into another
field, with real UI Automation. `desktop` marker: skipped unless DAGI_DESKTOP_TESTS=1; run
unsandboxed and only with the Admiral's consent. The fixture process is always terminated."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import textwrap

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

SCRIPT = textwrap.dedent('''\
    import json, pathlib
    from dagi_rpa import Ctx, main

    def run(*, ctx: Ctx, prefix: str = "ORD-") -> None:
        win = ctx.window(title_re=r"^dagi_rpa Copy Fixture$")
        order = ctx.text(win, [{"uia": {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}}])
        ctx.set_value(win, [{"uia": {"role": "Edit", "name": "Order number"}}], prefix + order.strip())
        pasted = ctx.text(win, [{"uia": {"role": "Edit", "name": "Order number"}}])
        pathlib.Path(__file__).with_name("out.json").write_text(json.dumps(pasted))

    if __name__ == "__main__":
        raise SystemExit(main(run, name="copy_order"))
''')


@pytest.mark.desktop
@pytest.mark.parametrize("order_no", ["12345", "67890"])  # two runs, two values: the locator is stable
def test_script_copies_a_label_anchored_value_into_another_field(tmp_path, order_no):
    fixture = subprocess.Popen([sys.executable, "-m", "tests.dagi_rpa.fixtures.copy_fixture", order_no],
                               cwd=str(REPO))
    try:
        script = tmp_path / "script.py"
        script.write_text(SCRIPT, encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=str(REPO))
        proc = subprocess.run([sys.executable, str(script), "--confirm", "deny"], cwd=tmp_path, env=env,
                              capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
        assert json.loads((tmp_path / "out.json").read_text()) == f"ORD-{order_no}"
    finally:
        fixture.terminate()
        try:
            fixture.wait(timeout=5)
        except subprocess.TimeoutExpired:
            fixture.kill()
            fixture.wait(timeout=5)
