---
title: 'DAGI: Configuration Introspection (`--dump-config`)'
description: 'Todo: add --dump-config to DAGI main.py printing effective merged config, tools stripped by allowlist, subagent types, system-prompt inputs; JSON and text modes'
tags: [dagi, --dump-config, config_loader.py, config.yaml, tools allowlist, config merge, cli, dsh report]
updated: 2026-08-16
---
Related: [dsh-report-summary](../notes/dsh-report-summary.md)

# DAGI: Configuration Introspection (`--dump-config`)

> Priority: **medium** — quality-of-life for debugging silent tool stripping
> and config merge issues.
> Source: DSH report §11.4, §13.7 (2026-08-15).

## Problem

DAGI's configuration merges `config.yaml` (root) with `.dagi/config.yaml`
(per-project) in `config_loader.py`. The `tools:` allowlist silently strips
any tool not listed — including auto-discovered subagent spawn tools. There
is no way to see the effective merged result without reading the code.

## Deliverables

- [ ] Add `--dump-config` flag to `main.py` CLI.
- [ ] Output includes:
  - Provider, model, stream, max_continuations.
  - System prompt inputs: AGENTS.md path + exists/lines, soul path, wiki
    index path, plan path + empty/populated.
  - Tools: full registered list, allowlist filter, effective list (marking
    stripped tools with reason).
  - Subagent types: name, model_tier, tool count, agents_md source.
  - Sandbox, persistence directory, memory root.
  - `DEFAULT_PYTHON_ENV` value.
- [ ] Machine-readable (JSON) and human-readable (formatted text) output
  modes.
- [ ] Exits after printing — does not start the agent loop.

## Acceptance Criteria

- `python main.py --dump-config` prints the effective configuration and exits.
- Stripped tools are visibly marked with "not in allowlist".
- Per-project overrides are shown as delta from root config.

## Dependencies

- None.

## Estimated Effort

Small — read config, format, print. No architectural changes.
