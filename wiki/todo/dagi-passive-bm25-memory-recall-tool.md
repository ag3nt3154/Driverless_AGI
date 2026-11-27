---
title: 'DAGI: Passive BM25 memory_recall tool'
description: 'Todo: add DAGI memory_recall tool running rank_bm25 search over memory wiki each user turn with model-generated keywords, relative score cutoff and result budget'
tags: [dagi, memory_recall, bm25, rank_bm25, memory wiki, passive recall, reasonix, cache-safe]
updated: 2026-08-07
---
Related: [passive-memory-recall-design](../design/passive-memory-recall-design.md), [context](../design/context.md)

# [TODO-013] DAGI: Passive BM25 memory_recall tool

- **Date Added**: 2026-08-07
- **Date Due**: —
- **Status**: `pending`
- **Task Description**: Add a lightweight `memory_recall` tool that runs BM25 search against the memory wiki on every user turn. The main model generates keywords as part of its first response (zero extra LLM calls), the tool greps/scores wiki pages instantly, and results come back as a tool result at the conversation tail (cache-safe). Complements the existing deep `spawn_memory-query_subagent` — this is the cheap passive scan, the subagent is the expensive targeted deep dive. Uses `rank_bm25` library. Apply Reasonix-style gates: relative score cutoff (<24% of top score dropped), budget limit (4-8 results, ~2400 chars max).
- **Proposed Method**: New tool at `tools/memory_recall/`. BM25 scoring via `rank_bm25`. System prompt instruction encourages calling it at the start of every task. Full design documented at [passive-memory-recall-design](../design/passive-memory-recall-design.md).
- **Related Nodes**: [passive-memory-recall-design](../design/passive-memory-recall-design.md), [context](../design/context.md)
