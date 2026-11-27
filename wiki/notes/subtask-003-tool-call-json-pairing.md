---
title: Tool-Call JSON Parse Error Transcript Pairing
description: Malformed tool-call JSON args left assistant tool_calls unpaired, causing HTTP 400 on resume; _tool_dispatch now catches JSONDecodeError and synthesizes an error tool result
tags: [JSONDecodeError, tool_call_id, tool_calls pairing, HTTP 400, _tool_dispatch.py, invalid JSON arguments, bookkeep_tool_call, ask_user]
updated: 2026-08-29
---
Related: [context](../design/context.md), [[knowledge/llm-agents/dsh-tool-pipeline]], [[knowledge/llm-agents/dsh-typed-event-log]]

# Tool-Call JSON Parse Error Transcript Pairing

## Failure

A model emitted malformed JSON arguments for `ask_user`. DAGI appended the assistant
`tool_calls` message before parsing the arguments, then `json.loads` raised
`JSONDecodeError` before a matching tool result was appended. When the user selected
“try again,” the UI reconstructed `AgentLoop` from the captured messages; the provider
then returned HTTP 400 because the prior assistant tool call had no corresponding tool
message.

## Root cause

Tool-argument parsing lived outside the registry's exception-to-error-result boundary.
This violated the strict assistant/tool transcript-pairing invariant on parse errors:
once an assistant `tool_calls` message reaches the transcript, every call must acquire a
tool result with the same `tool_call_id`, regardless of whether execution starts.

## Resolution

`agent/_tool_dispatch.py` now catches `json.JSONDecodeError` for each tool call and
synthesizes:

```
Error: invalid JSON arguments for tool '<name>': <details>
```

The dispatcher sends this result through normal `bookkeep_tool_call` and lifecycle
completion, then continues processing later calls. The tool is never executed when its
arguments are invalid.

This makes argument decoding part of the pipeline's normalized error-result path, aligned
with [[knowledge/llm-agents/dsh-tool-pipeline]]'s durability/finalization model. It also
preserves the [[knowledge/llm-agents/dsh-typed-event-log]] projection invariant used for
replay: assistant tool calls are paired with matching tool-result surface events.

## Regression coverage

`tests/test_agent_loop.py` asserts that malformed arguments do not run the tool, that the
next provider request contains the synthesized error result with the original
`tool_call_id`, and that the loop recovers. Verification completed on 2026-08-29:
targeted regression test passed; the complete `test_agent_loop.py` suite passed (49 tests).
