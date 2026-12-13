"""dagi_rpa as a library for agent-written scripts (wiki/design/rpa-scripts.md, 2026-12-13).

New behaviour: the `after` and `name_re` rung fields, `ctx.text`, the `--confirm allow` TTY
guard, lazy default backends, and the G5 retry fix (never repeat an act that was sent).
"""
from __future__ import annotations

import io
import os
import pathlib
import subprocess
import sys

import pytest

from dagi_rpa import browser as browser_m
from dagi_rpa import core
from dagi_rpa import uia as uia_m

REPO = pathlib.Path(__file__).resolve().parents[2]


def _el(role, name, *, path=(), value=None, secure=False, automation_id=None):
    return {"role": role, "name": name, "automation_id": automation_id, "value": value,
            "secure": secure, "bbox": (0, 0, 10, 10), "path": list(path)}


class Backend:
    """A window backend whose `find` uses the library's own matching (`select_matches`)."""

    kind = "window"

    def __init__(self, elements):
        self.root = {"id": "r1", "title": "Fake App", "app": "fake.exe", "url": None}
        self.elements = [dict(e, index=i) for i, e in enumerate(elements)]
        self.acts: list[tuple] = []
        self.fail_after_send = 0   # act is recorded, then raises (the input was sent)
        self.fail_before_send = 0  # raises a not-sent error before recording

    def roots(self):
        return [self.root]

    def find(self, root_id, locator):
        kind, spec = next(iter(locator.items()))
        if kind != "uia":
            return []
        return core.select_matches(self.elements, spec, uia_m.match_uia)

    def outline(self, root_id):
        return list(self.elements)

    def act(self, root_id, element, action, value=None):
        if self.fail_before_send:
            self.fail_before_send -= 1
            raise uia_m.UiaWrongElement("the UI changed")
        self.acts.append((element["index"], action, value))
        if self.fail_after_send:
            self.fail_after_send -= 1
            raise RuntimeError("COM error after the click")

    def needs_lock(self, action):
        return False

    def needs_lock_to_observe(self, root_id):
        return False

    def screenshot(self, root_id):
        return None

    def close(self):
        pass


def _ctx(backend, confirm="deny"):
    ctx = core.Ctx({"window": backend}, name="t", confirm_mode=confirm, lock=None,
                   stdin=io.StringIO(""), stdout=io.StringIO())
    ctx.retry_backoff_s = 0
    ctx.poll_s = 0.01
    return ctx


FORM = [
    _el("Pane", "Order"),                                   # 0
    _el("Text", "Order no:", path=["Pane:Order"]),          # 1  anchor
    _el("Text", "12345", path=["Pane:Order"]),              # 2  value (next sibling)
    _el("Text", "Customer:", path=["Pane:Order"]),          # 3
    _el("Text", "ACME", path=["Pane:Order"]),               # 4
    _el("Pane", "Other"),                                   # 5
    _el("Edit", "Order number", path=["Pane:Other"], value=""),  # 6
]


# -- after ------------------------------------------------------------------------------

def test_after_picks_the_nearest_next_sibling():
    spec = {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}
    assert [e["index"] for e in core.select_matches(Backend(FORM).elements, spec, uia_m.match_uia)] == [2]


def test_after_skips_descendants_of_the_anchor_and_other_parents():
    elements = [dict(e, index=i) for i, e in enumerate([
        _el("Pane", "A"),                                      # 0 parent
        _el("Group", "Order no:", path=["Pane:A"]),            # 1 anchor
        _el("Text", "inside", path=["Pane:A", "Group:Order no:"]),  # 2 child of anchor: not a sibling
        _el("Text", "sibling", path=["Pane:A"]),               # 3
        _el("Pane", "B"),                                      # 4 other parent
        _el("Text", "elsewhere", path=["Pane:B"]),             # 5
    ])]
    spec = {"role": "Text", "after": {"role": "Group", "name": "Order no:"}}
    assert [e["name"] for e in core.select_matches(elements, spec, uia_m.match_uia)] == ["sibling"]


def test_after_never_leaves_the_anchors_parent_for_a_same_named_one():
    """Two unnamed panes have the same path text; the walk must stop at the end of the first."""
    elements = [dict(e, index=i) for i, e in enumerate([
        _el("Pane", ""),                                        # 0 first parent
        _el("Text", "Order no:", path=["Pane:"]),               # 1 anchor, no sibling after it
        _el("Pane", ""),                                        # 2 second parent, same "Pane:" text
        _el("Text", "99999", path=["Pane:"]),                   # 3 NOT the anchor's sibling
    ])]
    spec = {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}
    assert core.select_matches(elements, spec, uia_m.match_uia) == []


def test_after_with_two_anchors_is_ambiguous_and_nothing_is_read():
    elements = FORM + [_el("Text", "Order no:", path=["Pane:Other"]), _el("Text", "999", path=["Pane:Other"])]
    ctx = _ctx(Backend(elements))
    root = ctx.window(title_re="Fake")
    with pytest.raises(core.Ambiguous):
        ctx.text(root, [{"uia": {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}}])


def test_after_without_an_anchor_matches_nothing():
    spec = {"role": "Text", "after": {"role": "Text", "name": "Invoice no:"}}
    assert core.select_matches(Backend(FORM).elements, spec, uia_m.match_uia) == []


def test_aria_supports_after_and_name_re():
    elements = [dict(e, index=i) for i, e in enumerate([
        _el("generic", "Order no:", path=["form:"]), _el("generic", "12345", path=["form:"])])]
    assert [e["name"] for e in core.select_matches(
        elements, {"role": "generic", "after": {"name": "Order no:"}}, browser_m.match_aria)] == ["12345"]
    assert [e["name"] for e in core.select_matches(
        elements, {"name_re": r"\d+"}, browser_m.match_aria)] == ["12345"]


# -- name_re ----------------------------------------------------------------------------

def test_name_re_is_a_full_match():
    el = _el("Text", "Order 12345 (draft)")
    assert not uia_m.match_uia(el, {"name_re": r"Order \d+"})
    assert uia_m.match_uia(el, {"name_re": r"Order \d+ \(draft\)"})


def test_name_re_matching_two_elements_is_ambiguous():
    ctx = _ctx(Backend([_el("Text", "Order 1"), _el("Text", "Order 2")]))
    root = ctx.window(title_re="Fake")
    with pytest.raises(core.Ambiguous):
        ctx.text(root, [{"uia": {"role": "Text", "name_re": r"Order \d+"}}])


# -- ctx.text ---------------------------------------------------------------------------

def test_text_reads_the_value_else_the_name():
    ctx = _ctx(Backend(FORM + [_el("Edit", "Notes", value="hello")]))
    root = ctx.window(title_re="Fake")
    anchored = [{"uia": {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}}]
    assert ctx.text(root, anchored) == "12345"
    assert ctx.text(root, [{"uia": {"role": "Edit", "name": "Notes"}}]) == "hello"
    assert ctx.text(root, [{"uia": {"role": "Edit", "name": "Order number"}}]) == ""  # empty value, not the label


def test_text_not_found_halts_unless_a_default_is_given():
    ctx = _ctx(Backend(FORM))
    root = ctx.window(title_re="Fake")
    missing = [{"uia": {"role": "Text", "name": "Total"}}]
    with pytest.raises(core.NotFound):
        ctx.text(root, missing)
    assert ctx.text(root, missing, default="n/a") == "n/a"


def test_text_refuses_a_password_field():
    ctx = _ctx(Backend([_el("Edit", "Password", value="[secure]", secure=True)]))
    root = ctx.window(title_re="Fake")
    with pytest.raises(core.Halt):
        ctx.text(root, [{"uia": {"role": "Edit", "name": "Password"}}])


def test_copy_transform_paste_round_trip():
    backend = Backend(FORM)
    ctx = _ctx(backend)
    root = ctx.window(title_re="Fake")
    order = ctx.text(root, [{"uia": {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}}])
    ctx.set_value(root, [{"uia": {"role": "Edit", "name": "Order number"}}], f"ORD-{order}")
    assert backend.acts == [(6, "set_value", "ORD-12345")]


# -- G5: never repeat an act that was sent ---------------------------------------------------

def test_failure_after_the_act_was_sent_is_not_retried():
    backend = Backend([_el("Button", "Add row")])
    backend.fail_after_send = 1
    ctx = _ctx(backend)
    root = ctx.window(title_re="Fake")
    with pytest.raises(core.Halt) as info:
        ctx.click(root, [{"uia": {"role": "Button", "name": "Add row"}}], retry=1)
    assert len(backend.acts) == 1
    assert "outcome unknown" in info.value.reason


def test_failure_before_the_act_was_sent_is_retried():
    backend = Backend([_el("Button", "Add row")])
    backend.fail_before_send = 1
    ctx = _ctx(backend)
    root = ctx.window(title_re="Fake")
    ctx.click(root, [{"uia": {"role": "Button", "name": "Add row"}}], retry=1)
    assert backend.acts == [(0, "click", None)]


def test_expect_timeout_does_not_repeat_the_act():
    backend = Backend([_el("Button", "Submit order")])
    ctx = _ctx(backend, confirm="allow")
    root = ctx.window(title_re="Fake")
    with pytest.raises(core.Halt) as info:
        ctx.click(root, [{"uia": {"role": "Button", "name": "Submit order"}}], retry=2,
                  expect=[{"uia": {"role": "Window", "name": "Order confirmed"}}], expect_timeout=0.05)
    assert len(backend.acts) == 1
    assert "sent" in info.value.reason


def test_expect_present_returns_normally():
    backend = Backend([_el("Button", "Save"), _el("Text", "Saved")])
    ctx = _ctx(backend)
    root = ctx.window(title_re="Fake")
    ctx.click(root, [{"uia": {"role": "Button", "name": "Save"}}],
              expect=[{"uia": {"role": "Text", "name": "Saved"}}], expect_timeout=0.05)
    assert backend.acts == [(0, "click", None)]


# -- --confirm allow needs a person at a console -------------------------------------------

class _Tty(io.StringIO):
    def isatty(self):
        return True


def _send_run(*, ctx):
    ctx.click(ctx.window(title_re="Fake"), [{"uia": {"role": "Button", "name": "Send"}}], sensitive=True)


def test_confirm_allow_without_a_tty_is_a_usage_error_and_nothing_acts(tmp_path):
    backend = Backend([_el("Button", "Send")])
    rc = core.main(_send_run, argv=["--confirm", "allow", "--runs-dir", str(tmp_path)],
                   backends=lambda: {"window": backend}, lock=None,
                   stdin=io.StringIO(""), stdout=io.StringIO())
    assert rc == 3
    assert backend.acts == []


def test_confirm_allow_at_a_tty_runs(tmp_path):
    backend = Backend([_el("Button", "Send")])
    rc = core.main(_send_run, argv=["--confirm", "allow", "--runs-dir", str(tmp_path)],
                   backends=lambda: {"window": backend}, lock=None, stdin=_Tty(""), stdout=_Tty())
    assert rc == 0
    assert backend.acts == [(0, "click", None)]


# -- library shape ----------------------------------------------------------------------------

def test_package_exports_the_script_api():
    import dagi_rpa

    for name in ("Ctx", "main", "Halt", "Ambiguous", "NotFound", "Denied", "Cancelled", "UsageError"):
        assert hasattr(dagi_rpa, name), name


def test_default_backends_are_created_only_when_used(tmp_path, monkeypatch):
    made = []
    monkeypatch.setattr(core, "DEFAULT_BACKENDS",
                        {"window": lambda: made.append("window") or Backend([]),
                         "browser": lambda: made.append("browser") or Backend([])})

    def run(*, ctx):
        ctx.window(title_re="Fake")

    assert core.main(run, argv=["--runs-dir", str(tmp_path)], lock=None) == 0
    assert made == ["window"]


def test_a_script_that_imports_dagi_rpa_runs_help(tmp_path):
    script = tmp_path / "script.py"
    script.write_text(
        "import json, statistics  # any import is allowed\n"
        "from dagi_rpa import Ctx, main\n\n"
        "def run(*, ctx: Ctx, order_id: str = '') -> None:\n    pass\n\n"
        "if __name__ == '__main__':\n    raise SystemExit(main(run, name='s'))\n",
        encoding="utf-8",
    )
    env = dict(os.environ, PYTHONPATH=str(REPO))
    proc = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True,
                          cwd=tmp_path, env=env)
    assert proc.returncode == 0, proc.stderr
    assert "--order-id" in proc.stdout
