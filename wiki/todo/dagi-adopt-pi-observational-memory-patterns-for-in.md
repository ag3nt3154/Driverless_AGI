---
title: 'DAGI: Adopt pi-observational-memory patterns for intra-session memory'
description: 'Todo: adopt pi-observational-memory patterns in DAGI - background observer after ~10k tokens, model-free compaction render, coverage-guided pruning, session-to-wiki promotion'
tags: [dagi, pi-observational-memory, observational memory, compaction, AgentLoop.run, CompactTool, intra-session memory, observer]
updated: 2026-08-08
---
Related: [hybrid-compaction-pipeline](../design/hybrid-compaction-pipeline.md), [passive-memory-recall-design](../design/passive-memory-recall-design.md), [context](../design/context.md), [[user-todo#TODO-013]], [[user-todo#TODO-014]]

# [TODO-015] DAGI: Adopt pi-observational-memory patterns for intra-session memory

- **Date Added**: 2026-08-08
- **Date Due**: —
- **Status**: `pending`
- **Task Description**: Investigate and adopt key patterns from [pi-observational-memory](https://github.com/elpapi42/pi-observational-memory) (419★, TypeScript, MIT) for DAGI's compaction and intra-session memory. Core ideas ranked by impact: (1) **Continuous background observation** — run a lightweight LLM observer after ~10k new tokens to extract structured observations (decisions, constraints, bugs traced, files modified), pre-distilling context before compaction rather than doing all work at compaction time; directly extends TODO-014's hybrid pipeline design. (2) **Model-free compaction rendering** — once observations/reflections exist, compaction becomes a deterministic projection render with no LLM call, eliminating 3-8s API latency and summarizer context-loss risk. (3) **Coverage-guided pruning** — track coverage tiers (none/partial/strong) per observation based on reflection subsumption; only prune "strong" observations, ensuring no information loss. (4) **Intra-session → cross-session promotion** — at session end, promote stable reflections to memory wiki pages automatically (novel — neither pi-observational-memory nor DAGI does this yet, but DAGI's wiki infrastructure makes it uniquely positioned). (5) **Passive recall tool** — confirms the BM25 design in TODO-013.
- **Proposed Method**: Implementation path: (a) Add token-counting hooks in `AgentLoop.run()` to track cumulative raw tokens since last observation. (b) Build an Observer that runs after ~10k new tokens, extracts structured observations via cheap model tier. (c) Store observations in session state (list on `AgentLoop`, serialized alongside `_messages`). (d) Modify `CompactTool` to render observations into compacted summary instead of/alongside LLM summarization. (e) Later: add Reflector + Dropper once observation pipeline is proven. Key things that don't transfer cleanly: Pi extension API hooks → wire directly into `AgentLoop.run()`; branch-based ledger → DAGI uses linear sessions; TypeScript → concepts only; OAuth → DAGI uses `config.yaml`.
- **Related Nodes**: [hybrid-compaction-pipeline](../design/hybrid-compaction-pipeline.md), [passive-memory-recall-design](../design/passive-memory-recall-design.md), [context](../design/context.md), [[user-todo#TODO-013]], [[user-todo#TODO-014]]
