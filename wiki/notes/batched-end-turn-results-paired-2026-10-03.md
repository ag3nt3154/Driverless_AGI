---
title: 'Batched END_TURN results: every tool call gets a result'
description: 'Two write_handoff calls in one response kept only the last result (single deferred slot); dispatch now bookkeeps every call in call order and defers only termination'
tags: [write_handoff, END_TURN, dispatch_tool_calls, tool-call-pairing, agent/_tool_dispatch.py, on_handoff, transcript-invariant, tool_result]
updated: 2026-10-03
---
Related: [subtask-003-tool-call-json-pairing](../notes/subtask-003-tool-call-json-pairing.md),
[code-review-2026-10-02](../notes/code-review-2026-10-02.md)

# Batched END_TURN results: every tool call gets a result

## Symptom

A model response requesting `write_handoff` twice ran both calls but recorded only one
result. Reproduced with the real loop:

```text
run() returned: 'second'
api calls: 1
  asst   tool_calls=['tc1', 'tc2']
  tool   id=tc2 content='second'
--- pairing ---
calls  : ['tc1', 'tc2']
results: ['tc2']
UNPAIRED: ['tc1']
```

The user saw `"second"` and the turn looked complete, but the transcript held an assistant
`tool_calls` message with an unanswered call — a strict provider can reject the next
request, and a replayed session reads `tc1` as unfinished work.

## Cause

`agent/_tool_dispatch.py::dispatch_tool_calls` deferred the END_TURN call in a single slot
(`deferred_end_turn = (tc, result, description)`), so a second END_TURN overwrote the first.
The deferral itself was deliberate and correct — `dbf0caaa` introduced it so the rest of the
batch is never orphaned (TODO.md review item R9) — only its storage was wrong.

## Fix

`0f93469c` (2026-10-03): every call of the batch is bookkept at its own position via
`bookkeep_tool_call`, END_TURN ones included; only the turn's *termination* is deferred
(`finalize_turn` → `_process.idle()` → the single `on_done`). `handle_end_turn` lost its
bookkeeping and now takes the winning output directly.

## Decision (2026-10-03, approved by the Admiral)

Two options were put to the user; the second was chosen:

1. *Minimal* — keep deferring the bookkeeping, just collect all deferred END_TURN calls in a
   list. Rejected: leaves two neighbours of the same invariant broken.
2. *Chosen* — bookkeep in call order, defer only termination. Also fixes (a) a handoff result
   filed **after** a sibling tool's result, and (b) `reload_skills` + handoff producing
   `asst → tool → user(reload notice) → tool`, i.e. a user message wedged between the
   assistant `tool_calls` message and a tool result — the same class of protocol break the
   bug report warns about.

## Reusable knowledge

- Transcript invariant: every call in one assistant message gets exactly one tool result
  with the matching `tool_call_id`, in the model's requested order, before any deferred
  user/system injection. Pairing alone is not enough — order and adjacency matter too.
- When a UI suppresses a tool's own render in favour of a terminal callback,
  `callbacks.on_handoff()` must fire **before** that tool's `bookkeep_tool_call`
  (`tui/callbacks.py`, `pyside_gui/bridge.py` hide the `write_handoff` `on_tool_end` while
  their `handoff_pending` flag is set; both reset it in `on_done`). Bookkeeping earlier in the
  batch would otherwise render the answer twice.
- Deterministic answer: the **last** END_TURN output wins; `run()` returns it unchanged.
- Only one `finalize_turn`, one `on_handoff`, one `on_done` and one trailing `idle` per turn,
  regardless of how many handoffs the model asked for.
- The minimal fix (option 1) would have shipped the reported symptom fixed and the
  `reload + handoff` case still broken — reproducing all batch shapes (handoff first, last,
  interleaved, mixed with ordinary tools) is what surfaced that.
- Correction of an in-session claim: the TUI's `handoff_pending` *is* reset (`tui/callbacks.py`
  `on_done`, `nonlocal handoff_pending`), so no lingering-flag defect exists there.

## Verification

- `tests/test_agent_loop.py::TestBatchedHandoffPairing` (5 behaviour tests + 1 guard) and
  `TestDispatchToolCallsExtraction::test_deferred_user_notice_never_separates_a_call_from_its_result`.
  Mutation check against HEAD's implementation: exactly the 5 behaviour tests fail.
- `tests/`: 1457 passed, 2 skipped, 1 failed (pre-existing markitdown `[docx]` extra missing).
  `pyside_gui/tests`: 255 passed. Focused slice after commit: 329 passed.
- Still over the size cap: `dispatch_tool_calls` is 116 lines / ~17 decision points (waived
  for this bounded fix) — tracked in `todo/dagi-refactor-dispatch-tool-calls-size-cap.md`.

## Independent follow-up review (2026-10-03)

68 focused tests and a disk-save/restore/fresh-loop continuation probe passed. No blocking
scoped defect found. The committed next-turn regression uses the same live loop, so add
automated disk restore coverage. See [r2-fix-and-session-review-2026-10-03](../notes/r2-fix-and-session-review-2026-10-03.md).

## Restore coverage (commit 3859b984, 2026-10-03)
`TestRestoredContinuation` saves a batched-handoff session with a real `SessionTracker`,
restores it into a fresh loop via `/hist` (`load_raw_messages` -> `initial_messages`) and via
the events log, and asserts every call/result pair (plus image-after-results order) is sent
back. Mutation-checked. Facts learned: only `/hist` raw_messages restore is a shipped path;
`read_session` has no production caller; `SessionLog(seed=...)` does not enforce pairing.
