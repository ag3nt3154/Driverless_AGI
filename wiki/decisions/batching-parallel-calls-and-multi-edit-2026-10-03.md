---
title: 'Round-trip savings: parallel_tool_calls on by default, multi-edit edit tool'
description: 'parallel_tool_calls was hard-coded False (forcing 1 call per round trip on obeying providers); now configurable, default true. edit takes an all-or-nothing edits list.'
tags: [parallel_tool_calls, AgentConfig, _model_switch, subagent_main, compaction, EditTool, multi-edit, round-trip, batching, prompt-cache]
updated: 2026-10-03
---
Session review 2026-10-03: 102 model steps, 82 with a single tool call. Two harness causes
(commits a0183523, ec4616d4).

## Decision 1: parallel_tool_calls configurable, default true
- Was hard-coded `False` in `AgentLoop.__init__` and the stable fork. deepseek ignored it (20
  steps still batched); obeying providers (OpenAI, some OpenRouter routes) were forced to 1 call.
- Now `AgentConfig.parallel_tool_calls` (model entry > top-level > true via `_flag` helper,
  which also resolves cache_prompt/stream). Re-applied on tier switches (`handle_switch_model`
  + `_base_config_snapshot`), mirrored into compaction (`subagent_main.run_forked_compact_mode`)
  because Anthropic-via-OpenRouter folds the flag into tool_choice, which affects cache reuse.
- Safe because the R2 fix records every result in a batch; calls still run sequentially.
- Follow-up (commit d1f50347): `ask_user` batched with other calls let an action run whatever
  the answer. Cancelling only calls *after* ask_user is not enough (calls run in order, so an
  action placed before it already ran). Fix: `SOLO_TOOLS` pre-scan in `dispatch_tool_calls`;
  a mixed batch runs nothing, every call still gets a result. Stated in main_system.md and
  the ask_user description. Any future user-question tool (e.g. `show_plan`) must join it.

## Decision 2: edit accepts `edits` list
- Applied in order, each must match once at its turn, all-or-nothing, errors `edit i of n`.
  Single oldText/newText form and its messages are byte-identical (pinned by a test).
- Rejected: Claude-Code-style separate MultiEdit tool (one tool is simpler for the model).
- Lesson: making every argument optional invites providers that fill all parameters with
  placeholders (`edits: []`, `oldText: ""`, `edits` as a JSON string). Tolerate them
  (`_drop_placeholders`) or the "both forms" error costs the round trip the feature saves.

## Rejected
- Clearer unknown-argument errors for tools (review obs #4): saves no tokens, the retry
  still happens. Only provider-enforced strict schemas would prevent it; support varies.
- Multi-step tool chains: needs a stop-rule language; the review itself warns about it.
