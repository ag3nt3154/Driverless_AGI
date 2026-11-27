---
title: driverless_agi
description: 'DAGI overview: self-hosted Plan-Act-Observe coding agent on OpenAI-compatible APIs, file-per-module tools, _path_guard sandboxing, context compaction; open markitdown/output-filter tasks'
tags: [driverless-agi, dagi, coding-agent, openai-compatible, _path_guard.py, markitdown, tool-output filter, compaction, harbor]
updated: 2026-06-29
---
# driverless_agi

> Repo: https://github.com/ag3nt3154/Driverless_AGI

## Overview

`driverless_agi` (DAGI) is a minimal, self-hosted autonomous coding agent. Given a task it
runs a **Plan → Act → Observe → Repeat** loop — planning, calling tools, reading results, and
iterating until the task is done. It ships with a Rich interactive CLI/TUI and works against any
OpenAI-compatible API, so it can run fully offline against local models. Primary language is
Python.

## Goals

- Be a customizable, self-hosted alternative to hosted coding agents.
- Support extended autonomous sessions via automatic context compaction (Pi-style
  summarization) so the loop can continue without losing state.
- Provide a persistent memory wiki with retrieval so the agent accumulates knowledge across runs.

## Architecture / Structure

- **Entry points** — `main.py` (single-shot), `cli.py` (REPL), `tui.py` (interactive Rich UI).
- **`/agent/`** — core loop, config loader, memory retrieval, session tracking.
- **`/tools/`** — built-in tools, one Python module per tool (e.g. `read.py`, `write.py`,
  `edit.py`, `bash.py`, `grep.py`, `find.py`, `web_fetch.py`, `web_search.py`, `skill.py`,
  `spawn_subagent.py`). Underscore-prefixed files (`_path_guard.py`, `_plan_parser.py`,
  `_subagent_runner.py`) are internal helpers. New capabilities are added as new tool modules
  following this convention.
- **`/.dagi/`** — prompts, skills, workflows, the memory wiki, and logs.
- **`/benchmarks/`** — Harbor Framework terminal-benchmark adapter.
- **`/projects/`, `/tests/`, `/docs/`** — project examples, tests, docs.
- **`/archive/`** — deprecated Streamlit and NiceGUI UIs.
- Config via `config.yaml` (from `config.example.yaml`); API keys in gitignored `.env`.

## Key Decisions

- Tools are file-per-module under `/tools/`, registered via the tools package — the natural
  extension point for new capabilities.
- OpenAI-compatible API surface is the integration boundary, keeping the harness model-agnostic.
- Project-scoped file access with sandboxing (`_path_guard.py`).

## Known Issues

- _TBD — capture as they surface._

## Open Tasks

- Integrate `markitdown` as a tool so the agent can read Office documents (`.pptx`, `.docx`,
  `.xlsx`, …). See [[user-todo#TODO-001]].
- Add a tool-output filter before context entry (spill-to-file + truncate above a token
  threshold; single hook for other context-reduction strategies). See [[user-todo#TODO-007]].
