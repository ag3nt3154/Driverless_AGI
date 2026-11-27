---
title: 'GUI header open-folder button routes through /wd, with 5 recent folders'
description: 'Decision 2026-09-30: header folder button emits folder_chosen -> handle(''/wd <path>''); recents in .dagi/recent_folders.json; switch refused while agent runs; app.py at 520-line cap.'
tags: [pyside_gui, header.py, recent_folders, folder_chosen, /wd, _cmd_wd, open folder, test_pyside_app_stays_under_file_cap, MENU_STYLESHEET]
updated: 2026-09-30
---
## Decision (2026-09-30)
- **Placement:** left of the PySide conversation header, beside the left-sidebar toggle
  (`📁 <folder> ▾`), VS Code / Zed title-bar style. It is always visible and also shows the
  current folder. The centred title now shows only the model.
  - Rejected: right-sidebar `cwd` row (hidden when the sidebar is collapsed), a left-rail
    icon (doesn't show which folder is open), the file-tree header (too buried).
- **One code path:** the header never switches directories itself. It emits
  `folder_chosen(str)`, and `app.py` calls `SlashCommandHandler.handle(f"/wd {p}")`. The
  button and typed `/wd` share the same checks and side effects.
- **Guard:** `/wd <path>` is refused while the worker is alive ("press ESC to pause first"),
  mirroring `/clear`. Bare `/wd` (show) still works while it runs.
- **Recents store:** `DAGI_ROOT/.dagi/recent_folders.json` (git-ignored). Rejected QSettings,
  because it writes to the Windows registry.
  - Newest first, deduplicated by `os.path.normcase`, capped at 5.
  - Pushed only after `resolve_model_config` and `load_maps` succeed, and at startup.
  - A failed write only logs a warning, so it never breaks a switch.
  - Missing folders are kept and greyed out (disabled) in the menu, not dropped.
- GUI only: the Textual TUI is unchanged.

## Gotchas
- `pyside_gui/app.py` has a 520-line cap enforced by
  `test_bridge.py::test_pyside_app_stays_under_file_cap`, and it is **at 520** now. New
  wiring must shed lines or live in a helper module; don't bump the cap silently.
- `pyside_gui/tests/conftest.py` has an autouse fixture that points
  `recent_folders._STORE` at a temp path. Keep it, so tests never write the real recents.
- The shared `MENU_STYLESHEET` sets `QMenu { color: ... }` with no
  `QMenu::item:disabled` rule, so disabled actions look enabled. The folder menu adds
  `QMenu::item:disabled { color: @fg_tertiary; }` locally.
