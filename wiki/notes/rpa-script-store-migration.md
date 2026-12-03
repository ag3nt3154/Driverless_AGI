---
title: 'RPA script store and legacy migration'
description: 'The migration command owns the YAML reader, and the Workflows sidebar can read script metadata without importing scripts.'
tags: [rpa, migration, script.py, WorkflowStore, FR-0008]
updated: 2026-12-02
---

`python -m rpa migrate` reads legacy YAML through `rpa/scriptgen/_legacy_yaml.py` and
keeps the input as `workflow.yaml.bak`. Migration tests run generated scripts against a
fake UI and check the expected actions directly.

`rpa.api.workflow_detail` parses the top-level `run()` signature with `ast`. It reads
the last recorded outcome from `state.json`, including the legacy `at` timestamp and the
`time` field written by `rpa_run`. The sidebar's temporary lifecycle fields route saved
scripts to Run and halted scripts to Repair. FR-0008 can remove those fields when it
updates the sidebar.
