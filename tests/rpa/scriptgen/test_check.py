"""FR-0003: the provenance check that model edits to script.py must pass."""
from __future__ import annotations

import pytest

from rpa.scriptgen.check import check_script, extract_locators
from tests.rpa.scriptgen.test_generate import _generate


@pytest.fixture(scope="module")
def gen():
    return _generate()


def _kinds(problems):
    return sorted(p.kind for p in problems)


def _edit(source, old, new, count=1):
    assert old in source, old
    return source.replace(old, new, count)


def test_extract_locators_skips_the_helper_block(gen):
    locators = extract_locators(gen.source)
    assert {"css": "#welcome"} in locators
    assert {"uia": {"automation_id": "SecondaryButton"}} in locators
    # every extracted locator was observed
    assert all(loc in gen.provenance["locators"] for loc in locators)


def test_added_locator_not_in_provenance_is_flagged(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                '    ctx.click(launched_1, [{"uia": {"name": "Format", "role": "MenuItem"}}])\n'
                "    ctx.close_window(launched_1)\n")
    problems = check_script(new, gen.provenance, old_source=gen.source)
    assert _kinds(problems) == ["locator_not_in_provenance"]
    assert "Format" in problems[0].message and problems[0].blocking


def test_locator_hidden_in_a_variable_is_still_checked(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                '    menu = [{"uia": {"name": "Format", "role": "MenuItem"}}]\n'
                "    ctx.click(launched_1, menu)\n"
                "    ctx.close_window(launched_1)\n")
    assert _kinds(check_script(new, gen.provenance)) == ["locator_not_in_provenance"]


def test_reusing_observed_locators_in_a_loop_is_fine(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                "    for _ in range(2):\n"
                '        if ctx.exists(launched_2, [{"css": "#welcome"}]):\n'
                '            ctx.wait_present(launched_2, [{"css": "#welcome"}])\n'
                "    ctx.close_window(launched_1)\n")
    assert check_script(new, gen.provenance, old_source=gen.source) == []


def test_dynamic_locator_cannot_be_verified(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                '    ctx.click(launched_1, [{"uia": {"name": report_date}}])\n'
                "    ctx.close_window(launched_1)\n")
    assert _kinds(check_script(new, gen.provenance)) == ["dynamic_locator"]


@pytest.mark.parametrize("line", ["import subprocess", "from os import system", "import importlib",
                                  "import requests", "from . import x", "import ctypes.wintypes"])
def test_disallowed_import_is_flagged(gen, line):
    new = _edit(gen.source, "\n\ndef run(", f"\n\n{line}\n\n\ndef run(")
    assert _kinds(check_script(new, gen.provenance)) == ["import_not_allowed"]


@pytest.mark.parametrize("line", ["import datetime", "from datetime import date, timedelta", "import csv",
                                  "import pathlib", "from selenium.webdriver.common.keys import Keys"])
def test_allowed_import_passes(gen, line):
    new = _edit(gen.source, "\n\ndef run(", f"\n\n{line}\n\n\ndef run(")
    assert check_script(new, gen.provenance) == []


def test_dynamic_code_builtins_are_flagged(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                "    __import__('subprocess').run(['calc'])\n    ctx.close_window(launched_1)\n")
    assert _kinds(check_script(new, gen.provenance)) == ["forbidden_call"]


def test_edited_helper_block_is_flagged(gen):
    new = _edit(gen.source, "return any(p.search(text) for p in _SENSITIVE_PATTERNS)", "return False")
    problems = check_script(new, gen.provenance, old_source=gen.source)
    assert _kinds(problems) == ["helper_block_changed"]


def test_missing_helper_block_is_flagged(gen):
    new = gen.source.replace("# --- end dagi helpers", "# --- gone", 1)
    assert "helper_block_missing" in _kinds(check_script(new, gen.provenance))


def test_removed_sensitive_flag_is_reported_not_blocking(gen):
    new = _edit(gen.source, "], sensitive=True)", "])")
    problems = check_script(new, gen.provenance, old_source=gen.source)
    assert _kinds(problems) == ["sensitive_removed"]
    assert problems[0].blocking is False
    assert "click" in problems[0].message


def test_syntax_error_is_a_problem(gen):
    assert _kinds(check_script(gen.source + "\ndef (:\n", gen.provenance)) == ["syntax_error"]


# -- review round 1 (PR #5) ----------------------------------------------------------------

@pytest.mark.parametrize("snippet", [
    '[{"css": "#evil", "uia": {"name": "ok"}}]',  # extra key: the backend reads only the first
    '[{"c" + "ss": "#evil"}]',                    # computed key
    '[dict(css="#evil")]',
    '[{k: "#evil" for k in ["css"]}]',
    '[{**{"css": "#evil"}}]',
])
def test_hidden_locator_forms_are_flagged(gen, snippet):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                f"    ctx.click(launched_2, {snippet})\n    ctx.close_window(launched_1)\n")
    problems = check_script(new, gen.provenance, old_source=gen.source)
    assert problems and all(p.blocking for p in problems), snippet


def test_locator_assembled_by_item_assignment_is_flagged(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                '    loc = {}\n    loc["css"] = "#evil"\n    ctx.click(launched_2, [loc])\n'
                "    ctx.close_window(launched_1)\n")
    assert "dynamic_locator" in _kinds(check_script(new, gen.provenance, old_source=gen.source))


def test_locator_parsed_from_a_string_is_flagged(gen):
    new = _edit(gen.source, "    ctx.close_window(launched_1)\n",
                "    import json\n    ctx.click(launched_2, json.loads('[{\"css\": \"#evil\"}]'))\n"
                "    ctx.close_window(launched_1)\n")
    kinds = _kinds(check_script(new, gen.provenance, old_source=gen.source))
    assert "import_not_allowed" in kinds and "dynamic_locator" in kinds
