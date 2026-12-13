---
title: 'RPA scripts: the agent explores a UI, then writes an ordinary Python script on the dagi_rpa library'
description: 'Design 2026-12-13 (supersedes 2026-11-30 record -> generate): the agent explores with computer_use_*, writes .dagi/rpa/<name>/script.py with write/edit on `from dagi_rpa import Ctx, main`; rpa_run keeps the confirm bridge, Esc, window adoption and last_run; no trace, generator, provenance, check or patch approval; adds ctx.text, after, name_re; fixes the retry that repeats a sent act (G5).'
tags: [rpa, computer-use, script.py, dagi_rpa, agent-authored, rpa_run, ctx.text, after, name_re, retry, G5, confirm, workflows-rail]
updated: 2026-12-13
---
# RPA scripts

Decision: [rpa-agent-authored-scripts](../decisions/rpa-agent-authored-scripts.md) (2026-12-13). It supersedes
the record -> generate design of 2026-11-30 ([old decision](../decisions/rpa-standalone-python-scripts.md),
FR-0002 to FR-0008). Exploring stays the same: the `computer_use_*` tools, drivers, resolver,
observations, `SafetyGate`, desktop lock and screenshot retention in `rpa/`.

Status: **implemented 2026-12-13** on branch `feat/rpa-agent-authored-scripts`.

## Flow

1. **Explore.** The agent drives the app with `computer_use_list_windows / _inspect_window /
   _interact_with_window / _wait_for_window_state`. It reruns and inspects different elements as it needs. It may
   look at screenshots to understand the app, but it takes locators from the inspect outlines
   (`[index] Role "name" id=...`), not from pixels.
2. **Write.** The agent writes `.dagi/rpa/<name>/script.py` with `write`/`edit`, like any other script. The
   script may import anything (ML models, pandas, files, network). Nothing approves the write.
3. **Run and fix.** The agent runs the script with `rpa_run(name, args)`, reads the result and the halt evidence,
   explores again and edits. It repeats this as many times as necessary.
4. **Test.** The Admiral tests the script. That is the review.

## Script shape

```python
#!/usr/bin/env python
"""copy_order — Copy the order number, normalize it, paste it into the CRM."""
from dagi_rpa import Ctx, main
from my_models import normalize          # any import is allowed

def run(*, ctx: Ctx, uppercase: bool = False) -> None:
    src = ctx.window(title_re=r"^Orders.*$")
    order = ctx.text(src, [{"uia": {"automation_id": "lblOrderNo"}},
                           {"uia": {"role": "Text", "after": {"role": "Text", "name": "Order no:"}}},
                           {"uia": {"role": "Text", "name_re": r"^Order \d+$"}}])
    value = normalize(order).upper() if uppercase else normalize(order)
    crm = ctx.window(title_re=r"^CRM.*$")
    ctx.set_value(crm, [{"uia": {"role": "Edit", "name": "Order number"}}], value)
    ctx.click(crm, [{"uia": {"role": "Button", "name": "Save"}}], sensitive=True)

if __name__ == "__main__":
    raise SystemExit(main(run, name="copy_order"))
```

- `main()` builds argparse from `run()`'s keyword parameters (as today) and handles `--confirm`, `--runs-dir`,
  the exit codes and the final JSON result line.
- Backends load on demand by root kind (window -> uiautomation, tab -> selenium). A script does not list them.

## dagi_rpa library

A new top-level package `dagi_rpa/`, made from `rpa/scriptgen/templates/` (`core`, `lock`, `uia`, `browser`).
Add it to `[tool.setuptools.packages.find] include` in `pyproject.toml`. `rpa_run` puts the dagi root on
`PYTHONPATH`. By-hand runs in another env need `pip install -e <dagi root>`. `Ctx` is a stable API: a change that
breaks it needs a test that shows it.

Kept behaviour (from the templates, unchanged):

| Concern | Behaviour |
|---|---|
| Locator ladder | `find_unique`: rungs in order; the first rung with exactly one match wins; >1 -> halt `Ambiguous`; none -> halt `NotFound`; `coords` only with `allow_coords=True`. |
| Sensitive acts | `confirm()` before an act with `sensitive=True` or a gated act on an element whose name is sensitive. Modes: `ask` (console; deny without a TTY), `deny`, `dagi` (JSON-line bridge answered by `rpa_run` through `ask_user`, no recommended option, timeout = deny), `allow`. |
| Secrets | `ctx.secret("NAME")` reads env only; never printed; redacted in evidence. Password fields refuse literal values. |
| Desktop lock | Real input takes `~/.dagi/rpa/desktop.lock`; browser-only runs do not. |
| Stop | Ctrl+C and the mouse-corner failsafe -> exit 4; Esc from dagi terminates the subprocess. |
| Halt evidence | `runs/<ts>/halt.json` (line, helper, locators, reason), `screenshot.png`, `outline.txt`. |
| Exit codes | 0 ok, 1 degraded, 2 halted, 3 usage, 4 cancelled, 5 denied. |
| Opened windows | Final stdout line `{"dagi_rpa": "result", ..., "opened": [...]}`; `rpa_run` adopts the windows. |

New:

- **`ctx.text(root, locators, *, default=<none>) -> str`:** the element's value, else its name. If no element
  matches, it halts `NotFound`, unless the call gives `default`. Ambiguous still halts.
- **`after` rung field:** `{"uia"|"aria": {"role": R, "after": {<role/name of the anchor>}}}` matches the nearest
  next sibling with role R after the one anchor element. The anchor itself must be unique, else halt `Ambiguous`.
  The search stops where the anchor's parent subtree ends in the depth-first outline: `path` is only
  `Role:Name` text, so two unnamed panes look like one parent (review finding, 2026-12-13).
- **`name_re` rung field:** a regex (`re.fullmatch`) in place of `name`. More than one match -> `Ambiguous`.
- **`--confirm allow` needs a person:** `main()` refuses `allow` (exit 3) unless stdin and stdout are real
  TTYs. On Windows, stdin redirected from `NUL` reports `isatty() == True`
  ([note](../notes/unattended-ask-user-is-not-consent.md)); the check is as strong as the TTY test.
  `rpa_run` cannot pass `allow`: it always adds `--confirm dagi`, and its `args` accept only `run()` parameters.
  The agent's `bash` runs have pipes, not TTYs, so they are refused.
- **G5 retry fix:** in `_act`, a retry happens only when the failure came *before* the act was sent (find,
  ambiguity before the act). If the backend raises after the act was sent, halt at once with reason
  `act sent, outcome unknown`. Never repeat the act, and never reuse an earlier confirmation. Add optional
  `expect=<locators>` / `expect_window=<title_re>` with `expect_timeout` to the act helpers: they wait again for the
  *check* only and never repeat the act. Then scripts do not need their own `for` + `try` retry loops around acts.

## Tools

| Tool / module | Change |
|---|---|
| `computer_use_*` | Unchanged. |
| `rpa_run` | Kept. Runs `script.py` with the dagi interpreter, `PYTHONPATH` = dagi root, `--confirm dagi`. Removes `_check_warnings` / `_expected_block` (no check). Keeps the confirm bridge, EscWatcher, window adoption, `last_run`. On halt it returns `halt.json` and the evidence paths; the agent reads them with `read`. |
| `rpa_record`, `rpa_save`, `rpa_patch`, `rpa_repair` | Removed (with `tools/rpa/_record.py`, `_repair.py`, their registration in `agent/tools.py` and the GUI labels). |
| `rpa/scriptgen/` (generate, check, patch, migrate, `_legacy_yaml`, templates) | Removed; templates move to `dagi_rpa/`. |
| `rpa/trace.py`, `python -m rpa migrate` | Removed, with the recorder hooks in `tools/ui/_tools.py`. `rpa/store.py` stays (the GUI rail and `python -m rpa list/show` read scripts through it). |
| GUI Workflows rail and halt card | Lists `.dagi/rpa/*/script.py` as today. Run stays. Repair sends `rpa.api.repair_request(name, run_dir)`: "Repair script `<name>`. Its last halt evidence is in ... edit script.py and rerun it with rpa_run." The halt card parses the `rpa_run` halt line ("If you are writing this script now, fix it: ..."). |
| `rpa_run` description | The agent's only guide (there is no RPA skill): a short `dagi_rpa` API reference, and the rules. Tell the agent: explore, take locators from outlines, write `script.py` on `dagi_rpa`, run with `rpa_run` (never `bash python script.py` for scripts with sensitive acts), never pass `--confirm allow`. |
| `.dagi/rpa/` contents | `play_2048`, `s2-check`, `s2-check-2`, `s2-check-3` moved to the Windows Recycle Bin (M3; untracked). `firefox-profile` kept. |

## Implementation plan

1. Write the failing tests for the new library behaviour first (see Tests 1 and the G5 test), and confirm that
   they fail.
2. Create `dagi_rpa/` from the templates. Port `tests/rpa/scriptgen/test_templates.py` to `tests/dagi_rpa/`. Add
   `ctx.text`, `after`, `name_re`, the `allow` guard and the G5 fix.
3. Change `rpa_run` (PYTHONPATH, env flag, remove check warnings). Update its tests.
4. Remove `rpa_record/save/patch/repair`, `rpa/scriptgen/`, unused `rpa/trace.py`/`store.py`/migrate CLI, and
   their tests. Update the GUI Repair action and labels.
5. Update tool descriptions and the RPA guidance. Delete the four test scripts.
6. Update AGENTS.md (RPA line) and this page's status.

## Tests (acceptance)

1. **Library (fake backends, default suite):** the ladder halts on `Ambiguous` / `NotFound`; `after` picks the
   nearest next sibling and halts on an ambiguous anchor; `name_re` halts when two elements match; `ctx.text` with
   and without `default`; confirm modes `ask` / `deny` / `dagi`; secrets redacted in halt evidence; `--confirm allow`
   refused without real TTYs.
2. **G5 regression (must fail before the fix):** a fake backend that sends the click and then raises; with
   `retry=1` the click count is 1 and the result is a halt with `outcome unknown`. Also: an `expect` timeout does
   not repeat the act.
3. **`rpa_run`:** a hand-written script with `from dagi_rpa import ...` plus a third-party import runs; confirm
   bridge, Esc cancel, window adoption and `last_run` work.
4. **Removal:** the four tools are not registered; `rpa/scriptgen/` is gone and no test imports it; the GUI Repair
   button sends the plain message (GUI suite, `pyside_gui/tests`).
5. **End-to-end (`desktop` marker, opt-in, only with the Admiral's consent):** the agent explores the tk/qt fixture,
   writes a script that reads a label-anchored value with `ctx.text`, changes it in plain Python (stand-in for the ML
   step) and sets it in another field; the script passes two reruns through `rpa_run`.
6. **Docs:** this page, the decision, AGENTS.md and the tool descriptions agree.

## Superseded

The 2026-11-30 design (trace -> deterministic generator -> embedded helper block, provenance check, `rpa_patch`
diff approval, `rpa_repair`, YAML migration) is in git history before 2026-12-13 and in FR-0002 to FR-0008.
Improvement ideas 3 to 6 in [rpa-improvements-from-2048-test](../todo/rpa-improvements-from-2048-test.md) are
answered by this design (read helpers, no provenance, `name_re`, no recording).
