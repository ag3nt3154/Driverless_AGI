---
title: 'DAGI: Formal Session Semantics + Typed Event Log'
description: 'Todo: add Turn/Step lifecycle events to DAGI AgentLoop, then a typed append-only SessionEventLog with surface projection for replay, crash recovery, compaction'
tags: [dagi, SessionEventLog, typed event log, TurnStart, StepStart, surface projection, SessionTracker, compaction, dsh report]
updated: 2026-08-16
---
Related: [[dsh-typed-event-log]], [dsh-report-summary](../notes/dsh-report-summary.md), [[todo_014]], [[todo_017]]

# DAGI: Formal Session Semantics + Typed Event Log

> Priority: **high** — foundational for compaction, forking, and observability.
> Source: DSH report §3, §4, §13.1, §13.2 (2026-08-15).

## Problem

`AgentLoop.run()` is a flat `while True` loop with no formal lifecycle
hierarchy. `iteration` and `_continuation_count` are local counters not
surfaced as typed events. `_messages` is mutable — compaction replaces entries
in-place, crashes lose all state, and replay is impossible.

The 2026-08-08 compaction-split bug (assistant+tool_calls group severed by
safe-cut) was fixed with ad-hoc logic. Formal step boundaries would have
prevented it structurally.

## Deliverables

### Phase 1: Lifecycle events (no behavior change)

- [ ] Define `SessionEvent` base dataclass and discriminated subtypes:
  `TurnStart`, `TurnEnd`, `StepStart`, `StepEnd`, `RequestHeader`,
  `AssistantMessage`, `ToolCall`, `ToolResult`.
- [ ] Emit events at natural boundaries in the `while True` body:
  - `TurnStart` at entry to `run(task)`.
  - `StepStart` at top of iteration.
  - `RequestHeader` after building `_create_kwargs` (log system-hash,
    tools-hash, history-generation).
  - `AssistantMessage` after response.
  - `ToolCall`/`ToolResult` in `_bookkeep_tool_call`.
  - `StepEnd` after all tool results appended.
  - `TurnEnd` on sentinel match, budget exhaustion, or error.
- [ ] Extend `SessionTracker` to accept and persist events (JSONL).
- [ ] Add `turn_id` and `step_id` fields to `ToolCallRecord`.

### Phase 2: Event log + surface projection

- [ ] Create `SessionEventLog` class:
  - `append(event) → seq_id`
  - `surface() → list[SurfaceEntry]`
  - `raw_iter() → Iterator[SessionEvent]`
  - `compact(span, replacement) → seq_id`
- [ ] Derive `_messages` from `surface()` at request-build time.
- [ ] During migration: keep `_messages` as source of truth, emit events
  as a parallel shadow log. Once stable, invert the dependency.

### Phase 3: Compaction integration

- [ ] Compaction appends `CompactionSummary` surface-replacement event
  instead of mutating `_messages` in-place.
- [ ] Safe-cut logic replaced by structural step boundaries.
- [ ] Original events preserved in raw log.

## Acceptance Criteria

- All existing tests pass without behavior change.
- Session JSONL contains typed events with sequence numbers.
- `_messages` and `surface()` produce identical provider requests.
- Compaction events in raw log allow full reconstruction of pre-compaction
  state.

## Dependencies

- None (foundational — other TODOs depend on this).

## Estimated Effort

Phase 1: small (additive, no refactor). Phase 2: medium (new class, dual
pathway). Phase 3: medium (compaction rewrite).
