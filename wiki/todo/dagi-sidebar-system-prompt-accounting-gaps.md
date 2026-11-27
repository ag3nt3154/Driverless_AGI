---
title: 'Sidebar system-prompt token accounting has three gaps'
description: 'tui/utils.py _system_breakdown reads a nonexistent dagi_root/soul.md, ignores a project main_system.md override, and renders deduped rows as 0 (ambiguous with absent).'
tags: [_system_breakdown, tui/utils.py, soul.md, main_system.md, right_sidebar, token-accounting, sidebar]
updated: 2026-10-02
---
Open · found 2026-10-02 · prerequisite analysis in
`duplicate-agents-md-injection-fixed-2026-10-02.md` (commit `039ce94` fixed only the
double-count; these three were left alone as declared non-goals).

1. **Dead soul path.** `tui/utils.py` reads `dagi_root / "soul.md"`, which does not exist — the
   real file is `.dagi/prompts/soul.md` (`agent/prompts.py:32`). `_toks` returns 0 silently, so
   the "System prompt" row under-reports by the whole soul (826 bytes ≈ 206 tokens) on every run.
   Live probe on the repo: `sys-prompt: 1293` with soul contributing 0.
2. **Project override ignored.** It always reads
   `dagi_root/.dagi/prompts/main/main_system.md`, while `load_main_system_prompt`
   (`agent/prompts.py:21-23`) prefers `<project>/.dagi/prompts/main_system.md`. Any project with
   its own override gets a wrong row.
3. **`0` is ambiguous.** A deduped `proj/ag` row now reads `0`, indistinguishable from "no project
   AGENTS.md exists". The user chose `0` over `None`/`~` to avoid touching either frontend, so
   this is accepted, not a defect — but a future debugger will misread it. A label/tooltip would
   resolve it.

Also untested: dedup by resolved path means a symlinked or junctioned AGENTS.md collapses to one
section labelled `AGENTS.md (dagi)` — correct under "same file", but no test covers it.

Fix shape to consider: derive these rows from the same `prompt_sections()` source list so the
sidebar can never disagree with what the model actually receives, rather than recomputing paths
independently. Note `tui/utils.py` imports only `pathlib` today, so this adds a cross-layer
import from the TUI to `agent/`.
