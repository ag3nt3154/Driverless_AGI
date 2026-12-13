---
title: 'RPA replay artifact: standalone parameterized Python script (supersedes D1 YAML workflow)'
description: 'Decision 2026-11-30: recordings generate standalone script.py files with typed run() args + argparse, embedding the locator ladder and safety gates as an inline helper block; YAML workflows, interpreter and approval are removed after a one-time migration; repair is a model-proposed diff approved in chat.'
tags: [rpa, D1, script.py, standalone, approval, repair, migrate, decision]
updated: 2026-12-13
---
> **Superseded 2026-12-13** by [rpa-agent-authored-scripts](rpa-agent-authored-scripts.md): the agent writes scripts on the `dagi_rpa` library; no generator, provenance, approval or standalone rule.

## Decision (Admiral, 2026-11-30)

- **Artifact:** a standalone Python script replaces `workflow.yaml` + interpreter. No dagi import
  at run time; dagi embeds the locator ladder (halt on ambiguity) and safety gates in the script
  itself where needed, as an inline, generated helper block from tested templates.
- **Authoring:** deterministic generator from the recorded trace, then the model may refactor
  (args, loops, branches) — new locators only from observed elements (checked).
- **Arguments:** typed keyword parameters of `run()`, argparse CLI built from the signature;
  `rpa_run` passes the same values. Secrets from env only.
- **Approval:** none. Scripts run as they are; sensitive calls ask via in-script `confirm()`.
- **Repair:** on halt, the agent proposes a unified diff (locator-checked); Admiral approves it.
- **Migration:** one-time `python -m rpa migrate` converts existing YAML workflows, then YAML
  support is removed.

## Why

The Admiral wants scripts that run and read like ordinary Python with arguments. D1's objection
(resolver and checks duplicated per script) is answered by generating the same helpers from one
tested template set instead of hand-written per-script logic.

## Consequences

- A helper fix reaches old scripts only when they are regenerated (template version in header).
- Without approval, an edited script runs unchecked by hand; `rpa_run` warns on locators outside
  provenance. Unattended runs with sensitive steps deny unless run with `--confirm allow`.

Design: [rpa-scripts](../design/rpa-scripts.md).
