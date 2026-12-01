"""tests/rpa/scriptgen/test_patch.py — apply a unified diff to script.py, check it, write it guarded (FR-0005)."""
from __future__ import annotations

import difflib
import json
from pathlib import Path

import pytest

from rpa import RpaError
from rpa.scriptgen.generate import generate_script
from rpa.scriptgen.patch import PatchError, apply_unified_diff, preview_patch, write_patch

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "scriptgen_trace.jsonl"


def _script():
    entries = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
    return generate_script(entries, name="demo", description="fixture")


def _diff(old: str, new: str) -> str:
    return "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                        "a/script.py", "b/script.py"))


def _written(tmp_path):
    generated = _script()
    generated.write(tmp_path)
    return generated, tmp_path / "script.py"


# -- apply_unified_diff ----------------------------------------------------------------------

def test_apply_round_trips_a_difflib_diff():
    old = "a\nb\nc\nd\ne\nf\ng\nh\n"
    new = "a\nB\nc\nd\ne\nf\ng\nH\nI\n"
    assert apply_unified_diff(old, _diff(old, new)) == new


def test_apply_tolerates_wrong_hunk_line_numbers_when_the_context_is_unique():
    old = "x = 1\ny = 2\nz = 3\n"
    diff = "--- a/script.py\n+++ b/script.py\n@@ -40,3 +40,3 @@\n x = 1\n-y = 2\n+y = 5\n z = 3\n"
    assert apply_unified_diff(old, diff) == "x = 1\ny = 5\nz = 3\n"


def test_apply_refuses_context_that_does_not_match():
    with pytest.raises(PatchError, match="does not match"):
        apply_unified_diff("x = 1\ny = 2\n", "@@ -1,2 +1,2 @@\n x = 1\n-y = 3\n+y = 4\n")


def test_apply_refuses_ambiguous_context():
    old = "p\nq\np\nq\n"
    with pytest.raises(PatchError, match="ambiguous"):
        apply_unified_diff(old, "@@ -9,2 +9,2 @@\n p\n-q\n+Q\n")


def test_apply_refuses_text_that_is_not_a_diff():
    with pytest.raises(PatchError, match="no hunks"):
        apply_unified_diff("x\n", "please change x to y")


def test_apply_counts_must_match_the_header():
    with pytest.raises(PatchError, match="header"):
        apply_unified_diff("x\ny\n", "@@ -1,3 +1,3 @@\n x\n-y\n+z\n")


def test_patch_error_is_an_rpa_error():
    assert issubclass(PatchError, RpaError)


# -- preview_patch ---------------------------------------------------------------------------

def test_a_new_locator_not_in_provenance_is_a_blocking_problem():
    generated = _script()
    new = generated.source.replace('{"css": "#submit"}', '{"css": "#send"}', 1)
    assert new != generated.source
    preview = preview_patch(generated.source, generated.provenance, _diff(generated.source, new))
    assert [p.kind for p in preview.problems] == ["locator_not_in_provenance"]
    assert not preview.ok


def test_extra_observed_locators_make_the_same_diff_acceptable():
    generated = _script()
    new = generated.source.replace('{"css": "#submit"}', '{"css": "#send"}', 1)
    send = {"css": "#send"}
    preview = preview_patch(generated.source, generated.provenance, _diff(generated.source, new),
                            extra_locators=[send])
    assert preview.ok and preview.problems == []
    assert send in preview.provenance["locators"]


def test_a_diff_touching_the_helper_block_is_refused():
    generated = _script()
    new = generated.source.replace("def find_unique(", "def find_unique_(", 1)
    preview = preview_patch(generated.source, generated.provenance, _diff(generated.source, new))
    assert "helper_block_changed" in [p.kind for p in preview.problems]
    assert not preview.ok


def test_removing_sensitive_true_is_reported_not_blocking():
    generated = _script()
    run_at = generated.source.index("def run(")
    body = generated.source[run_at:]
    assert ", sensitive=True)" in body
    new = generated.source[:run_at] + body.replace(", sensitive=True)", ")", 1)
    preview = preview_patch(generated.source, generated.provenance, _diff(generated.source, new))
    assert preview.ok
    assert len(preview.sensitive_removed) == 1 and "sensitive=True" in preview.sensitive_removed[0]


def test_an_empty_diff_is_no_change():
    generated = _script()
    preview = preview_patch(generated.source, generated.provenance, "")
    assert preview.unchanged and preview.diff_text == ""


def test_the_shown_diff_is_computed_from_the_result_not_echoed():
    generated = _script()
    new = generated.source.replace('"""fixture"""', '"""fixture, edited"""', 1)
    model_diff = _diff(generated.source, new).replace("--- a/script.py", "--- a/anything-else.py")
    preview = preview_patch(generated.source, generated.provenance, model_diff)
    assert preview.new_source == new
    assert preview.diff_text.startswith("--- a/script.py\n+++ b/script.py\n")


# -- write_patch -----------------------------------------------------------------------------

def test_write_updates_script_and_provenance(tmp_path):
    generated, script = _written(tmp_path)
    new = generated.source.replace('"""fixture"""', '"""fixture, edited"""', 1)
    extra = {"uia": {"automation_id": "brandNew"}}
    preview = preview_patch(script.read_text(encoding="utf-8"), generated.provenance,
                            _diff(generated.source, new), extra_locators=[extra])
    write_patch(tmp_path, preview)
    assert script.read_bytes() == new.encode("utf-8")
    provenance = json.loads((tmp_path / "provenance.json").read_text(encoding="utf-8"))
    assert extra in provenance["locators"]
    assert all(loc in provenance["locators"] for loc in generated.provenance["locators"])


def test_write_refuses_if_the_file_changed_since_the_preview(tmp_path):
    generated, script = _written(tmp_path)
    new = generated.source.replace('"""fixture"""', '"""fixture, edited"""', 1)
    preview = preview_patch(generated.source, generated.provenance, _diff(generated.source, new))
    script.write_text(generated.source + "\n# hand edit\n", encoding="utf-8")
    before = script.read_bytes()
    with pytest.raises(PatchError, match="changed"):
        write_patch(tmp_path, preview)
    assert script.read_bytes() == before


def test_write_refuses_a_preview_with_problems(tmp_path):
    generated, script = _written(tmp_path)
    new = generated.source.replace("def find_unique(", "def find_unique_(", 1)
    preview = preview_patch(generated.source, generated.provenance, _diff(generated.source, new))
    with pytest.raises(PatchError):
        write_patch(tmp_path, preview)
    assert script.read_text(encoding="utf-8") == generated.source
