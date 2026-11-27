---
title: Project TODOs
description: 'DAGI TODO list: open items (no provider request timeout, stale pyside app.py 500-line cap test), ideas (parallel subagents, cost dashboard), dated log of completed tasks'
tags: [project todos, request_timeout, openai.OpenAI timeout, test_pyside_app_stays_under_file_cap, pyside_gui/app.py, spawn_parallel_subagents, completed tasks]
updated: 2026-09-27
---
# Project TODOs

Interim home for open and completed project tasks. Relocated from TODO.md 2026-09-05.
No roadmap redesign; preserving existing status vocabulary and organization.

> Last updated: 2026-09-12

## Open

- **Provider call has no timeout — worker can block for ~30 min** · `open` · found `2026-08-26` —
  `AgentLoop` builds `openai.OpenAI(api_key=…, base_url=…)` with no `timeout`, so a stalled
  provider response falls back to the SDK default (600s read, `max_retries=2`) before `run()`
  sees an error. Fix: config-backed `request_timeout` passed to the client.

- **`pyside_gui/app.py` file cap is stale** · `open` · found `2026-08-26` —
  `test_pyside_app_stays_under_file_cap` asserts ≤500 lines; the file has been 547+ on `main`
  since the left-sidebar work. Raise the cap or split the module.

## Completed (recent)

- **PySide thinking display inspired by dsh** · `done` · implemented `2026-09-12` —
  Streams show a three-line reasoning preview, then automatically render accumulated reasoning
  as Markdown when answer text arrives or the stream ends. Focused GUI regression run: 28 passed;
  one preexisting unrelated `test_bridge.py::test_expression_and_process_snapshots_emit_as_objects`
  failure remains because `AgentBridge.expression_changed` is absent. Details: [implementation
  and verification](../notes/pyside-thinking-display-2026-09-12.md).
- **Plan mode removed — replaced with `/plan` skill and file-based plans** · `done` · `2026-09-05`
- **Deliver workflow (Tasks 1–8)** · `done` · `2026-09-05`
- **String-Sentinel Protocol Refactor** · `done` · `2026-08-26`
- **TUI + GUI freeze — stale `ask_user` sink swallows the next message** · `done` · `2026-08-26`
- **VAD drift timer** · `done` · `2026-08-24`
- **PySide6 left sidebar dynamic resize + file viewer word-wrap** · `done` · `2026-08-24`
- **PySide GUI freeze after ask_user timeout** · `done` · `2026-08-23`
- **PySide6 left sidebar — collapsible rail + three modal views** · `done` · `2026-08-23`
- **Main/inherited `write_handoff` final-action restoration** · `done` · `2026-08-20`
- **Compact cache-prefix (Tasks 1–8)** · `done` · `2026-08-19`
- **Subagent-based context compaction (Tasks 1–7)** · `done` · `2026-08-18`
- **Session log tree — agent loop wiring (Tasks 1–5)** · `done` · `2026-08-17`
- **Session log tree + subagent context construction (Tasks 1–10)** · `done` · `2026-08-17`
- **Electron desktop GUI** · `done` · `2026-08-15` (archived)
- **`read_large_text` tool rebuilt** · `done` · `2026-08-15`
- **Dynamic context board + `update_task_status`** · `done` · `2026-08-10`
- **Subagent refactor (Tasks 1–10)** · `done` · `2026-08-04`
- **Session history — auto-named session files and `/hist` restore** · `done` · `2026-08-01`
- **Subagent handoff enforcement + parent-authored briefing/handoff_spec** · `done` · `2026-07-26`
- **Post-merge ponytail review cleanup** · `done` · `2026-07-26`
- **Restructured all 28 DAGI tools into subfolders; doc_converter service** · `done` · `2026-07-25`
- **Consolidated `.dagi/agents.md` behavioral guidelines into `AGENTS.md`** · `done` · `2026-07-24`
- **Double-click launcher (dagi_run.bat)** · `done` · `2026-07-24`
- **PDF + environment fixes (various)** · `done` · `2026-07-20` to `2026-07-22`
- **Added `environment.yml`** · `done` · `2026-07-21`
- **Telegram bot authorization** · `done` · `2026-07-18`
- **Hash-anchored read/edit/grep** · `reverted` · `2026-07-27`

## Shortcomings and ideas (moved from AGENTS.md User Insights, 2026-09-27)

- PySide6 QtCore DLL fails to load without full conda env activation (Windows DLL chain) —
  see `knowledge/python-testing/pytest-qt-windows-workarounds.md`.
- No parallel subagent dispatch despite the earlier `spawn_parallel_subagents` /
  `wait_subagents` plan.
- Idea: provider cost/usage dashboard in the sidebar.
- Idea: split `pyside_gui/app.py` under the 500-line cap (pairs with the open cap-test item).
- Dropped: "automated wiki health checks" and "wiki is new" — superseded by the central
  memory wiki; see `todo/redesign-memory-refresh.md` in `projects/black-grimoire/`.
- Environment note (2026-09-27): in the main checkout, `test_compact_subagent.py::
  TestRequestSnapshot` takes 15–95 s vs ~2 s in a clean worktree; the spawned compact
  subprocess is slowed by the main checkout's environment (`.dagi/` contents, agent
  worktrees). Not a code regression (A/B verified). Worth cleaning `.dagi/temp` and old worktrees.

[Notes](index.md) | [Project wiki](../index.md)
