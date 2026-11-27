---
title: 'Garbled recovery deleted the prompt, crashed on an open turn, and miscounted the streak'
description: 'Fix 30c91bf5: recovery revises with keep_turn=True, stays in the open turn, tool steps reset the streak, summarize_all replaces only nodes up to the worker cut.'
tags: [garbled loop recovery, revise_last_step, keep_turn, InvariantError, summarize_all, _selected_source_nodes, _empty_content_streak, agent/loop.py, _compaction.py]
updated: 2026-10-03
---
```
agent.session_log.InvariantError: turn 1 is already open
```

## Cause
Garbled recovery (3 empty no-tool replies, `agent/loop.py`) had four linked faults:
1. `revise_last_step()` widens to the whole turn wrapper when the step is the turn's first,
   so empties at step 1 deleted the wiki context and the human prompt.
2. With a completed step before the streak the turn stayed open after revision, and
   recovery appended a second `turn/start` → the InvariantError above.
3. Only no-tool replies with text reset `_empty_content_streak`; tool steps did not, so
   "empty, tool, empty, empty" triggered and "revise last 3" removed the real tool step.
4. `compact(summarize_all=True)` replaced *all* surface nodes while the worker only sees
   events up to `step_end_seq` (last completed step). From turn 2 on, the open turn's
   prompt was replaced unsummarised. Turn 1 hid it: no completed step → compaction no-op.

## Fix
- `SessionLog.revise_last_step(*, keep_turn=False)`; recovery passes `keep_turn=True`.
- Recovery opens no new turn and does not reset `iteration`: `(turn, step)` pairs are
  lookup keys in `context_spec.py`/`_compaction.py` and must never repeat (gaps are fine).
- Tool-call path resets `_empty_content_streak`.
- `_selected_source_nodes(..., step_end_seq)` uses `takewhile(seq <= step_end_seq)` —
  not a filter: the single summary node sits at index 0 with a later seq. Surface shape is
  always `[optional summary] + increasing seqs`, so an empty prefix means no step finished
  since the last summary, and skipping is correct.

## Lesson
Mocking `compact` in loop tests hid fault 4; keep one test with real compaction and only
`agent._compaction._run_compact_worker` patched, run in turn ≥ 2.
