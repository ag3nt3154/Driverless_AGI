---
title: DAGI tool-output filter — spill large outputs to file before context entry
description: 'Decision (TODO-007, done): tool outputs over 5000 tokens are written to a file, first 2000 tokens injected with a pointer to read the rest in chunks; single hook for other reducers'
tags: [dagi, tool output filter, context reduction, spill to file, truncation, observe step, read.py, token threshold]
updated: 2026-06-29
---
# DAGI tool-output filter (completed todo, kept as decision record)

- **Decision:** one filter/middleware between every tool's raw output and the context.
- **Default policy:** if an output exceeds **5000 tokens**, write the full output to a file,
  inject only the **first 2000 tokens**, and tell the model to read the file in chunks
  (reusing `read.py`'s chunked-read path).
- **Why a single hook:** other context-reduction strategies (filtering, hashing,
  compression/summarisation) register on the same entry point, so every tool output passes
  through one place.
- **Where:** the observe step of the agent loop, where tool results are appended to context.

Related: [context](../design/context.md)
