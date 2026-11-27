---
title: 'Decision: persist history revisions via one atomic save hook, not revision events'
description: 'Chosen 2026-10-03: single SessionLog save hook (temp file + os.replace) for loop and frontends; replayable history/revision event (format v4) deferred until an events restore exists.'
tags: [revise_last_step, events.jsonl, write_session, on_append, session format, history/revision, persistence]
updated: 2026-10-03
---
**Decision (2026-10-03, Admiral):** when revision persistence is fixed, use one save hook on
`SessionLog` installed by `AgentLoop` that writes a temp file and `os.replace`s it; remove the
non-atomic `write_session` rewrites in `tui/commands.py` and `pyside_gui/commands.py`.
Status: tracked in repo TODO.md, not yet implemented.

**Rejected:** a durable `history/revision` event with `removed_seqs`, an `active_events`
projection, and a v3→v4 format bump (a drafted plan, deleted unimplemented).
- Nothing in production reads `*.events.jsonl` back (`/hist` restores tracker `raw_messages`),
  so replay parity guarded a path that doesn't exist.
- Audit of discarded responses already lives in the tracker log (`record_assistant`).
- The header is written only for a new file, so a v3 file appended to by a v4 runtime would
  keep a v3 header; seeding doesn't check event types, so an old reader would silently
  resurrect revised events.

Revisit the event design only alongside an events-log restore feature.
