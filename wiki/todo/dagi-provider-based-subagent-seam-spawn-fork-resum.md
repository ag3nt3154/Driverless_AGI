---
title: 'DAGI: Provider-Based Subagent Seam (Spawn/Fork/Resume)'
description: 'Todo: evolve DAGI subagent_api into SubagentProvider protocol with spawn/fork/resume; wrap SubprocessProvider, add fork from parent surface, future Codex/Claude Code/ACP'
tags: [dagi, SubagentProvider, subagent_api.py, fork, resume_subagent_by_pid, SubprocessProvider, acp, subagents]
updated: 2026-08-16
---
Related: [dsh-report-summary](../notes/dsh-report-summary.md), [subagent-architecture-comparison](../notes/subagent-architecture-comparison.md), [[todo_016]], [[todo_018]]

# DAGI: Provider-Based Subagent Seam (Spawn/Fork/Resume)

> Priority: **medium** — adds fork semantics and enables external providers.
> Source: DSH report §8, §11.5, §13.5 (2026-08-15).

## Problem

DAGI's `subagent_api.py` supports `run_subagent()` (fresh spawn) and
`resume_subagent_by_pid()` (reconnect to running process), both via
subprocess. There is no:

- **Fork** — child that inherits parent conversation surface (cache-warm).
- **Provider abstraction** — switching from subprocess to in-process or
  external (Codex, Claude Code, ACP) requires rewriting the API.
- **Persistent children** — resumed children don't maintain their own
  append-only context across follow-up work.

## Deliverables

### Phase 1: Provider protocol

- [ ] Define `SubagentProvider` protocol:
  ```python
  class SubagentProvider(Protocol):
      def spawn(self, task, config) -> SubagentResult: ...
      def fork(self, parent_surface, task, config) -> SubagentResult: ...
      def resume(self, child_id, follow_up) -> SubagentResult: ...
  ```
- [ ] Wrap existing `_subagent_runner` as `SubprocessProvider`.
- [ ] `subagent_api.run_subagent()` delegates to provider.

### Phase 2: Fork semantics

- [ ] At `turn/end` (requires [[todo_016]]), snapshot `_messages` through
  last complete assistant+tool group.
- [ ] `fork()` creates a child process with snapshot as initial messages
  plus trailing task message.
- [ ] Fork is one-shot by default (no continuation).
- [ ] Under same provider/model/tools, forked prefix may be cache-warm.

### Phase 3: External providers (future)

- [ ] `CodexProvider` — submit to Codex app-server.
- [ ] `ClaudeCodeProvider` — spawn via Agent SDK.
- [ ] `ACPProvider` — remote ACP agents.
- [ ] Provider selection configurable in `subagent_config.yaml`.

## Acceptance Criteria

- `SubagentProvider` protocol exists; `SubprocessProvider` satisfies it.
- `fork()` creates a child with inherited parent context.
- Existing `run_subagent()` and `resume_subagent_by_pid()` work unchanged.
- Model-facing tool interface unchanged ("subagents as tools").

## Dependencies

- Phase 2 requires [[todo_016]] (formal turn boundaries for safe forking).
- Phase 1 is independent.

## Estimated Effort

Phase 1: small. Phase 2: medium. Phase 3: future (per provider).
