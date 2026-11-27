---
title: 'DAGI: Capability Seams at Unstable Boundaries'
description: 'Todo: define typing.Protocol seams (SubagentProvider, ShellExecutor, FileSystem, SessionStore) injected into AgentLoop so DAGI boundaries can vary and be mocked'
tags: [dagi, typing.Protocol, SubagentProvider, ShellExecutor, SessionStore, dependency injection, AgentLoop, dsh report]
updated: 2026-08-16
---
Related: [dsh-report-summary](../notes/dsh-report-summary.md), [[todo_020]], [subagent-architecture-comparison](../notes/subagent-architecture-comparison.md)

# DAGI: Capability Seams at Unstable Boundaries

> Priority: **medium** — reduces coupling at boundaries that are likely to
> change; not urgent while DAGI has a single deployment target.
> Source: DSH report §11.3, §13.5 (2026-08-15).

## Problem

DAGI's agent loop directly imports and calls concrete implementations for
shell execution (`subprocess`), filesystem access (`pathlib`), subagent
spawning (`_subagent_runner`), and persistence (`SessionTracker`). This
works well for a single-operator system but makes it harder to:

- Swap subagent transport (subprocess → in-process → remote).
- Add sandboxing without touching every tool.
- Switch persistence backends (JSONL → SQLite → cloud).
- Test the loop with mock implementations.

## Deliverables

- [ ] Define `Protocol` classes (Python `typing.Protocol`) for:
  - `SubagentProvider` — spawn, fork, resume.
  - `ShellExecutor` — run command, capture output.
  - `FileSystem` — read, write, exists, glob (for tool isolation).
  - `SessionStore` — append event, read surface, persist.
- [ ] Current concrete implementations satisfy the protocols without changes.
- [ ] `AgentLoop.__init__` accepts optional protocol instances; defaults to
  current implementations.

## Acceptance Criteria

- All existing tests pass.
- `AgentLoop` can be instantiated with mock providers for testing.
- No behavior change in production.

## Non-goals

- The agent loop itself should remain cohesive — no loop-as-plugin pattern
  unless a concrete second loop implementation is needed.
- No Cordis-style DI framework.

## Dependencies

- Benefits from [[todo_020]] (subagent provider seam) but each seam can be
  introduced independently.

## Estimated Effort

Medium — interface definition + constructor injection. No refactor of
internals.
