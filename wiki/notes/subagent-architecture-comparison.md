---
title: 'Subagent Architecture: DAGI vs pi-subagents'
description: 'DAGI subprocess subagents (_subagent_runner.py, handoff file, PID polling) vs pi-subagents in-process AgentSession: module layout, concurrency, tool scoping, worktrees, techniques to adopt'
tags: [subagent, pi-subagents, AgentSession, createAgentSession, _subagent_runner.py, handoff file, worktree isolation, tool scoping, concurrency queue, dagi]
updated: 2026-07-25
---
# Subagent Architecture: DAGI vs pi-subagents

Comparative study of DAGI's own subagent system against
[tintinweb/pi-subagents](https://github.com/tintinweb/pi-subagents) v0.14.3 (MIT, ~8.4k lines
TypeScript), an extension for the `pi` coding agent that re-implements Claude Code's subagent
model. Explored 2026-07-25.

## The Two Central Designs

**pi-subagents: a subagent is an in-process `AgentSession`.** Not a nested LLM call — a complete,
independent agent session created via `createAgentSession()`, each with its own
`DefaultResourceLoader`, `SettingsManager`, tool registry, and (usually) an in-memory
`SessionManager` so it never touches disk.

Call chain: `Agent` tool → `AgentManager.spawn()` → `runAgent()` → `DefaultResourceLoader` +
`buildAgentPrompt()` → `createAgentSession()` → `session.prompt(task)` → result string returned
to parent.

**DAGI: a subagent is an OS subprocess.** `tools/_subagent_runner.py` spawns
`[sys.executable, "-m", "tools.subagent_main", ...]` with a new process group, then polls the PID
every 2 seconds. The child writes a handoff markdown file; the parent reads it back and inlines
its contents into the tool result.

Both approaches converge on the same fallback — "if no explicit result, use the last assistant
text" — from opposite directions. In pi that walk-back is the *primary* channel; in DAGI it's the
*fallback* when the subagent forgot to write its handoff file.

## Module Layout (pi-subagents)

| File | Lines | Role |
|------|-------|------|
| `agent-manager.ts` | 631 | Pure lifecycle/concurrency. `Map<id, AgentRecord>`, FIFO queue, `runningBackground` counter. Knows nothing of prompts or models. |
| `agent-runner.ts` | 1014 | Session construction, tool scoping, graceful max_turns, failure detection. |
| `prompts.ts` | 99 | System prompt assembly, two modes (`replace` / `append`). |
| `group-join.ts` | 141 | Batched completion notifications. |
| `worktree.ts` | 191 | Git worktree isolation. |
| `invocation-config.ts` | 40 | The entire config-precedence policy, isolated. |
| `index.ts` | 2399 | Tool registration + rendering + menu + notifications — its one structural wobble. |

## Axis-by-Axis Comparison

### Isolation
- **pi**: in-process. Fast spawn, shared memory, but a crashing subagent can take the parent
  with it. The README is honest that this is *not* a sandbox.
- **DAGI**: OS subprocess with its own process group. True crash isolation, killable
  (`kill_process_tree`), but pays interpreter-startup cost per spawn.

### Result channel
- **pi**: return value from `session.prompt()`; `getLastAssistantText(session, startIndex)`.
- **DAGI**: handoff file, contents inlined into the tool result. The docstring in
  `_format_ok_result()` names the reason: *"relying on the agent to remember to read the file is
  exactly what let handoffs go unread in practice."*

### Streaming
- **pi**: event bus subscription on the child session.
- **DAGI**: NDJSON over the child's stdout, consumed by a daemon thread
  (`tool_call`, `tool_result`, `message`, `reasoning`, `status`, `error`, `done`).

### Concurrency — DAGI's biggest gap
- **pi**: real FIFO queue, `DEFAULT_MAX_CONCURRENT = 4`, `runningBackground` counter; foreground
  spawns bypass the queue.
- **DAGI**: **none**, and the cause is structural rather than a missing scheduler.
  `agent/loop.py:631-641` builds the transcript in strict assistant/tool alternation — one
  `tool_calls` entry per assistant message — and `registry.dispatch()` (line 650) is a
  synchronous `str`-returning call. Because a subagent run *is* a tool call, it blocks the loop
  by construction. `AGENTS.md` previously claimed parallel dispatch needed "no architectural
  change"; **verified wrong** and corrected 2026-07-25.

  **The fix is a two-tool protocol, not a thread pool.** This is what pi's second tool is
  actually for, and it is the load-bearing piece: `Agent` with `run_in_background: true` returns
  an agent id in milliseconds, and a separate `get_subagent_result(id)` tool collects later.
  Both remain ordinary blocking, string-returning tools — the concurrency lives *between* them,
  invisible to the dispatch loop. Ported to DAGI (`spawn_*` gains `background: true` → registers
  in `_active`, returns id; new `get_subagent_result(id)` blocks on the existing poll), this
  needs **zero changes to `loop.py`** and preserves subagents-as-tools, which is the Admiral's
  stated design constraint. The rejected alternative — having the loop pre-scan `tool_calls` for
  spawn-type calls and launch them together — forces `loop.py` to know which tools are
  "spawnable", breaking the registry abstraction.

  The concurrency cap is the *counterweight* to this affordance, not a separate optimisation:
  once spawn returns instantly, nothing throttles the model's fan-out.

### Tool surface
- **pi**: one `Agent` tool with a stringly-typed `subagent_type` parameter.
- **DAGI**: N auto-discovered `spawn_<type>_subagent` tools, each with its own JSON schema from
  `subagent_config.yaml`. Strictly more expressive — the model gets typed parameters per agent
  type — but costlier in tool-spec tokens. Notably pi ships a `toolDescriptionMode`
  (full/compact/custom) setting precisely to manage that cost.

### Steering vs escalation — exact duals
- **pi** has `steer_subagent`: parent → child only.
- **DAGI** has escalation sidecar files: child → parent only.
- Neither has both. DAGI's missing parent→child channel is already logged as the "no pause during
  subagent execution" shortcoming.

### Timeouts
- **pi**: turn-based with a *graceful* wind-down — at `maxTurns`, `session.steer("wrap up
  immediately")`; only after `graceTurns` (default 5) more does it `session.abort()`.
- **DAGI**: wall-clock (default 1800s), but *resumable* — `resume_subagent(pid, extra_seconds)`
  re-enters the poll on the preserved handle rather than killing.

### Filesystem isolation
- **pi**: optional git worktree (`git worktree add --detach`), auto-branch `pi-agent-<id>` if
  changes exist, auto-cleanup if not. `workPath` preserves monorepo subdirectory scoping.
- **DAGI**: `allowed_roots` / `root: memory_root` in tool config confines a subagent to a
  directory tree.

### Model selection
- **pi**: fuzzy model-registry resolution from a frontmatter string.
- **DAGI**: `model_tier` in `subagent_config.yaml` (`worker` / `advanced`), applied via
  `dataclasses.replace()`.

### Prompt assembly
- **pi**: fully declarative — agents are `.pi/agents/<name>.md` files with ~19 frontmatter fields.
- **DAGI**: partly hardcoded — `_AGENTS_MD_TYPES` maps subagent type → which `AGENTS.md` files to
  inject, and `_compose_task()` dispatches per type in Python.

## Techniques Worth Stealing

1. **Tri-state boolean where three states genuinely exist.** `AgentRecord.isBackground?: boolean`
   — `true` = background, `false` = foreground (already has inline UI), `undefined` = spawned via
   cross-extension RPC (detached, no UI surface). The widget filter excludes only explicit
   `false`, so `undefined` agents stay visible. Nullable booleans are usually a smell; this is the
   case where they aren't.
2. **Graceful turn limits.** Steer-then-grace-then-abort beats a hard kill: the subagent gets a
   chance to produce a partial answer rather than returning nothing.
3. **The two-tool async protocol** (`Agent` + `get_subagent_result`) plus its concurrency cap.
   The single highest-value import for DAGI — see the Concurrency axis above for why the naive
   "add a thread pool" reading is wrong.
4. **KV-cache-aware prompt ordering.** In `append` mode the parent's prompt is placed *verbatim
   and first*, so the child's system prompt is an identical byte prefix of the parent's — the
   LLM's KV cache then reuses those tokens across every spawn. Per-call varying content
   (`<active_agent>` tag, env block) goes after.
5. **TOCTOU re-validation.** `assertValidSpawnCwd()` runs twice — at `spawn()` and again at
   `startAgent()` — because a queued spawn may start minutes later and the directory may be gone.
6. **Config-precedence isolated in a 40-line file.** `invocation-config.ts` holds the entire
   frontmatter-over-params policy as one `??`-chain. Trivial to audit; drives a security property
   (`modelFromParams` gates whether a caller can override the model).

## Where DAGI Is Already Better

1. **True crash isolation** — subprocess vs in-process.
2. **Typed per-agent parameters** — N schema'd tools vs one stringly-typed dispatcher.
3. **Escalation channel** — child can raise a blocker to the parent; pi has no equivalent.
4. **Resumable timeouts** — extend rather than kill.
5. **Handoff-inlining** — solves a real observed failure mode (unread handoff files) that pi
   never had to face because its result is a return value.

## Related

- [context](../design/context.md)
- [doc-converter-service-architecture](../decisions/doc-converter-service-architecture.md)
- [[knowledge/llm-agents/task-graph-agent-workflows]]
