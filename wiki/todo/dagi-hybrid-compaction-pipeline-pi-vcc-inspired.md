---
title: 'DAGI: Hybrid compaction pipeline (pi-vcc inspired)'
description: 'Todo: upgrade DAGI compaction to hybrid pipeline (pi-vcc inspired) - noise filter, regex file/commit extraction, collapsed tool calls, LLM summarizes only reasoning'
tags: [dagi, hybrid compaction, pi-vcc, _compact.py, compact_system.md, noise filter, context compaction, tool call collapsing]
updated: 2026-08-07
---
Related: [hybrid-compaction-pipeline](../design/hybrid-compaction-pipeline.md), [context](../design/context.md)

# [TODO-014] DAGI: Hybrid compaction pipeline (pi-vcc inspired)

- **Date Added**: 2026-08-07
- **Date Due**: —
- **Status**: `pending`
- **Task Description**: Upgrade DAGI's context compaction from pure LLM summarization to a hybrid pipeline: (1) noise filter strips empty/continuation messages and noisy tool results pre-LLM, (2) algorithmic extraction captures Files Read/Modified/Created and Git Commits from tool calls via regex, (3) tool calls collapsed to one-liners for LLM input, (4) tool results use moderate collapsing — keep error output truncated ~200 chars, drop success output, (5) LLM summarizes only reasoning/decisions/blockers, (6) final output combines structured sections + LLM narrative. Section extraction is independent — LLM still sees collapsed tool calls so it can reference files in its narrative.
- **Proposed Method**: Modify `tools/compact/_compact.py` (add noise filter, section extraction, tool collapsing, output assembly), update `.dagi/prompts/compact/compact_system.md` and `compact_user.md` to focus LLM on reasoning narrative. Full design at [hybrid-compaction-pipeline](../design/hybrid-compaction-pipeline.md).
- **Related Nodes**: [hybrid-compaction-pipeline](../design/hybrid-compaction-pipeline.md), [context](../design/context.md)
