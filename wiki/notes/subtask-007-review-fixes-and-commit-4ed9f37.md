---
title: Plan-Mode Removal + Review Fixes Committed as 4ed9f37
description: Four review fixes (tautological tests, ghost plan on deleted file, uuid plan dirs, /clear sentinel) plus plan-mode removal refactor and GUI plan tab committed as 4ed9f37
tags: [4ed9f37, plan mode removal, _handle_all_tasks_resolved, active-plan.json, create_plan, ghost plan, test_active_plan.py, dagi/gui-plan-sidebar-tab]
updated: 2026-09-05
---
Related: [context](../design/context.md), [[subtask_002_pyside-left-sidebar]], [[subtask_006_gui-plan-left-sidebar-tab]]

# Plan-Mode Removal + Review Fixes → Commit `4ed9f37`

## Summary

Closed out the delivery opened in [[subtask_006_gui-plan-left-sidebar-tab]].
The Admiral's external review of the whole uncommitted changeset produced four
findings; all four were fixed and verified. The Admiral then approved a
**single combined commit** (option 1 — not the selective staging originally
planned), sweeping the pre-existing in-flight **plan-mode-removal refactor**
(Phase A) and the GUI plan-tab work (Phase B) into one commit:

`4ed9f37` on `dagi/gui-plan-sidebar-tab` — 48 files, +788/−925, base HEAD
`aa70dd6`. Working tree clean afterwards. **No merge/push performed.**

## What the Commit Contains

- **Phase A (pre-existing refactor):** system-level plan mode removed —
  `AgentConfig` `plan_*` fields dropped (replaced by `autonomous` bool),
  `SideEffect.ENTER_PLAN_MODE`/`EXIT_PLAN_MODE` gone, `tools/plan_mode/`
  deleted, `agent/_plan_mode.py` gutted, new `agent/_reload.py` and
  `tools/create_plan/` (`plan_{ts}_{uuid8}/plan.md` scaffold), active-plan
  sidecar at `.dagi/session-state/<thread_id>/active-plan.json`.
- **Phase B (GUI, detailed in [[subtask_006_gui-plan-left-sidebar-tab]]):**
  `PlanView` as the 4th left-sidebar rail; right-sidebar PLAN section removed;
  `_poll_plan` and `/clear` route through `LeftSidebar.update_plan`.

## The Four Review Findings & Fixes

1. **Tautological tests** (`tests/test_active_plan.py`, `TestAllTasksResolved`)
   — two tests exercised zero real code (MagicMock self-call + inline string
   assertion). **Fix:** rewritten against the real
   `AgentLoop._handle_all_tasks_resolved` on a
   `SimpleNamespace(config=AgentConfig(project_path, thread_id,
   active_plan_file))` stand-in; assert plan path in result, "remains
   associated", `set_active_plan(null)` guidance, and config unchanged
   (handler reads, never clears).
2. **Ghost plan on deleted file** (`pyside_gui/app.py:497`) — `OSError` from a
   deleted plan file silently returned, leaving the stale snapshot displayed
   forever. **Fix:** the except branch now clears the left sidebar when
   `Path(path).exists()` is false; transient read errors keep the snapshot and
   retry next poll. Test renamed/re-purposed:
   `test_poll_plan_missing_plan_file_clears_left_sidebar` asserts
   `update_plan([])`. Net cost: app.py 542 → 545 lines.
3. **1-second plan-dir collision** (`tools/create_plan/_create_plan.py:51`) —
   dir name had second resolution; two `create_plan` calls in the same second
   silently overwrote (`mkdir(exist_ok=True)` + `write_text`). **Fix:** dir
   name is now `plan_{ts}_{uuid.uuid4().hex[:8]}`; verified two same-second
   calls produced distinct dirs.
4. **Vacuous `/clear` assertion** (`pyside_gui/tests/test_commands.py:47`) —
   `w.right_sidebar.update_plan.assert_not_called()` passed trivially because
   the MagicMock auto-vivified the attribute. **Fix:** the test now sets
   `w.right_sidebar.update_plan.side_effect = AssertionError(...)` before
   running `/clear`, so any right-sidebar call fails loudly.

## Verification

Bootstrap pytest run (`conda run -n dagi python -c "import pyside_gui;
import pytest; raise SystemExit(pytest.main([...]))"` with `--noconftest`):
**95 passed, 1 failed**. The sole failure is the pre-existing
`test_pyside_app_stays_under_file_cap` (app.py = 545 lines > 500 cap — open
debt; grew +3 net from the ghost-plan fix, trimmed from an initial +5 by
shortening the except-branch comment).

## Notes / Open Debt

- `wiki/log.md` append remains broken (non-UTF-8 bytes — unreadable as text);
  deferred to an encoding-aware `memory-refresh` run.
- No merge or push of `dagi/gui-plan-sidebar-tab` yet; branch holds the
  combined commit awaiting the Admiral's merge decision.
- app.py file-cap debt (545 > 500) still tracked; plan doc for the GUI work:
  `.dagi/plans/plan_20260905_150936/plan.md`.
