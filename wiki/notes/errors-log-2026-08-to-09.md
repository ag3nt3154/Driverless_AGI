---
title: 'DAGI errors log, Aug–Sep 2026 (moved from AGENTS.md)'
description: 'Ten DAGI errors and fixes: context-overflow C1–C6, GUI history duplication, pytest-qt entry point name, END_OF_RESPONSE sentinel, stale ask_user sink, RAM watchdog, toasts'
tags: [dagi errors, '-p no:pytest-qt', '<<END_OF_RESPONSE>>', _ask_is_live, context overflow, RAM watchdog, next_turn, write_handoff, pyside_gui]
updated: 2026-09-27
---
# DAGI errors log (Aug–Sep 2026)

Moved verbatim from `Driverless_AGI/AGENTS.md` when it was slimmed on 2026-09-27. Details for
several items are in `workflows.md`, `gui-context-duplication-2026-09-18.md` and
`production-review-2026-09-15.md` in this folder.

- **2026-09-19** — Context overflow audit C1–C6 all fixed: pre-request budget guard, bounded
  cache-error output, GUI compact `next_turn()` typo, handoff usage recording, step-zero
  exclusion, per-step tail sizing.
- **2026-09-18** — GUI continuation duplicated the entire history → fixed in `ce37e29a`; seed
  only when `_session_log is None`.
- **2026-09-05** — pytest-qt's entry point name is `pytest-qt`, not `qt`: disable it with
  `-p no:pytest-qt` (see `knowledge/python-testing/pytest-qt-windows-workarounds.md`).
- **2026-09-05** — 4 PySide GUI bugs (sidebar background, emote timing, thinking duplication,
  status lines) → all fixed.
- **2026-09-05** — 7 deliver-workflow integration failures (stale tool names, dynamic plan
  read, etc.) → all fixed.
- **2026-09-05** — Plan mode removed → `/plan` skill with file-based plans; `AgentConfig` plan
  fields removed.
- **2026-08-30** — Typed turn termination left `main_system.md` requiring
  `<<END_OF_RESPONSE>>` → `write_handoff` is now the sole final action.
- **2026-08-29** — Toast notifications fail in restricted sandboxes → verify outside the sandbox.
- **2026-08-26** — RAM-watchdog errors on every long test (≥70% RAM) → use
  `--noconftest -p no:pytest-qt` for isolated runs.
- **2026-08-26** — A stale `ask_user` sink swallowed the next message in TUI and PySide → fixed
  with `_ask_is_live` + `finally` retirement.
