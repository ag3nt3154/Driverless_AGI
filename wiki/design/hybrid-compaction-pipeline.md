---
title: Hybrid Compaction Pipeline
description: 'Hybrid compaction design inspired by pi-vcc: filter noise, algorithmically extract files/commits, collapse tool calls, LLM narrative summary, combine into compacted message'
tags: [compaction, pi-vcc, hybrid compaction, tool-collapse, noise filter, context-window, git commit extraction, summarization]
updated: 2026-08-07
---
# Hybrid Compaction Pipeline

> Design note from pi-vcc analysis (2026-08-07). Inspiration: [pi-vcc](https://github.com/sting8k/pi-vcc) — an algorithmic compaction tool for Pi that uses regex/heuristic extraction instead of LLM summarization.

## Core Idea

Split compaction into two tracks: **algorithmic extraction** for structured facts (files, commits, tool activity) and **LLM summarization** for reasoning context (decisions, trade-offs, blockers). Combine both into the final compacted message.

Current DAGI flow dumps all messages raw into an LLM "summarize this" call. The hybrid approach pre-processes before the LLM sees anything, reducing token cost and improving reliability on factual details.

## Pipeline

```
middle messages
    │
    ├─ [1] Filter noise (strip system junk, empty content, continuation prompts)
    │
    ├─ [2] Extract sections algorithmically
    │      ├─ Files Read / Modified / Created (from tool call args)
    │      └─ Git Commits (regex on bash tool calls for `git commit -m`)
    │
    ├─ [3] Collapse tool calls to one-liners for LLM input
    │      (e.g. `[edit src/foo.py]` instead of full oldText/newText args)
    │
    ├─ [4] LLM call on collapsed conversation → narrative summary
    │      (reasoning, decisions, trade-offs, blockers, user preferences)
    │
    └─ [5] Combine: structured sections + LLM narrative → final output
```

## Key Decisions

### Tool Result Collapsing: Moderate

- **Error/failure output**: keep, truncated to ~200 chars. LLM sees what went wrong.
- **Success output**: drop entirely. The file path in the structured section is sufficient.
- Rationale: errors carry reasoning context (why an approach was abandoned), successes don't.

### Section Extraction: Independent

- LLM still sees collapsed tool calls in its input, so it can reference files in its narrative.
- Structured sections are extracted separately and injected into the final output alongside the LLM summary.
- Rationale: the LLM needs to know *which* files were touched to write a coherent narrative, but doesn't need the raw content.

### What to Extract Algorithmically

| Section | Source | Logic |
|---------|--------|-------|
| Files Modified | `edit` / `write` tool calls | Extract `file_path` arg, deduplicate |
| Files Created | `write` tool calls (new files) | Same, writes only |
| Files Read | `read` tool calls | Extract `file_path`, deduplicate |
| Git Commits | `bash` tool calls with `git commit` | Regex `-m` message + hash from result |

### Noise to Filter (pre-LLM)

- Empty or near-empty user messages
- Continuation prompts injected by the agent loop
- Tool results from read-only tools (file contents — path captured in structured section)
- Repeated tool calls to the same file (keep last)

### Output Format

```
[CONTEXT SUMMARY — prior conversation compacted]

### Files Read
- src/auth/middleware.py
- src/auth/config.py

### Files Modified
- src/auth/middleware.py

### Git Commits
- abc1234: fix: make session timeout configurable

---

### Summary
(LLM-generated narrative — reasoning, decisions, blockers, user preferences)
```

### Progressive Merging

- Structured sections merge via set-union + dedup across compactions
- LLM narrative merges via existing carry-forward prompt (prior summary injected into next summarization call)

## Files to Modify

- `tools/compact/_compact.py` — add noise filter, section extraction, tool collapsing, output assembly
- `.dagi/prompts/compact/compact_system.md` — update to focus on reasoning/narrative (not file lists)
- `.dagi/prompts/compact/compact_user.md` — update template to receive collapsed input

## Related Pages

- [[knowledge/llm-agents/ralph-loops-dagi-implementation]] — compaction vs. Ralph Loop fresh-context philosophy
- [context](../design/context.md) — project overview
