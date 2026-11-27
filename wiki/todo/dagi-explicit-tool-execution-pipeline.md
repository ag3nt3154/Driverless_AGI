---
title: 'DAGI: Explicit Tool Execution Pipeline'
description: 'Todo: refactor DAGI inline tool dispatch into ToolPipeline with record/policy/confine/execute/process/finalize stages; emit tool/call before execution for crash audit'
tags: [dagi, ToolPipeline, tool dispatch, _bookkeep_tool_call, filter_tool_output, _escape_sentinels, policy gate, dsh report]
updated: 2026-08-16
---
Related: [[dsh-tool-pipeline]], [dsh-report-summary](../notes/dsh-report-summary.md), [[todo_016]]

# DAGI: Explicit Tool Execution Pipeline

> Priority: **high** — separates capability from policy; enables pre-execute
> audit and crash-safe tool recording.
> Source: DSH report §5, §13.3 (2026-08-15).

## Problem

Tool dispatch in `AgentLoop.run()` is a linear inline sequence: parse →
lookup → `run_impl()` → `filter_tool_output()` → `_escape_sentinels()` →
append to `_messages` → record in `SessionTracker`. There is no durable
record before execution (crash loses the attempt), no pre-execute policy gate,
and no separation between truncation and normalization.

## Deliverables

- [ ] Create `ToolPipeline` class with six named stages:

  ```
  1. Record     → emit tool/call event (before execution)
  2. Policy     → check allowlists, validate args, project guards
  3. Confine    → sandbox selection (no-op initially; hook point)
  4. Execute    → tool.run_impl(...)
  5. Process    → filter_tool_output + _escape_sentinels + normalize
  6. Finalize   → emit tool/result event, update _messages
  ```

- [ ] Move existing inline dispatch code into `ToolPipeline` methods.
- [ ] `AgentLoop` calls `pipeline.dispatch(tool_call)` instead of inline code.
- [ ] Each stage is a method (or accepts a hook callable) for future
  extensibility (approval gates, sandbox, metrics).
- [ ] `tool/call` event emitted *before* execution so crashes are auditable.

## Acceptance Criteria

- All existing tests pass without behavior change.
- Tool dispatch goes through `ToolPipeline` instead of inline loop code.
- A crashed tool call has a `tool/call` event in the session log with no
  matching `tool/result`.
- `_bookkeep_tool_call` refactored into pipeline stages.

## Dependencies

- Benefits from [[todo_016]] (event log) but can be implemented independently
  by emitting to `SessionTracker` directly.

## Estimated Effort

Small-medium — code reorganization, no new behavior.
