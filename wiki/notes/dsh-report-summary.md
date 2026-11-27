---
title: DeepSeek Harness — Report Summary
description: 'Summary of DeepSeek Harness (dsh) report vs DAGI and Codex: Cordis plugin framework, session/turn/step semantics, typed event log, cache-aware compaction, tool pipeline lessons'
tags: [dsh, deepseek-harness, cordis, typed event log, cache-aware compaction, tool pipeline, session turn step, codex, subagent fork]
updated: 2026-08-16
---
Related: [[dsh-typed-event-log]], [[dsh-cache-aware-compaction]], [[dsh-tool-pipeline]], [subagent-architecture-comparison](../notes/subagent-architecture-comparison.md), [hybrid-compaction-pipeline](../design/hybrid-compaction-pipeline.md), [[todo_012]], [[todo_014]], [[todo_016]], [[todo_017]], [[todo_018]], [[todo_019]], [[todo_020]], [[todo_021]]

# DeepSeek Harness — Report Summary

> Full report: `DSH_REPORT_2026-08-15.md` in the DAGI repo root.
> Date: 2026-08-15. Scope: dsh `master`, DAGI, and OpenAI Codex.

## What dsh Is

An "everything is a plugin" agent framework built on Cordis — a combined
scoped service registry, DI system, typed event bus, and lifecycle manager
with spatial + temporal composability. Model adapter, tools, loop, persistence,
prompts, sandbox, approvals, subagents, and UI are all replaceable plugins.

## Positioning

- **dsh** → composable agent OS for an ecosystem of plugins.
- **DAGI** → smallest understandable autonomous coding system its owner can
  fully control and evolve.
- **Codex** → production coding agent across CLI, desktop, IDE, and cloud.

## Key Architectural Lessons for DAGI

### 1. Formal session semantics (Session → Turn → Step)

A step = one LLM request + all resulting tool executions. A turn = one unit
of admitted work (may contain multiple steps). Formal boundaries enable safe
compaction (never split a step), safe forking (only through a completed turn),
and structured observability.

DAGI has no formal step/turn hierarchy — the `while True` loop uses local
counters (`iteration`, `_continuation_count`) without typed boundaries.

### 2. Typed append-only event log

Separate raw immutable events from a model-visible surface projection.
Compaction appends replacement events; originals stay for audit/replay.
See [[dsh-typed-event-log]] for details.

### 3. Cache-aware compaction

Replay the exact warm request prefix for the summarizer call. Prune oversized
tool results deterministically before invoking the LLM. See
[[dsh-cache-aware-compaction]] for the technique.

### 4. Explicit tool pipeline

Separate capability from policy: record before execute, gate on approval,
normalize after. See [[dsh-tool-pipeline]] for the 10-stage design.

### 5. Provider-based subagent seam

Spawn, fork, and resume as distinct operations behind a provider interface.
Fork inherits parent surface through last `turn/end` — potentially cache-warm.
Fresh children isolate context. Resumable children avoid cold-start costs.

### 6. Cache observability

Per-step fingerprints (system-hash, tools-hash, history-generation) plus
cache-break attribution taxonomy (SYSTEM_CHANGED, TOOLS_CHANGED, etc.).

### 7. Config introspection

`--dump-config` shows the effective merged configuration — registered vs.
effective tools, subagent types, prompt inputs, persistence, sandbox.

## What NOT to Adopt

- **Cordis plugin system.** Exceptional replaceability but enormous complexity
  tax. DAGI's advantage is inspectability and rapid owner-driven
  experimentation — not an ecosystem of third-party plugins.
- **Code Mode.** Model writes TypeScript/Python programs that call typed tool
  bindings. Valuable for context efficiency but materially expands execution
  and security surface. Consider separately and later.

## Resulting DAGI Improvement Items

| TODO | Topic | Priority |
|------|-------|----------|
| [[todo_016]] | Formal session semantics + typed event log | Foundation |
| [[todo_017]] | Explicit tool pipeline | Foundation |
| [[todo_018]] | Capability seams at unstable boundaries | Medium |
| [[todo_019]] | Config introspection (`--dump-config`) | Quality-of-life |
| [[todo_020]] | Provider-based subagent seam (spawn/fork/resume) | Medium |
| [[todo_021]] | Request + cache observability | Medium |

## Recommended Adoption Sequence

1. Add turn/step events without behavior changes.
2. Add request fingerprints and cache accounting (baseline first).
3. Introduce explicit tool pipeline (separate stages, same behavior).
4. Create raw-log and surface projections (keep `_messages` compatible).
5. Implement model-free tool-result pruning.
6. Replace compaction request shape (warm-prefix replay).
7. Formalize spawn/fork/resume providers.
8. Add config introspection.
9. Consider Code Mode separately.

## 2026-08-25 Cache-observability diagnosis: TUI vs PySide

Source inspection confirmed that the TUI and PySide GUI share the same `AgentLoop` provider-request construction (`model`, `messages`, `tools`, and `extra_body`), so the UI layer should not materially change provider prompt-cache behavior.

The confirmed frontend discrepancy is statistics lifecycle. TUI `/clear` replaces `app._stats` with a new `_Stats`, while PySide `/clear` only calls `right_sidebar.update_stats(0, ...)` and never calls the existing `AgentBridge.reset_stats()`. `AgentBridge._emit_token_update` therefore continues accumulating prior input/cached totals, and the next GUI update resurrects old-session totals. Any GUI-derived cache-read fraction can span the GUI process lifetime/logical sessions and look materially worse than TUI, especially in a long-lived GUI whose denominator includes earlier cold requests.

GUI-only affect drift changes the ephemeral session context, but that context is appended as the final message; it should affect only a small tail rather than invalidate the stable leading prefix. `SessionTracker` currently records prompt/completion/cost but drops `cached_tokens`, limiting post-hoc comparison.

If observed percentages come from a provider dashboard rather than DAGI sidebar-derived values, capture actual request fingerprints before attributing the gap. The local accumulator bug changes displayed aggregates, not provider-side cache hits.

## 2026-08-25 Provider-side cache incident and evidence

OpenRouter dashboard telemetry rules out the PySide local statistics-reset bug as
the cause of the provider-side collapse. On 2026-08-22, cache hit was 25,527,936,
miss was 2,946,654, and output was 550,637: cached-input fraction
25,527,936 / (25,527,936 + 2,946,654) = 89.65%. On 2026-08-25, hit was 288,896,
miss was 701,339, and output was 37,511: 29.17%. TUI and PySide share
`AgentLoop` request construction, so the regression is shared across frontends.

The strongest local evidence points to static-prefix churn. Real request/header
events on Aug 22 had 3 real headers, 1 system hash, and 1 tool digest; Aug 24
had 11 real headers, 4 system hashes, and 2 tool digests. In Aug 22–25 git
history, `AGENTS.md` changed in 43 commits (9 on Aug 22, 28 on Aug 23, 6 on Aug
24); `main_system.md` changed 6 times, config 5, `agent/tools` 3, and emote
schema 2. `AgentLoop._build_preamble` injects both `DAGI_ROOT/AGENTS.md` and
`project_path/AGENTS.md` without deduplication. While working on DAGI these are
the same file: observed request headers contain two `# AGENTS.md` copies and
are approximately 63k–68.5k characters. A one-line update near the beginning
changes the first system message and leaves essentially the whole header cold.
Because AGENTS is required to update after every task, this creates repeated
cold starts.

On Aug 23 the default changed from direct `deepseek-v4-flash` to OpenRouter
`stealth/ox-alpha`. Daily account aggregates may mix models and workloads, and
caches are per model/conversation. Ox Alpha has one Stealth provider, making
cross-provider load balancing less likely for this model. OpenRouter sticky
routing defaults to a conversation fingerprint of the first system/developer
message and first non-system message; an explicit `session_id` is supported but
DAGI sends none. System changes therefore also change implicit conversation
identity, while exact prefix changes still defeat caching even with stickiness.

GUI affect drift is trailing ephemeral context and should alter only a small
tail, not explain the large shared collapse. Workload mix remains a confounder:
Aug 22 input was 28.47m versus 0.99m on Aug 25, with input/output ratios of
approximately 51.7 versus 26.4. That is consistent with longer repeated-prefix
runs on Aug 22 and shorter or colder work on Aug 25.

The causal limit is important: session logs currently drop `cached_tokens` and
lack per-request system/tools/history fingerprints, so exact attribution is not
yet possible. The leading hypothesis is duplicated static-header churn combined
with a different model/workload mix. Per-request telemetry or controlled
no-spend/replay testing is required before declaring one root cause proven.
## 2026-08-26 Confirmed DeepSeek exact-prefix cache plateau

In session session_2026-08-26_15-32-32, using direct deepseek-v4-flash, code-review
requests had 645,633 input tokens and 190,592 cached tokens (29.52%). Cached tokens
plateaued at 15,232 from request 3 onward while individual inputs grew from 21,677
to 67,374. The system SHA and tool-schema digest were identical, the model did not
switch, and no compaction occurred.

The root cause is AgentLoop._build_request_messages appending an ephemeral
## Session Context system board as the final message on every call
(agent/loop.py:743-754), refreshed per iteration (line 1069) and containing
drifting affect state. On the next call, new assistant/tool messages are inserted
before the board, so the complete prior request is not a prefix of the new request.
DeepSeek exact-prefix caching cannot reuse the growing conversation and falls back
to an older stable prefix. Commit e6a6c020 (2026-08-16, perf: make the plan
status board an ephemeral trailing message) introduced this behavior. Its test
only proves first[:-1] is a prefix of the next request, incorrectly treating
removal of the final provider-visible board as cache-safe.

Remediation remains pending: make provider-visible state append-only or remove/freeze
the per-step board, and add a regression test requiring the entire previous provider
input—not previous input minus the board—to be a prefix of the next request. Repeated
wiki injection on resume adds prompt bloat but is not the plateau cause.