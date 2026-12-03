"""Parse a halted rpa_run/rpa_patch result for the conversation's halt card.

``tools/rpa/_run.py`` includes the evidence directory in its halt line.
``rpa_patch`` can carry the same output after a patch. The script's
``halt.json`` may follow the line.

    Step `<step_id>` halted: <reason>. Evidence: <run_dir>. Offer the Admiral
    a repair (rpa_repair) — do not start it unasked.

``<reason>`` may itself contain ``". Evidence: "``-like text, so the line is
split on the *last* occurrence of that separator, not the first.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

__all__ = ["HaltInfo", "parse_rpa_halt"]

_RPA_TOOLS = ("rpa_run", "rpa_patch")
_SUFFIX = "Offer the Admiral a repair (rpa_repair) — do not start it unasked."
_STEP_RE = re.compile(r"^Step `([^`\n]+)` halted: (.*)", re.DOTALL | re.MULTILINE)
_EVIDENCE_SEP = ". Evidence: "


@dataclass(frozen=True)
class HaltInfo:
    name: str
    step: str
    reason: str
    run_dir: Path
    screenshot: Path | None


def parse_rpa_halt(tool_name: str, result: object) -> HaltInfo | None:
    """Find a halt with an evidence path that identifies the saved script."""
    if tool_name not in _RPA_TOOLS or not isinstance(result, str):
        return None

    suffix_at = result.find(_SUFFIX)
    if suffix_at == -1:
        return None
    head = result[:suffix_at].rstrip()
    if head.endswith("."):
        head = head[:-1]

    match = _STEP_RE.search(head)
    if match is None:
        return None
    step, rest = match.group(1), match.group(2)

    sep_at = rest.rfind(_EVIDENCE_SEP)
    if sep_at == -1:
        return None
    reason = rest[:sep_at]
    evidence = rest[sep_at + len(_EVIDENCE_SEP):]
    if not evidence or evidence == "None":
        return None
    run_dir = Path(evidence)

    name = run_dir.parent.parent.name
    if not name:
        return None
    for filename in ("screenshot.png", "halt.png"):
        screenshot = run_dir / filename
        if screenshot.is_file():
            return HaltInfo(name=name, step=step, reason=reason, run_dir=run_dir, screenshot=screenshot)

    return HaltInfo(name=name, step=step, reason=reason, run_dir=run_dir, screenshot=None)
