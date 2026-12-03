---
title: 'wiki-add / wiki-query skills replace memory-add / memory-query and the memory subagents'
description: 'Project memory is the repo wiki/, read and written via plain wiki-add/wiki-query skills; subagent use is optional and nothing tests it.'
tags: [wiki-add, wiki-query, memory-add, memory-query, memory-refresh, _build_memory_context, skills, subagents]
updated: 2026-12-03
---
**Decision (2026-12-03, the Admiral):**
- `memory-add` / `memory-query` become `wiki-add` / `wiki-query`: skills that tell the agent
  how to use the project wiki `<project>/wiki/`. Same text in `.dagi/skills/`,
  `~/.claude/skills/` and `~/.codex/skills/`.
- Repo wiki only. The skills and the per-turn `[MEMORY]` pointer no longer reach the shared
  black_grimoire wiki (`memory_root` itself stays as a config/allowed root).
- The skills may suggest a subagent for big batches, but nothing enforces or formalizes it.
  The main agent reading/writing the wiki itself is fine for DAGI, Claude Code and Codex.
- No tests for this: the skill-parity test and the skill-name assertions were removed.
- The disabled `memory-refresh` subagent was deleted.

**Rejected:** FR-0001's plan (restore byte-identical `memory-add`/`memory-query` copies and
keep the parity test; let memory subagents write the repo wiki).
