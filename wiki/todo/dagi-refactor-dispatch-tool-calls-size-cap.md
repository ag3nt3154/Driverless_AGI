---
title: 'Refactor: dispatch_tool_calls is over the size cap'
description: 'agent/_tool_dispatch.py dispatch_tool_calls is 116 lines / ~17 decision points (cap 100 / 8); extract the per-call body into _dispatch_one_call with a deferred-state accumulator'
tags: [agent/_tool_dispatch.py, dispatch_tool_calls, refactor, complexity, code-size-cap, tool-dispatch]
updated: 2026-10-03
---
Related: [batched-end-turn-results-paired-2026-10-03](../notes/batched-end-turn-results-paired-2026-10-03.md)

# Refactor `dispatch_tool_calls` under the size cap

`agent/_tool_dispatch.py::dispatch_tool_calls` is **116 lines / ~17 decision points**
(standards: ≤ 100 lines / ≤ 8 complexity). It was already 104 lines / ~16 before `0f93469c`
added 12; the cap was explicitly waived for that bounded fix so it stayed surgical, and this
todo carries the debt.

## Proposed shape

- Extract the per-call body into `_dispatch_one_call(loop, tc, tool_records, deferred)`
  (4 parameters, inside the ≤ 5 rule) with a small `_DeferredStep` accumulator holding
  `system_msgs`, `image_parts` and `end_turn_output`. That takes the orchestrator to roughly
  20 lines / complexity 3.
- Split the side-effect routing further if the new helper still exceeds the complexity cap.
- Unit-test the guards that only get indirect coverage through `tests/test_agent_loop.py`
  today: the pause-cancel path, the malformed-JSON argument repair path, and `ATTACH_IMAGE`.
  `agent/_tool_dispatch.py` has no direct test module of its own.

Not urgent: no known defect lives in the long function. Do it as its own reviewed task, not
bundled into a behaviour fix.
