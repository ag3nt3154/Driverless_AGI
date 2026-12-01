"""rpa/scriptgen/patch.py — apply a model's unified diff to `script.py`, check it, write it guarded.

Pure apart from `write_patch`. `preview_patch` applies the diff to an in-memory copy and runs
`check_script` against provenance plus any locators observed live this session; the diff the
Admiral is shown is recomputed from the result (never the model's own text), so what he approves
is exactly what gets written. `write_patch` refuses if `script.py` changed since the preview.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import pathlib
import re
from dataclasses import dataclass, field

from rpa import RpaError
from rpa.scriptgen.check import Problem, check_script

__all__ = ["PatchError", "PatchPreview", "apply_unified_diff", "preview_patch", "write_patch"]

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class PatchError(RpaError):
    """The diff cannot be applied, or the patched script cannot be written."""


def _hunks(diff: str) -> list[tuple[int, list[str], list[str]]]:
    """(old start, old lines, new lines) per hunk; `---`/`+++` headers and `\\ No newline` skipped."""
    hunks, lines, i = [], diff.splitlines(), 0
    while i < len(lines):
        match = _HUNK_RE.match(lines[i])
        i += 1
        if match is None:
            continue
        old_n = int(match.group(2)) if match.group(2) is not None else 1
        new_n = int(match.group(4)) if match.group(4) is not None else 1
        old, new = [], []
        while i < len(lines) and (len(old) < old_n or len(new) < new_n):
            line = lines[i]
            i += 1
            tag, text = (line[:1], line[1:]) if line else (" ", "")
            if tag == "\\":
                continue
            if tag not in " -+":
                raise PatchError(f"diff line {i} is not part of a hunk: {line[:60]!r}")
            if tag in " -":
                old.append(text)
            if tag in " +":
                new.append(text)
        if len(old) != old_n or len(new) != new_n:
            raise PatchError(f"hunk at diff line {i} has {len(old)}/{len(new)} lines, header says {old_n}/{new_n}")
        hunks.append((int(match.group(1)), old, new))
    return hunks


def apply_unified_diff(source: str, diff: str) -> str:
    """`source` with `diff` applied. A hunk applies where its header says, else at the one place its
    old lines occur; mismatched or ambiguous context raises `PatchError` (never a fuzzy guess)."""
    hunks = _hunks(diff)
    if not hunks:
        raise PatchError("the diff has no hunks (expected a unified diff with @@ lines)")
    lines = source.splitlines()
    offset = 0
    for number, (start, old, new) in enumerate(hunks, start=1):
        at = max(start - 1, 0) + offset if old else start + offset
        if lines[at:at + len(old)] != old:
            places = [k for k in range(len(lines) - len(old) + 1) if lines[k:k + len(old)] == old]
            if not places:
                raise PatchError(f"hunk {number} does not match the script (its context or removed lines differ)")
            if len(places) > 1:
                raise PatchError(f"hunk {number} is ambiguous: its lines occur {len(places)} times; add context")
            at = places[0]
        lines[at:at + len(old)] = new
        offset += len(new) - len(old)
    return "\n".join(lines) + ("\n" if source.endswith("\n") or not source else "")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _key(locator) -> str:
    return json.dumps(locator, sort_keys=True, ensure_ascii=False)


@dataclass(frozen=True)
class PatchPreview:
    old_source: str
    new_source: str
    diff_text: str                   # recomputed from old -> new; "" when unchanged
    problems: list[Problem]          # blocking only
    sensitive_removed: list[str]     # report-only `sensitive_removed` messages
    provenance: dict                 # provenance after the write (old + extra locators)
    base_hash: str = field(repr=False, default="")

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def unchanged(self) -> bool:
        return self.new_source == self.old_source


def preview_patch(source: str, provenance: dict, diff: str, *, extra_locators=()) -> PatchPreview:
    """Apply `diff` in memory and check the result against provenance + `extra_locators`."""
    new_source = apply_unified_diff(source, diff) if (diff or "").strip() else source
    locators, seen = [], set()
    for loc in [*((provenance or {}).get("locators") or []), *extra_locators]:
        if _key(loc) not in seen:
            seen.add(_key(loc))
            locators.append(loc)
    locators.sort(key=_key)
    merged = {**(provenance or {}), "locators": locators}
    problems = check_script(new_source, merged, old_source=source) if new_source != source else []
    diff_text = "".join(difflib.unified_diff(
        source.splitlines(keepends=True), new_source.splitlines(keepends=True), "a/script.py", "b/script.py"))
    return PatchPreview(
        old_source=source, new_source=new_source, diff_text=diff_text,
        problems=[p for p in problems if p.blocking],
        sensitive_removed=[p.message for p in problems if not p.blocking and p.kind == "sensitive_removed"],
        provenance=merged, base_hash=_sha(source),
    )


def write_patch(directory, preview: PatchPreview) -> pathlib.Path:
    """Write the patched `script.py` and provenance; refuse if the preview has problems or the
    file changed since `preview_patch` read it."""
    if not preview.ok:
        raise PatchError("the patch has problems; it was not written")
    directory = pathlib.Path(directory)
    script = directory / "script.py"
    current = script.read_bytes().decode("utf-8")
    if _sha(current) != preview.base_hash:
        raise PatchError(f"{script} changed since the patch was previewed; preview it again")
    with open(script, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(preview.new_source)
    with open(directory / "provenance.json", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(preview.provenance, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return script
