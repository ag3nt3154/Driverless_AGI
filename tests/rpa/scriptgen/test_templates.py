"""FR-0002: helper templates for standalone RPA scripts, exercised with a fake backend.

The templates are copied verbatim into generated scripts (FR-0003), so these tests are
what make the embedded locator ladder and safety gates trustworthy.
"""
from __future__ import annotations

import ast
import io
import json
import os
import pathlib
import subprocess
import sys

import pytest

from rpa.scriptgen.templates import browser as browser_t
from rpa.scriptgen.templates import core
from rpa.scriptgen.templates import lock as lock_t
from rpa.scriptgen.templates import uia as uia_t

TEMPLATES = pathlib.Path(core.__file__).parent
SECRET = "canary-S3cr3t-value"


class FakeBackend:
    """Backend protocol double: one root, a flat element list, records every act."""

    def __init__(self, elements, *, kind="window", title="Fake App", lock_actions=("type",)):
        self.kind = kind
        self.root = {"id": "r1", "title": title, "app": "fake.exe", "url": None}
        self.elements = [dict(e, index=i) for i, e in enumerate(elements)]
        self.acts: list[tuple] = []
        self.lock_actions = set(lock_actions)
        self.closed = False

    def roots(self):
        return [self.root]

    def launch(self, target):
        return self.root

    def find(self, root_id, locator):
        kind, spec = next(iter(locator.items()))
        if kind == "coords":
            x, y = spec["x"], spec["y"]
            return [e for e in self.elements if e["bbox"][0] <= x <= e["bbox"][2] and e["bbox"][1] <= y <= e["bbox"][3]]
        if kind != "uia":
            return []
        out = []
        for e in self.elements:
            if any(k in spec and e.get(k) != spec[k] for k in ("automation_id", "role", "name")):
                continue
            out.append(e)
        return out

    def outline(self, root_id):
        return list(self.elements)

    def act(self, root_id, element, action, value=None):
        self.acts.append((element["index"], action, value))

    def close_root(self, root_id):
        self.acts.append((None, "close_root", None))

    def needs_lock(self, action):
        return action in self.lock_actions

    def needs_lock_to_observe(self, root_id):
        return False

    def screenshot(self, root_id):
        return None

    def close(self):
        self.closed = True


def _el(role, name, automation_id=None, value=None, secure=False, bbox=(0, 0, 10, 10)):
    return {"role": role, "name": name, "automation_id": automation_id, "value": value,
            "secure": secure, "bbox": bbox, "path": []}


def _ctx(backend, tmp_path, *, confirm="deny", stdin=None, stdout=None):
    return core.Ctx(
        {backend.kind: backend}, name="t", confirm_mode=confirm,
        lock=None, stdin=stdin or io.StringIO(""), stdout=stdout or io.StringIO(),
    )


# -- locator ladder --------------------------------------------------------------

def test_two_identical_ok_buttons_are_ambiguous_and_nothing_is_clicked(tmp_path):
    fb = FakeBackend([_el("Button", "OK"), _el("Button", "OK")])
    ctx = _ctx(fb, tmp_path)
    root = ctx.window(title_re="Fake.*")
    with pytest.raises(core.Ambiguous):
        ctx.click(root, [{"uia": {"role": "Button", "name": "OK"}}])
    assert fb.acts == []


def test_find_unique_raises_ambiguous_directly():
    fb = FakeBackend([_el("Button", "OK"), _el("Button", "OK")])
    with pytest.raises(core.Ambiguous):
        core.find_unique(fb, fb.root["id"], [{"uia": {"role": "Button", "name": "OK"}}])


def test_rung1_miss_falls_through_to_rung2_and_main_reports_degraded(tmp_path):
    fb = FakeBackend([_el("Button", "Export", automation_id="btnExportNew")])
    locs = [{"uia": {"automation_id": "btnExport"}}, {"uia": {"role": "Button", "name": "Export"}}]
    el, rung = core.find_unique(fb, "r1", locs)
    assert rung == 1 and el["name"] == "Export"

    def run(*, ctx):
        ctx.click(ctx.window(title_re="Fake.*"), locs)

    code = core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None)
    assert code == 1
    assert fb.acts == [(0, "click", None)]


def test_not_found_halts_with_evidence(tmp_path):
    fb = FakeBackend([_el("Button", "Other")])

    def run(*, ctx):
        ctx.click(ctx.window(title_re="Fake.*"), [{"uia": {"role": "Button", "name": "Missing"}}])

    code = core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None)
    assert code == 2
    halts = list(tmp_path.glob("*/halt.json"))
    assert len(halts) == 1
    data = json.loads(halts[0].read_text(encoding="utf-8"))
    assert data["kind"] == "NotFound" and data["helper"] == "click" and isinstance(data["line"], int)
    assert (halts[0].parent / "outline.txt").exists()


def test_coords_ignored_unless_allowed():
    fb = FakeBackend([_el("Pane", "", bbox=(0, 0, 100, 100))])
    locs = [{"coords": {"x": 5, "y": 5}}]
    with pytest.raises(core.NotFound):
        core.find_unique(fb, "r1", locs)
    el, rung = core.find_unique(fb, "r1", locs, allow_coords=True)
    assert rung == 0 and el["index"] == 0


def test_ocr_and_image_rungs_are_skipped():
    fb = FakeBackend([_el("Button", "Go")])
    el, rung = core.find_unique(fb, "r1", [{"ocr": {"text": "Go"}}, {"image": None},
                                           {"uia": {"role": "Button", "name": "Go"}}])
    assert rung == 2


# -- confirm gate ------------------------------------------------------------------

def _sensitive_run(*, ctx):
    ctx.click(ctx.window(title_re="Fake.*"), [{"uia": {"role": "Button", "name": "Send"}}], sensitive=True)


def test_confirm_ask_with_non_tty_stdin_denies_without_blocking(tmp_path, monkeypatch):
    fb = FakeBackend([_el("Button", "Send")])
    code = core.main(_sensitive_run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb},
                     lock=None, stdin=io.StringIO("allow\n"))  # not a TTY: must not read it
    assert code == 5
    assert fb.acts == []


@pytest.mark.parametrize("mode,code,acted", [("deny", 5, False), ("allow", 0, True)])
def test_confirm_deny_and_allow_modes(tmp_path, mode, code, acted):
    fb = FakeBackend([_el("Button", "Send")])
    rc = core.main(_sensitive_run, argv=["--confirm", mode, "--runs-dir", str(tmp_path)],
                   backends=lambda: {"window": fb}, lock=None)
    assert rc == code
    assert bool(fb.acts) is acted


@pytest.mark.parametrize("reply,code", [('{"answer": "Allow once"}', 0), ('{"answer": "Deny"}', 5), ("", 5)])
def test_confirm_dagi_mode_writes_one_json_line(tmp_path, reply, code):
    fb = FakeBackend([_el("Button", "Send")])
    out = io.StringIO()
    rc = core.main(_sensitive_run, argv=["--confirm", "dagi", "--runs-dir", str(tmp_path)],
                   backends=lambda: {"window": fb}, lock=None, stdin=io.StringIO(reply + "\n"), stdout=out)
    assert rc == code
    lines = [ln for ln in out.getvalue().splitlines() if ln.startswith("{")]
    requests = [json.loads(ln) for ln in lines if json.loads(ln).get("dagi_rpa") == "confirm"]
    assert len(requests) == 1 and "Send" in requests[0]["question"]


def test_sensitive_element_name_asks_even_without_flag(tmp_path):
    fb = FakeBackend([_el("Button", "Delete all")])

    def run(*, ctx):
        ctx.click(ctx.window(title_re="Fake.*"), [{"uia": {"role": "Button", "name": "Delete all"}}])

    assert core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None) == 5
    assert fb.acts == []


def test_non_sensitive_click_does_not_ask(tmp_path):
    fb = FakeBackend([_el("Button", "Save")])

    def run(*, ctx):
        ctx.click(ctx.window(title_re="Fake.*"), [{"uia": {"role": "Button", "name": "Save"}}])

    assert core.main(run, argv=["--confirm", "deny", "--runs-dir", str(tmp_path)],
                     backends=lambda: {"window": fb}, lock=None) == 0


# -- secrets -------------------------------------------------------------------------

def test_secret_canary_never_in_evidence_or_output(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CANARY_PW", SECRET)
    fb = FakeBackend([_el("Edit", "Password", secure=True), _el("Edit", "Note", value=SECRET)])

    def run(*, ctx):
        root = ctx.window(title_re="Fake.*")
        ctx.set_value(root, [{"uia": {"role": "Edit", "name": "Password"}}], ctx.secret("CANARY_PW"))
        ctx.click(root, [{"uia": {"role": "Button", "name": "Missing"}}])  # halt -> evidence

    out = io.StringIO()
    code = core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb},
                     lock=None, stdout=out)
    assert code == 2
    assert fb.acts and fb.acts[0][2] == SECRET  # the secret reached the backend
    captured = capsys.readouterr()
    blobs = [out.getvalue(), captured.out, captured.err]
    blobs += [p.read_text(encoding="utf-8") for p in tmp_path.rglob("*") if p.suffix in (".json", ".txt")]
    assert all(SECRET not in b for b in blobs)
    assert "[secure]" in (next(tmp_path.rglob("outline.txt")).read_text(encoding="utf-8"))


def test_secure_field_refuses_literal_value(tmp_path):
    fb = FakeBackend([_el("Edit", "Password", secure=True)])

    def run(*, ctx):
        ctx.set_value(ctx.window(title_re="Fake.*"), [{"uia": {"role": "Edit", "name": "Password"}}], "hunter2")

    assert core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None) == 2
    assert fb.acts == []


def test_missing_secret_env_is_a_usage_error(tmp_path, monkeypatch):
    monkeypatch.delenv("NOPE_PW", raising=False)
    fb = FakeBackend([])

    def run(*, ctx):
        ctx.secret("NOPE_PW")

    assert core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None) == 3


# -- argparse from run() ----------------------------------------------------------------

def _typed_run(report_date: str = "", count: int = 1, dry: bool = False, *, ctx):
    _typed_run.got = (report_date, count, dry)


def test_main_builds_cli_from_run_signature(tmp_path):
    fb = FakeBackend([])
    rc = core.main(_typed_run, argv=["--report-date", "2026-11-29", "--count", "3", "--dry",
                                     "--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None)
    assert rc == 0 and _typed_run.got == ("2026-11-29", 3, True)
    assert fb.closed


def test_main_bad_int_is_exit_3(tmp_path):
    rc = core.main(_typed_run, argv=["--count", "x"], backends=lambda: {}, lock=None)
    assert rc == 3


def test_main_help_lists_params(capsys):
    rc = core.main(_typed_run, argv=["--help"], backends=lambda: {}, lock=None)
    assert rc == 0
    text = capsys.readouterr().out
    assert "--report-date" in text and "--count" in text and "--dry" in text and "--confirm" in text


def test_keyboard_interrupt_is_cancelled_exit_4(tmp_path):
    def run(*, ctx):
        raise KeyboardInterrupt

    assert core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {}, lock=None) == 4


def test_standalone_script_from_core_runs_help(tmp_path):
    """core.py works as the top of a standalone file (no rpa import needed)."""
    script = tmp_path / "s.py"
    script.write_text(
        (TEMPLATES / "core.py").read_text(encoding="utf-8")
        + "\n\ndef run(report_date: str = '', *, ctx):\n    pass\n\n"
        + "if __name__ == '__main__':\n    raise SystemExit(main(run, backends=lambda: {}, lock=None))\n",
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    proc = subprocess.run([sys.executable, "-I", str(script), "--help"], capture_output=True, text=True,
                          cwd=tmp_path, env=env)
    assert proc.returncode == 0, proc.stderr
    assert "--report-date" in proc.stdout


# -- waits and exists -------------------------------------------------------------------

def test_exists_counts_ambiguous_as_present():
    fb = FakeBackend([_el("Button", "OK"), _el("Button", "OK")])
    ctx = _ctx(fb, None)
    root = ctx.window(title_re="Fake.*")
    assert ctx.exists(root, [{"uia": {"role": "Button", "name": "OK"}}])
    assert not ctx.exists(root, [{"uia": {"role": "Button", "name": "Nope"}}])


def test_wait_present_times_out_as_halt():
    fb = FakeBackend([])
    ctx = _ctx(fb, None)
    root = ctx.window(title_re="Fake.*")
    with pytest.raises(core.Halt):
        ctx.wait_present(root, [{"uia": {"role": "Window", "name": "Export"}}], timeout=0.05)


def test_window_not_found_halts():
    fb = FakeBackend([])
    ctx = _ctx(fb, None)
    with pytest.raises(core.Halt):
        ctx.window(title_re="^Nothing$", timeout=0.05)


# -- desktop lock ------------------------------------------------------------------------

def test_lock_formats_interoperate(tmp_path):
    from rpa.lock import DesktopBusy, DesktopLock

    path = tmp_path / "desktop.lock"
    DesktopLock(path).acquire("agent-a")
    with pytest.raises(lock_t.DesktopBusy):
        lock_t.DesktopLock(path).acquire("script:x")
    DesktopLock(path).release("agent-a")

    lock_t.DesktopLock(path).acquire("script:x")
    with pytest.raises(DesktopBusy):
        DesktopLock(path).acquire("agent-a")
    lock_t.DesktopLock(path).release("script:x")
    assert not path.exists()


def test_lock_takes_over_dead_pid(tmp_path):
    path = tmp_path / "desktop.lock"
    path.write_text(json.dumps({"pid": 2 ** 22 + 12345, "agent": "ghost", "since": "then"}), encoding="utf-8")
    lock_t.DesktopLock(path).acquire("script:x")
    assert json.loads(path.read_text(encoding="utf-8"))["agent"] == "script:x"


def test_ctx_takes_lock_only_for_real_input(tmp_path):
    fb = FakeBackend([_el("Edit", "Body"), _el("Button", "Save")], lock_actions=("type",))
    path = tmp_path / "desktop.lock"
    ctx = core.Ctx({"window": fb}, name="t", confirm_mode="deny", lock=lock_t.DesktopLock(path),
                   stdin=io.StringIO(""), stdout=io.StringIO())
    root = ctx.window(title_re="Fake.*")
    ctx.click(root, [{"uia": {"role": "Button", "name": "Save"}}])
    assert not path.exists()
    ctx.type(root, [{"uia": {"role": "Edit", "name": "Body"}}], "hi")
    assert path.exists()
    ctx.close()
    assert not path.exists()


# -- backends: pure parts -----------------------------------------------------------------

def test_uia_chord_translation():
    assert uia_t.to_uia_keys("ctrl+shift+s") == "{Ctrl}{Shift}s"
    assert uia_t.to_uia_keys("enter") == "{Enter}"
    with pytest.raises(ValueError):
        uia_t.to_uia_keys("hyper+x")


def test_uia_match_spec():
    el = {"role": "Button", "name": "Export CSV", "automation_id": "btnExport",
          "path": ["Pane:Main", "Group:Tools"]}
    assert uia_t.match_uia(el, {"automation_id": "btnExport"})
    assert uia_t.match_uia(el, {"role": "Button", "name_re": "^Export"})
    assert uia_t.match_uia(el, {"role": "Button", "name": "Export CSV", "within": ["Group:Tools"]})
    assert not uia_t.match_uia(el, {"role": "Button", "name": "Export CSV", "within": ["Group:Other"]})


def test_browser_aria_match_and_element_mapping():
    node = {"i": 3, "role": "button", "name": "Upload", "id": "up", "testid": None,
            "bbox": [1, 2, 3, 4], "secure": False, "path": ["form:"]}
    el = browser_t.to_element(node)
    assert el["automation_id"] == "#up" and el["index"] == 3
    assert browser_t.match_aria(el, {"role": "Button", "name": "Upload"})
    assert not browser_t.match_aria(el, {"role": "link", "name": "Upload"})
    secure = browser_t.to_element({**node, "secure": True, "value": "x"})
    assert secure["value"] == "[secure]"


def test_backends_import_without_their_libraries_loaded():
    # Third-party imports happen when a backend is constructed, not at import time.
    for mod in (uia_t, browser_t):
        tree = ast.parse(pathlib.Path(mod.__file__).read_text(encoding="utf-8"))
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        names = {(a.name if isinstance(n, ast.Import) else n.module).split(".")[0] for n in top for a in n.names}
        assert not names & {"uiautomation", "selenium", "mss", "psutil"}, mod.__name__


# -- isolation + headers -------------------------------------------------------------------

FORBIDDEN = {"rpa", "agent", "tools", "pyside_gui", "tui", "tg"}


@pytest.mark.parametrize("name", ["core", "uia", "browser", "lock"])
def test_templates_import_no_dagi_package(name):
    path = TEMPLATES / f"{name}.py"
    src = path.read_text(encoding="utf-8")
    bad = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            bad += [a.name for a in node.names if a.name.split(".")[0] in FORBIDDEN]
        elif isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").split(".")[0] in FORBIDDEN):
            bad.append(node.module or ".")
    assert bad == []
    assert "TEMPLATE_VERSION = 1" in src and "# requires:" in src


def test_embedded_outline_js_matches_the_driver_copy():
    js = (pathlib.Path("rpa/drivers/outline.js")).read_text(encoding="utf-8")
    assert browser_t._DAGI_OUTLINE_JS.strip() == js.strip()


def test_templates_concatenate_without_name_collisions():
    """FR-0003 pastes several templates into one file: top-level names must not clash."""
    seen: dict[str, str] = {}
    shared = {"TEMPLATE_VERSION"}
    for name in ("core", "lock", "uia", "browser"):
        tree = ast.parse((TEMPLATES / f"{name}.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names = [node.name]
            elif isinstance(node, ast.Assign):
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            else:
                continue
            for n in names:
                if n in shared:
                    continue
                assert n not in seen, f"{n} defined in both {seen[n]} and {name}"
                seen[n] = name
    source = "\n".join((TEMPLATES / f"{n}.py").read_text(encoding="utf-8") for n in ("core", "lock", "uia", "browser"))
    compile(source, "concatenated.py", "exec")


# -- review round 1 (PR #4) ----------------------------------------------------------------

AWKWARD = "p\u00e4ssw\"o'r\\d"  # non-ASCII, a double quote, a single quote and a backslash


def _escaped_forms(secret):
    return {secret, json.dumps(secret)[1:-1], repr(secret)[1:-1]}


def test_awkward_secret_never_in_halt_json_or_outline(tmp_path, monkeypatch):
    monkeypatch.setenv("AWK_PW", AWKWARD)
    fb = FakeBackend([_el("Edit", "Password", secure=True), _el("Edit", "Echo", value=AWKWARD)],
                     title=f"Win {AWKWARD}")

    def run(*, ctx):
        root = ctx.window(title_re="^Win ")
        ctx.set_value(root, [{"uia": {"role": "Edit", "name": "Password"}}], ctx.secret("AWK_PW"))
        ctx.click(root, [{"uia": {"role": "Button", "name": "Missing"}}])

    assert core.main(run, argv=["--runs-dir", str(tmp_path)], backends=lambda: {"window": fb}, lock=None) == 2
    halt = next(tmp_path.rglob("halt.json")).read_text(encoding="utf-8")
    outline = next(tmp_path.rglob("outline.txt")).read_text(encoding="utf-8")
    for blob in (halt, outline, json.dumps(json.loads(halt), ensure_ascii=False)):
        for form in _escaped_forms(AWKWARD):
            assert form not in blob


def test_sensitive_close_window_with_locators_asks(tmp_path):
    fb = FakeBackend([_el("Window", "Report")])

    def run(*, ctx):
        ctx.close_window(ctx.window(title_re="Fake.*"), [{"uia": {"role": "Window", "name": "Report"}}],
                         sensitive=True)

    assert core.main(run, argv=["--confirm", "deny", "--runs-dir", str(tmp_path)],
                     backends=lambda: {"window": fb}, lock=None) == 5
    assert fb.acts == []
