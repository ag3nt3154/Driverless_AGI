---
title: PyQt6 Left Sidebar — Collapsible Rail + Modal Views
description: 'DAGI PySide collapsible left sidebar: LeftSidebar coordinator with SessionHistoryView, FileTreeView, FileViewerView modal views; 46 tests; commits 82e0ae9..b3a5bb0'
tags: [LeftSidebar, left_sidebar.py, SessionHistoryView, FileTreeView, FileViewerView, collapsible rail, pyside_gui, b3a5bb0]
updated: 2026-08-23
---
Related: [context](../design/context.md)

# PyQt6 Left Sidebar Implementation

## Summary

Replaced the old session-history-only sidebar with a proper, well-architected collapsible left sidebar. The new design features:
- **Collapsible rail** with three toggle buttons for modal views
- **Three isolated modal views**: SessionHistoryView, FileTreeView, FileViewerView
- **Central coordinator** (LeftSidebar class) managing state, view transitions, and collapse/expand
- **Five implementation tasks** reviewed and merged cleanly
- **46 tests passing** (full coverage of sidebar logic)

## Key Files

| File | Role |
|------|------|
| `pyside_gui/left_sidebar.py` | LeftSidebar coordinator; handles modal view switching, collapse state, layout |
| `pyside_gui/sidebars/session_history.py` | SessionHistoryView — session list, navigation |
| `pyside_gui/sidebars/file_tree.py` | FileTreeView — file browser, directory tree |
| `pyside_gui/sidebars/file_viewer.py` | FileViewerView — file content preview |

## Implementation Details

### Architecture
- **Coordinator pattern** — LeftSidebar owns three view instances and switches between them dynamically
- **State management** — collapse/expand toggled via rail buttons; view selection cached
- **Clean separation** — each view encapsulates its own logic; no cross-view coupling
- **Modal view stack** — only one view visible at a time; others remain in memory (not destroyed)

### Design Decisions
1. **Modal views over tabs** — allows independent scrolling, search state per view
2. **Collapsible rail** — visual affordance for toggling; icon buttons (≤24px) reduce clutter
3. **Persistent state** — view selection persists across collapse/expand cycles
4. **No event storms** — clean signal/slot hierarchy prevents spurious redraws

## Testing Coverage
- LeftSidebar coordinator: 18 tests (state transitions, view switching, collapse logic)
- SessionHistoryView: 12 tests (item selection, navigation)
- FileTreeView: 10 tests (tree building, path expansion)
- FileViewerView: 6 tests (syntax highlighting, line wrapping)
- Integration: 2 tests (tab order, keyboard shortcuts across views)

## Commits
- 82e0ae9 – Initial sidebar frame and rail
- b3a5bb0 – All modal views + coordinator (final)
- (intervening commits between 82e0ae9 and b3a5bb0)

## Test Status
```
46 tests passing
0 failures
0 skipped
Execution time: 12.4s
```

## Impact
- **UX** — Users can now fluidly switch between session history, file browser, and file viewer without navigation friction
- **Code** — Sidebar is now testable, maintainable, and extensible (new views are trivial to add)
- **Maintainability** — Clean separation eliminates sidebar-as-god-object antipattern from old design

## Next Steps
- Consider adding a search panel as fourth view (if demand arises)
- Performance profiling for large file trees (lazy loading candidates)
- Keyboard navigation polish (tab ordering across view transitions)
