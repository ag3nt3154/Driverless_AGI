---
title: 'DAGI notes and terms (moved from AGENTS.md)'
description: 'DAGI mechanisms and gotchas: large-file reader controller path, sentinel escaping, prompt-cache boundary, write_handoff termination, model catalog files, pre-request budget guard'
tags: [read-large-text, delegate_selection, run_reader_job_mode, estimate_tool_output, prompt cache, write_handoff, model_config, cache_prompt, reserve_tokens, sentinel]
updated: 2026-12-03
---
# DAGI notes and terms

Moved from `Driverless_AGI/AGENTS.md` (2026-09-27). Rules that every turn needs stayed in
AGENTS.md; these are reference notes.

- **Large-file reader (controller path):** `ReadTool` triggers when
  `estimate_tool_output(result) >= config.reserve_tokens`. It calls `delegate_selection` →
  `run_subagent(preset="read-large-text", reader_job_spec=spec)` → `subagent_main` routes via
  `--reader-job` to `run_reader_job_mode` (bypasses the agent loop). The controller chunks the
  file (Chonkie, stdlib fallback), calls the model API sequentially and writes the handoff.
- **Sentinel display sanitization:** escape loop sentinels (`<<` → `< <`) before showing them;
  byte-check the source before editing.
- **Prompt-cache boundary:** the entire prior provider input must prefix the next request; no
  dynamic board (see `knowledge/llm-inference/prefix-cache-keep-first-message-static.md`).
- **Termination:** main and child turns end through `write_handoff`; bare assistant text
  triggers a corrective continuation.
- **Model catalog:** one `.dagi/model_config/{id}.yaml` per model (primary); inline `models:`
  in config.yaml still works as a fallback; file entries win. `cache_prompt` defaults to
  `true`; `thinking` must be set per model (no global default).
- **Pre-request budget guard:** `AgentLoop` estimates request size before each API call; if
  over `context_window - reserve_tokens`, it compacts automatically.
- **Retired (2026-09-27):** the wiki subagents (`[read,grep,find]` / `+[write,edit]`
  allowlists) no longer exist — the agent uses the wiki-query / wiki-add skills
  (2026-12-03: project wiki only; inline or via a subagent, the agent's choice).
