---
title: 'RPA scripts are written by the agent as ordinary Python (supersedes record -> generate)'
description: 'Decision 2026-12-13: the agent explores with computer_use_*, then writes script.py itself with write/edit; no trace, generator, provenance, check or patch approval; helpers become the importable dagi_rpa library; the Admiral tests the script.'
tags: [rpa, script.py, agent-authored, dagi_rpa, provenance, rpa_patch, rpa_save, rpa_record, decision, G1, G2, G3, G5]
updated: 2026-12-13
---
## Decision (Admiral, 2026-12-13)

Supersedes [rpa-standalone-python-scripts](rpa-standalone-python-scripts.md) (2026-11-30) in its
authoring, approval, standalone and migration parts. The runtime parts stay: the locator ladder that halts
on ambiguity, the runtime `confirm()` on sensitive acts, env-only secrets, the desktop lock, halt evidence
and the exit codes.

- **Authoring:** the agent explores the app with `computer_use_*` (it reruns, inspects different elements and
  looks at screenshots), then *writes* `.dagi/rpa/<name>/script.py` with ordinary `write`/`edit`. An RPA script is
  the same as any other script. It may import anything (ML models, string handling, files, network). Its one special
  part is that it drives app UIs through `ctx`.
- **No provenance, no check, no approval before write.** The Admiral tests the script. `rpa_record`, `rpa_save`,
  `rpa_patch`, `rpa_repair` and all of `rpa/scriptgen/` are removed.
- **Helpers:** an importable library `dagi_rpa` (`from dagi_rpa import Ctx, main`), not an embedded block.
- **Kept gates:** runtime `confirm()` on sensitive acts (also by element name). `--confirm allow` is refused unless a
  person typed it at a real TTY, so `rpa_run` (the chat confirm bridge) is the only unattended path for sensitive acts.
- **Locators:** taken from `computer_use_inspect_window` outlines, not from screenshots (guidance, not enforced).
  New: `ctx.text`, the label-relative rung `after`, and the fallback `name_re`.
- **Existing scripts:** deleted (M3). They were test scripts (`play_2048`, `s2-check*`).
- **G5:** fix the retry that repeats an act that was already sent.

## Why

- Recording put trial-and-error acts into the script (G2: 2048 gave 2,144 lines and 160 clicks). It saved
  scripts with no review (G1). Its provenance held only acted locators, so read-only elements could not be used (G3).
  An agent that writes code removes all three problems at the source.
- Provenance and the import/call check did not protect against a misled live agent: dagi's agent already has `bash`,
  `code` and `write` with no permission layer. Their only value was to keep scripts limited to UI work, and the Admiral
  wants scripts that also do data and ML work.
- Once scripts need ML environments, "standalone, no dagi import" has no value. A library gives fixes to all scripts
  at once and keeps the helpers out of the agent's edits without a marker check.

## Rejected options

- Provenance from all inspected elements (option A, briefly agreed): rejected when provenance was scrapped. It would
  also have kept private screen text (mail subjects, customer names) in `provenance.json`.
- Approval in chat before each write, and draft-only runs with a stricter check: rejected. They block the
  write -> run -> fix loop, and the Admiral tests by running.
- Import/call restrictions as refusal or warning: rejected (see Why).
- Converting old scripts (M1) or keeping both kinds (M2): rejected for M3.

## Consequences

- A guessed locator that matches exactly one *wrong* element is not caught before a run. Only the Admiral's test
  run catches it. A wrong locator that matches nothing or more than one element still halts.
- A library change can break every script. `Ctx` needs a stable API and tests.
- A script that a person runs by hand with `--confirm allow` at a TTY runs sensitive acts with no further ask.

Design: [rpa-scripts](../design/rpa-scripts.md).
