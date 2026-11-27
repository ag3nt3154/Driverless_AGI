---
title: 'DAGI: Request + Cache Observability'
description: 'DAGI todo: add per-step RequestFingerprint and CacheMetrics (cache_read_tokens per provider), attribute cache breaks, log to session JSONL and TUI to verify prefix-cache fix'
tags: [dagi, RequestFingerprint, CacheMetrics, prompt cache, cache_read_input_tokens, prompt_cache_hit_tokens, cache break attribution, observability, compaction]
updated: 2026-08-16
---
Related: [dsh-report-summary](../notes/dsh-report-summary.md), [[todo_012]], [[todo_014]], [[todo_016]]

# DAGI: Request + Cache Observability

> Priority: **medium** — establishes a baseline before changing compaction or
> child prompts; confirms TODO-012 fix is working.
> Source: DSH report §6, §11.6, §13.6 (2026-08-15).

## Problem

DAGI logs `prompt_tokens` and `completion_tokens` from API responses but does
not track cache-specific metrics. After the prefix-cache fix (TODO-012,
merged), there is no way to confirm it is working or measure cost savings.
Session cost tracking is "mostly blank" (AGENTS.md shortcomings).

## Deliverables

### Per-step request fingerprint

- [ ] Define `RequestFingerprint` dataclass:
  - `provider`, `model`
  - `system_hash` (SHA-256 of assembled system prompt)
  - `tools_hash` (SHA-256 of serialized tool schemas)
  - `history_generation` (increments on compaction)
  - `history_hash` (SHA-256 of serialized message list)
  - `compaction_gen` (how many times compaction has run this session)

- [ ] Compute and log fingerprint at each step (before API call).

### Per-step cache metrics

- [ ] Define `CacheMetrics` dataclass:
  - `prompt_tokens`, `cache_read_tokens`, `cache_miss_tokens`
  - `completion_tokens`
  - `cache_read_fraction` (cache_read / prompt)
  - `break_reason` (nullable): `SYSTEM_CHANGED`, `TOOLS_CHANGED`,
    `HISTORY_REPLACED`, `COMPACTION`, `CHILD_FRESH`, `UNKNOWN`

- [ ] Extract `cache_read_tokens` from provider responses:
  - DeepSeek: `prompt_cache_hit_tokens` in usage.
  - Anthropic: `cache_read_input_tokens` in usage.
  - OpenAI: `cached_tokens` under `prompt_tokens_details`.

- [ ] Compare consecutive fingerprints to attribute cache breaks.

### Reporting

- [ ] Log fingerprint + metrics in session JSONL (per-step event).
- [ ] Aggregate per-turn: total prompt cost, cache-read fraction, break count.
- [ ] Separate statistics for: parent conversation, compaction requests,
  fresh children, forked children, resumed children.
- [ ] TUI sidebar: show cache-read fraction and break count for current
  session (deferred — see AGENTS.md "Potential Areas of Exploration").

## Acceptance Criteria

- Every step in the session JSONL has fingerprint + cache metrics.
- Cache breaks are attributed to a named reason.
- `cache_read_fraction` is non-zero when prefix is stable (validates
  TODO-012 fix).

## Dependencies

- Benefits from [[todo_016]] (step events) but can be implemented
  independently by logging in the existing `while True` body.

## Estimated Effort

Small-medium — data extraction + logging. No architectural changes.
