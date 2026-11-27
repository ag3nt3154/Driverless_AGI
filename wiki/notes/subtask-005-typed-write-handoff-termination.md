---
title: Typed write_handoff Turn Termination
description: Stale main_system.md still required <<END_OF_RESPONSE>> sentinel after typed write_handoff refactor, causing extra continue cycle; prompt now makes write_handoff sole final action
tags: [write_handoff, <<END_OF_RESPONSE>>, END_OF_RESPONSE, main_system.md, No exit flag, turn termination, ToolResult]
updated: 2026-08-30
---
Related: [context](../design/context.md), [subtask-003-tool-call-json-pairing](subtask-003-tool-call-json-pairing.md)

# Typed write_handoff Turn Termination

## Failure

The typed `ToolResult` / `write_handoff` refactor updated the agent loop and its
corrective continuation prompt, but `.dagi/prompts/main/main_system.md` still required
the legacy `<<END_OF_RESPONSE>>` sentinel. Models followed that higher-priority stale
instruction, so an otherwise complete text-only reply produced one unnecessary
`No exit flag — continue prompt injected` cycle before the recovery prompt directed the
model to call `write_handoff`.

## Root cause

Turn ownership had moved from assistant-text sentinel parsing to the typed
`write_handoff` tool, but the root system prompt was not migrated with the loop. The
runtime contract and prompt contract therefore disagreed about the sole terminal action.

## Resolution

The main system prompt now makes `write_handoff` the sole final action for root turns.
It no longer instructs models to emit `<<END_OF_RESPONSE>>`. This aligns root completion
with child completion and the typed tool-result lifecycle described by
[subtask-003-tool-call-json-pairing](subtask-003-tool-call-json-pairing.md).

## Regression coverage

A prompt-resolution regression test asserts both sides of the contract:

- the resolved root prompt requires `write_handoff`; and
- the resolved root prompt contains no `END_OF_RESPONSE` sentinel.

Older wiki pages that describe sentinel-based root termination are stale relative to
the current code. The authoritative behavior is typed completion through
`write_handoff`; bare assistant text triggers only the corrective continuation path.
