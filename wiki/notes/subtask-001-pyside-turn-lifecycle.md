---
title: PySide Turn Lifecycle Idle-State Diagnosis
description: 'PySide GUI turn timer ran while process status stayed idle: untimed _generate_session_slug runs before LifecyclePublisher.api_attempt_started; remediation plan'
tags: [_generate_session_slug, LifecyclePublisher, api_attempt_started, turn timer, process state idle, pyside_gui, session slug timeout]
updated: 2026-08-23
---
Related: [context](../design/context.md)

# PySide Turn Lifecycle Idle-State Diagnosis

## Observed failure

On 2026-08-23, the PySide GUI showed a running turn timer while its sidebar process status
remained `idle` after the user submitted `merge back to main`. The prior session log had already
recorded `turn/end: completed`, so the merge itself was not executing.

## Root cause

The GUI timer starts at UI dispatch, but process state does not transition until
`LifecyclePublisher.api_attempt_started()`. For a fresh session, the provider-backed
`_generate_session_slug()` call occurs before that lifecycle transition and has no timeout. A
blocking slug-generation call therefore presents as an idle process while the timer continues,
and can leave a stale running UI after the logical turn has already ended.

## Required remediation

- Make visible UI run state derive from one lifecycle/turn owner.
- Emit an explicit preflight state before fresh-session slug generation.
- Enforce a short timeout on `_generate_session_slug()`.
- Add integration coverage for timer ownership versus process-state transitions, including a
  blocked preflight call and a completed turn.
