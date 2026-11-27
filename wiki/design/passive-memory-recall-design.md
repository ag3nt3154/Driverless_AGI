---
title: Passive Memory Recall — Design
description: 'Design for DAGI memory_recall tool: per-turn BM25 (rank_bm25) wiki search as cache-safe tool result, 24% relative cutoff, vs spawn_memory-query_subagent; inspired by reasonix'
tags: [memory_recall, MemoryRecallTool, bm25, rank_bm25, spawn_memory-query_subagent, passive recall, prefix cache, reasonix auto-recall]
updated: 2026-08-07
---
# Passive Memory Recall — Design

## Motivation

DAGI's existing memory retrieval (`spawn_memory-query_subagent`) is powerful but expensive:
full subprocess spawn + its own LLM conversation (2-5k tokens, seconds of latency). The model
must also *remember* to invoke it — passive coverage is zero.

Inspired by deepseek-reasonix's auto-recall, this design adds a lightweight `memory_recall`
tool that runs a BM25 search against the wiki on every user turn. It's the cheap first pass
("do I know anything about this?"), while the subagent remains the deep dive.

## Flow

```
User sends message
  → DAGI's first response includes a memory_recall(query=...) tool call
  → Tool greps/BM25-scores wiki/ pages — instant, no subprocess, no API call
  → Results come back as a tool result (conversation tail — cache-safe)
  → DAGI reads results, decides what's relevant, continues with the task
```

## Tool Interface

```python
class MemoryRecallTool(BaseTool):
    name = "memory_recall"
    description = "Quick passive search of the memory wiki. Returns ranked snippets."
    _parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Keywords or natural language query"}
        },
        "required": ["query"]
    }
```

## Search Mechanism

- **BM25 scoring** via `rank_bm25` (pure Python, lightweight)
- Scan all `.md` files under `wiki/` (skip `.index.md` files)
- Tokenize each page (title + body) and the query
- Score all pages against the query
- Apply gates:
  - Relative score cutoff: drop results <24% of top score
  - Budget: 4-8 results, ~2400 chars max
- Return ranked snippets with frontmatter metadata (title, tags, path)

## Comparison with Existing Memory Tools

| Aspect | `memory_recall` (passive) | `spawn_memory-query_subagent` (active) |
|--------|---------------------------|----------------------------------------|
| Cost | 0 extra LLM calls | Full subagent (2-5k tokens) |
| Latency | ~instant (BM25 on disk) | Seconds (subprocess + API) |
| Trigger | System prompt encourages every turn | Model must decide to invoke |
| Depth | Shallow — keyword match, snippets | Deep — reads files, follows links |
| Use case | "Anything relevant here?" | "What exactly do I know about X?" |

## Cache Interaction

Results land as a tool result at the conversation tail — zero prefix impact. This is
inherently cache-safe because it never modifies `_messages[0]` or any earlier messages.

## System Prompt Instruction

> "At the start of every task, call `memory_recall` with keywords from the user's request
> to check for relevant prior knowledge. This is a quick scan — if you need deeper
> investigation, use `spawn_memory-query_subagent`."

## Design Advantage over Reasonix

Reasonix's auto-recall runs *before* the LLM sees the query — it guesses relevance with
raw BM25 tokenization only. DAGI's approach lets the LLM read the user's message first and
generate a targeted query, potentially extracting better keywords. The query generation is
essentially free since the LLM was going to respond anyway (it's part of the first response).

## Related

- [context](../design/context.md)
- Part of broader Reasonix-style prefix cache optimization (see TODO-012 in user-todo.md)
