---
title: GUI Plan Panel Moved to Left-Sidebar Tab
description: PySide right-sidebar PLAN section moved to new 4th left-sidebar PlanView showing plan title and colour-coded subtask statuses; 2s _poll_plan kept; 70 GUI tests
tags: [PlanView, plan_view.py, _poll_plan, LeftSidebar.update_plan, right_sidebar, parse_subtask_statuses, dagi/gui-plan-sidebar-tab]
updated: 2026-09-05
---
Related: [context](../design/context.md), [[subtask_002_pyside-left-sidebar]]

# GUI Plan Panel → Left-Sidebar Tab

## Summary

Moved the active-plan display out of the PySide GUI right sidebar into a new
**4th left-sidebar rail view** (alongside history / files / viewer). The plan
panel shows the active plan's title and one colour-coded row per subtask with
its live status. The right sidebar no longer has a PLAN section. Freshness
semantics are unchanged: a 2 s `QTimer` poll (`DagiMainWindow._poll_plan`)
reads the bound agent loop's `config.active_plan_file`, parses it with
`tools/_plan_parser.parse_subtask_statuses`, and pushes into the plan view.
No persisted-sidecar polling (deliberate decision — the GUI has no thread id
before its first agent run).

## Key Files

| File | Role |
|------|------|
| `pyside_gui/sidebars/plan_view.py` | **New** `PlanView` widget — title label + non-interactive `QListWidget` of subtask rows |
| `pyside_gui/left_sidebar.py` | `_VIEW_NAMES`/`_RAIL_ICONS` extended; `_plan_view` appended last (indices history=0/files=1/viewer=2 unchanged); `update_plan(subtasks, title)` delegation |
| `pyside_gui/right_sidebar.py` | PLAN header/label/state/`update_plan`/`_refresh_plan` removed (all other sections intact) |
| `pyside_gui/app.py` | `_poll_plan` routes both branches to `self._left_sidebar.update_plan(...)` — same logic, same 542-line count |
| `pyside_gui/commands.py` | `/clear` clears the left-sidebar plan view (`update_plan([], "")`) |

## Data Model / Status Vocabulary

Subtask rows consume the parser shape (`{"name", "status"}`) directly. Status
glyphs/colours (module constants in `plan_view.py`):

| Status | Glyph | Colour |
|--------|-------|--------|
| pending | `[ ]` | `#6c7086` (grey) |
| in_progress | `[~]` | `#f9e2af` (amber) |
| complete | `[x]` | `#a6e3a1` (green) |
| failed | `[!]` | `#f38ba8` (red) |
| unknown / fallback | `[?]` | `#a6adc8` (muted) |

Empty/cleared state shows a muted, non-selectable "No active plan"
placeholder. Identical snapshots are no-ops (prevents 2 s poll repaint churn).
Rows are non-interactive; plan title label hides when empty.

## Decisions

1. **Content mirrors the old compact section** (title + subtask statuses) with
   colour-coded rows — no Objective/Approach/Notes rendering, no clickable
   subtasks (user decision).
2. **Data flow relocated only**: same 2 s poll, same source, cleared on
   session reset. No sidecar persistence polling across idle/restart (user
   decision).
3. **Plan view appended last** so existing view indices and behaviours are
   untouched; `LeftSidebar.update_plan` delegates (main window never reaches
   into the view directly).

## Testing

- `pyside_gui/tests/test_plan_view.py` (6) — rendering per status, colours,
  non-selectable rows, clear→placeholder, unknown fallback, snapshot no-op.
- `pyside_gui/tests/test_plan_poll.py` (4) — method-level `_poll_plan` routing
  with `DagiMainWindow.__new__` + fakes: real temp plan file → parsed push;
  no-plan → clear; no loop → no-op; unreadable file → silent return.
- `pyside_gui/tests/test_left_sidebar.py` — rail count 3→4; plan activation
  (index 3, expansion), active-rail style, re-click collapse, delegation.
- `pyside_gui/tests/test_commands.py` — `/clear` clears the left sidebar.
- `pyside_gui/tests/test_expression_widget.py` — right-sidebar headers now
  `["TOKENS", "CONTEXT"]`.

Full GUI suite: **70 passed, 1 failed** (the pre-existing
`test_pyside_app_stays_under_file_cap`: app.py = 542 lines > 500 — unchanged,
open debt).

## Environment / Run Notes (Windows)

- **pytest-qt 4.5.0 was missing from the `dagi` env** (the `qtbot`-based
  suites were unrunnable); it is now installed (test-only dependency).
- Qt tests must be run via a **DLL bootstrap** so `pyside_gui` registers
  PySide6 DLL directories before the pytest-qt plugin imports QtCore:
  `conda run -n dagi python -c "import pyside_gui; import pytest; raise SystemExit(pytest.main(['pyside_gui/tests','-q','--noconftest','-p','no:cacheprovider']))"`
  (`--noconftest` also skips the root RAM-watchdog conftest).
- pytest-qt surfaced a latent crash in
  `test_stale_pending_ask_cleared_on_agent_done` (`__new__`-built window →
  `_notify` → `isActiveWindow()` on uninitialized Qt base): fixed by stubbing
  `app._notify = MagicMock()` in that test (test-only).

## Impact

- **UX**: plan status is a first-class, wider, colour-coded panel in the left
  rail instead of cramped monochrome text on the right.
- **Code**: extends the documented "new views are trivial to add" sidebar
  architecture (see [[subtask_002_pyside-left-sidebar]]); the right sidebar is
  slimmer; single delegation point `LeftSidebar.update_plan`.

## Next Steps / Open Debt

- app.py is 542 lines (>500 AGENTS.md cap); `test_pyside_app_stays_under_file_cap`
  stays red until app.py is split — this delivery kept it flat.
- Commits not yet made (awaiting user approval); selective staging required —
  the branch carries an unrelated uncommitted plan-mode-removal refactor
  (including a one-line `_poll_plan` change) that must not be swept into the
  delivery commit.
  **Resolved 2026-09-05:** the Admiral instead approved one combined commit of
  the whole changeset (refactor + GUI + four review fixes) — see
  [[subtask_007_review-fixes-and-commit-4ed9f37]].
- Plan doc: `.dagi/plans/plan_20260905_150936/plan.md`.
