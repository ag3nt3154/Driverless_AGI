"""FR-0003: trace.jsonl -> standalone script.py (generate_script)."""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import pathlib
import subprocess
import sys

import pytest

from rpa.scriptgen.check import check_script
from rpa.scriptgen.generate import HELPER_END, HELPER_START, ScriptGenError, generate_script
from tests.rpa.scriptgen.test_templates import FakeBackend, _el

FIXTURE = pathlib.Path(__file__).parents[1] / "fixtures" / "scriptgen_trace.jsonl"
PARAMS = {"report_date": {"act": 3, "type": "str"}}
SECRET = "canary-Pw-9f3e"


def _entries():
    return [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines() if line.strip()]


def _generate(entries=None, **kw):
    kw.setdefault("params", PARAMS)
    return generate_script(entries if entries is not None else _entries(), name="daily_report",
                           description="Write the report date, then sign in to the portal", **kw)


def _load(source, tmp_path, name="script"):
    path = tmp_path / f"{name}.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(f"gen_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MultiRootFake(FakeBackend):
    """FR-0002's fake backend with several roots, each with its own elements; all acts go to one log."""

    def __init__(self, kind, roots, log):
        super().__init__([], kind=kind)
        self.roots_by_id = {r["id"]: dict(r) for r in roots}
        self.elements_by_root = {r["id"]: [dict(e, index=i) for i, e in enumerate(r["elements"])] for r in roots}
        self.launch_map = {r.get("launch"): r["id"] for r in roots if r.get("launch")}
        self.log = log

    def roots(self):
        return [{k: r[k] for k in ("id", "title", "app", "url")} for r in self.roots_by_id.values() if not r.get("closed")]

    def launch(self, target):
        rid = self.launch_map[target]
        self.log.append((self.kind, "launch", target))
        return {k: self.roots_by_id[rid][k] for k in ("id", "title", "app", "url")}

    def find(self, root_id, locator):
        kind, spec = next(iter(locator.items()))
        elements = self.elements_by_root[root_id]
        if kind == "uia":
            return [e for e in elements if all(e.get(k) == spec[k] for k in ("automation_id", "role", "name") if k in spec)]
        if kind == "aria":
            return [e for e in elements if e["role"] == spec.get("role") and e["name"] == spec.get("name")]
        if kind == "css":
            return [e for e in elements if e.get("automation_id") == spec]
        return []

    def outline(self, root_id):
        return list(self.elements_by_root[root_id])

    def act(self, root_id, element, action, value=None):
        if action in ("set_value", "type"):
            element["value"] = value
        self.log.append((self.kind, root_id, element["name"], action, value))

    def close_root(self, root_id):
        self.roots_by_id[root_id]["closed"] = True
        self.log.append((self.kind, root_id, "close_root"))


def _fakes(log):
    window = MultiRootFake("window", [
        {"id": "w1", "title": "Untitled - Notepad", "app": "notepad.exe", "url": None, "launch": "notepad.exe",
         "elements": [_el("Document", "Text editor", automation_id="15")]},
        {"id": "w2", "title": "Notepad", "app": "notepad.exe", "url": None,
         "elements": [_el("Button", "Save", automation_id="PrimaryButton"),
                      _el("Button", "Don't save", automation_id="SecondaryButton")]},
    ], log)
    browser = MultiRootFake("browser", [
        {"id": "t1", "title": "Sign in", "app": "https://portal.example.com",
         "url": "https://portal.example.com/login", "launch": "https://portal.example.com/login",
         "elements": [_el("textbox", "Password", automation_id="#password", secure=True),
                      _el("button", "Submit", automation_id="#submit"),
                      _el("heading", "Welcome", automation_id="#welcome")]},
    ], log)
    return window, browser


# -- acceptance --------------------------------------------------------------------

def test_fixture_script_compiles_and_replays_the_recording_in_order(tmp_path, monkeypatch):
    gen = _generate()
    compile(gen.source, "script.py", "exec")
    ast.parse(gen.source)
    monkeypatch.setenv("PORTAL_PW", SECRET)
    module = _load(gen.source, tmp_path)
    log: list = []
    window, browser = _fakes(log)
    code = module.main(module.run, argv=["--report-date", "2026-12-01", "--confirm", "allow",
                                         "--runs-dir", str(tmp_path / "runs")],
                       backends=lambda: {"window": window, "browser": browser}, lock=None)
    assert code == 0
    assert log == [
        ("window", "launch", "notepad.exe"),
        ("window", "w1", "Text editor", "focus", None),  # the duplicate focus collapsed
        ("window", "w1", "Text editor", "set_value", "2026-12-01"),
        ("browser", "launch", "https://portal.example.com/login"),
        ("browser", "t1", "Password", "set_value", SECRET),
        ("browser", "t1", "Submit", "click", None),
        ("window", "w1", "close_root"),
        ("window", "w2", "Don't save", "click", None),
    ]


def test_sensitive_acts_are_flagged_and_denied_without_confirmation(tmp_path, monkeypatch):
    gen = _generate()
    body = gen.source.split("\ndef run(", 1)[1]
    assert body.count("sensitive=True") == 2  # Submit, Don't save
    monkeypatch.setenv("PORTAL_PW", SECRET)
    module = _load(gen.source, tmp_path)
    log: list = []
    window, browser = _fakes(log)
    code = module.main(module.run, argv=["--report-date", "x", "--confirm", "deny", "--runs-dir", str(tmp_path)],
                       backends=lambda: {"window": window, "browser": browser}, lock=None)
    assert code == 5
    assert not any(e[2:4] == ("Submit", "click") for e in log if len(e) > 3)


def test_param_is_a_typed_required_keyword_and_its_recorded_value_is_gone():
    gen = _generate()
    assert "def run(*, report_date: str, ctx: Ctx) -> None:" in gen.source
    assert "2026-11-29" not in gen.source
    assert "ctx.wait_text(launched_1, report_date, timeout=10)" in gen.source


def test_param_types_and_defaults():
    entries = _entries()
    gen = _generate(entries, params={"report_date": {"act": 3, "type": "int", "default": 3}})
    assert "report_date: int = 3" in gen.source
    assert "str(report_date)" in gen.source
    with pytest.raises(ScriptGenError, match="not a int"):
        _generate(entries, params={"report_date": {"act": 3, "type": "int", "default": "x"}})
    with pytest.raises(ScriptGenError, match="type must be"):
        _generate(entries, params={"report_date": {"act": 3, "type": "list"}})


def test_missing_param_on_the_cli_is_a_usage_error(tmp_path):
    module = _load(_generate().source, tmp_path)
    assert module.main(module.run, argv=[], backends=lambda: {}, lock=None) == 3


def test_same_trace_gives_byte_identical_output():
    a, b = _generate(), _generate()
    assert a.source.encode("utf-8") == b.source.encode("utf-8")
    assert json.dumps(a.provenance) == json.dumps(b.provenance)


def test_browser_only_trace_has_no_uiautomation_and_no_lock():
    browser_only = [e for e in _entries() if (e.get("root") or e).get("url_re") or e.get("kind") == "header"]
    gen = generate_script(browser_only, name="portal", description="Sign in")
    imports = {a.name.split(".")[0] for n in ast.walk(ast.parse(gen.source)) if isinstance(n, ast.Import)
               for a in n.names}
    imports |= {(n.module or "").split(".")[0] for n in ast.walk(ast.parse(gen.source)) if isinstance(n, ast.ImportFrom)}
    assert "uiautomation" not in gen.source
    assert "uiautomation" not in imports
    assert "class DesktopLock" not in gen.source and "# --- template: lock ---" not in gen.source
    assert "UiaBackend" not in gen.source
    assert '"browser": BrowserBackend()' in gen.source


def test_desktop_trace_embeds_lock_and_uia_backend():
    gen = _generate()
    assert "# --- template: lock ---" in gen.source and "# --- template: uia ---" in gen.source
    assert "templates=core,lock,uia,browser" in gen.source
    assert gen.provenance["template_version"] == 1


def test_no_secret_value_in_source_or_provenance():
    entries = _entries()
    # The caller marks a typed literal as a secret; its value is in the trace but must go nowhere.
    entries[4] = dict(entries[4], value=SECRET, expect_candidates=[{"value_equals": SECRET}])
    gen = _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})
    blob = gen.source + json.dumps(gen.provenance)
    assert SECRET not in blob
    assert 'ctx.secret("NOTE_PW")' in gen.source and 'ctx.secret("PORTAL_PW")' in gen.source


def test_secret_shown_in_a_locator_refuses_to_generate():
    entries = _entries()
    entries[4] = dict(entries[4], value=SECRET)
    entries[7] = dict(entries[7], locators=[{"aria": {"name": SECRET, "role": "button"}}])
    with pytest.raises(ScriptGenError, match="secret NOTE_PW") as err:
        _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})
    assert SECRET not in str(err.value)
    with pytest.raises(ScriptGenError):
        _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})


def test_literal_on_password_field_needs_a_declared_secret():
    entries = _entries()
    entries[6] = dict(entries[6], value={"secret": True})
    with pytest.raises(ScriptGenError, match="password field"):
        _generate(entries)
    gen = _generate(entries, secrets={"PORTAL_PW": {"act": 4}})
    assert 'ctx.secret("PORTAL_PW")' in gen.source


def test_generated_script_imports_nothing_from_dagi():
    forbidden = {"rpa", "agent", "tools", "pyside_gui", "tui", "tg", "dagi"}
    bad = []
    for node in ast.walk(ast.parse(_generate().source)):
        if isinstance(node, ast.Import):
            bad += [a.name for a in node.names if a.name.split(".")[0] in forbidden]
        elif isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").split(".")[0] in forbidden):
            bad.append(node.module or ".")
    assert bad == []


def test_generated_script_runs_help_standalone(tmp_path):
    script = _generate().write(tmp_path)
    assert json.loads((tmp_path / "provenance.json").read_text(encoding="utf-8"))["template_version"] == 1
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    proc = subprocess.run([sys.executable, "-I", str(script), "--help"], capture_output=True, text=True,
                          cwd=tmp_path, env=env)
    assert proc.returncode == 0, proc.stderr
    assert "--report-date" in proc.stdout and "Write the report date" in proc.stdout


def test_generated_script_passes_its_own_check():
    gen = _generate()
    assert check_script(gen.source, gen.provenance) == []
    assert check_script(gen.source, gen.provenance, old_source=gen.source) == []


def test_helper_block_is_marked_once():
    src = _generate().source
    assert src.count(HELPER_START) == 1 and src.count(HELPER_END) == 1
    assert src.index(HELPER_START) < src.index(HELPER_END) < src.index("def run(")


def test_root_found_by_title_and_reused_until_the_trace_switches():
    gen = _generate()
    assert gen.source.count('win_1 = ctx.window(title_re=r"^Notepad$")') == 1
    assert 'launched_1 = ctx.launch("notepad.exe")' in gen.source
    assert "ctx.close_window(launched_1)" in gen.source
    assert 'ctx.wait_present(launched_2, [{"css": "#welcome"}], timeout=10)' in gen.source


def test_window_expect_becomes_wait_window():
    entries = _entries()
    entries[2] = dict(entries[2], expect_candidates=[{"window": "*Untitled - Notepad"}])
    gen = _generate(entries)
    assert r'ctx.wait_window(title_re=r"^\*?Untitled\ \-\ Notepad$", timeout=10)' in gen.source


@pytest.mark.parametrize("bad, match", [
    ({"kind": "teleport"}, "unknown trace entry kind"),
    ({"kind": "act", "n": 99, "action": "juggle", "root": {"title_re": "^x$"}, "locators": [{"uia": {"name": "x"}}]},
     "has no helper"),
])
def test_unmappable_entries_are_refused(bad, match):
    with pytest.raises(ScriptGenError, match=match):
        _generate(_entries() + [bad])


def test_bad_param_bindings_are_refused():
    with pytest.raises(ScriptGenError, match="no act 42"):
        _generate(params={"x": {"act": 42}})
    with pytest.raises(ScriptGenError, match="takes no value"):
        _generate(params={"x": {"act": 5}})
    with pytest.raises(ScriptGenError, match="identifier"):
        _generate(params={"class": {"act": 3}})
    with pytest.raises(ScriptGenError, match="bound twice"):
        _generate(params={"x": {"act": 3}}, secrets={"X_PW": {"act": 3}})


def test_awkward_strings_stay_literal():
    entries = _entries()
    odd = 'He said "hi" \\ tab\there é'
    entries[4] = dict(entries[4], value=odd, expect_candidates=[])
    gen = _generate(entries, params={})
    tree = ast.parse(gen.source)
    consts = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert odd in consts


# -- review round 1 (PR #5) ----------------------------------------------------------------

@pytest.mark.parametrize("secret", ["pw x-#1", 'p"w\\x y', "hunter2hunter"])
def test_secret_in_a_later_window_title_is_never_written(secret):
    entries = _entries()
    entries[4] = dict(entries[4], value=secret, expect_candidates=[{"window": f"Hi {secret}"}])
    # a later desktop act also sees a window title with the secret in it
    entries[9] = dict(entries[9], expect_candidates=[{"window": f"Saved {secret}"},
                                                     {"present": {"uia": {"automation_id": "SecondaryButton"}}}])
    gen = _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})
    import re as _re
    for form in {secret, _re.escape(secret), json.dumps(secret)[1:-1], repr(secret)[1:-1]}:
        assert form not in gen.source and form not in json.dumps(gen.provenance)
    assert "ctx.wait_window(" not in gen.source.split("\ndef run(", 1)[1]
    assert 'ctx.wait_present(win_1, [{"uia": {"automation_id": "SecondaryButton"}}], timeout=10)' in gen.source


def test_secret_in_a_root_title_refuses_to_generate():
    entries = _entries()
    entries[4] = dict(entries[4], value="hunter22")
    entries[9] = dict(entries[9], root={"app": "x", "kind": "window", "title_re": r"^hunter\d+\ \-\ Notepad$"})
    with pytest.raises(ScriptGenError, match="NOTE_PW"):
        _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})


@pytest.mark.parametrize("secret", ["a", "pw", "test", "Notepad"])
def test_short_or_common_secret_does_not_trip_on_the_helper_block(secret):
    entries = _entries()
    entries[4] = dict(entries[4], value=secret, expect_candidates=[])
    if secret == "Notepad":  # really in the recording's titles: refused, naming the secret
        with pytest.raises(ScriptGenError, match="NOTE_PW"):
            _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})
    else:
        gen = _generate(entries, params={}, secrets={"NOTE_PW": {"act": 3}})
        assert 'ctx.secret("NOTE_PW")' in gen.source


@pytest.mark.parametrize("name", ["win_1", "launched_1", "tab_3", "str", "pathlib", "main", "run", "Ctx",
                                  "UiaBackend", "find_unique", "time"])
def test_param_names_that_clash_are_refused(name):
    with pytest.raises(ScriptGenError, match="clashes"):
        _generate(params={name: {"act": 3}})
