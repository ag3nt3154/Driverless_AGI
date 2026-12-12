---
title: 'Windows Git fails after full environment restoration in Python tests'
description: 'Limit test changes to specific variables. Restoring an entire mapping can drop empty Git values from the native environment.'
tags: [Windows, pytest, git, GIT_CONFIG_VALUE_0, monkeypatch]
updated: 2026-12-12
---

Running the configuration tests before tests/test_git_branch.py reproduced this
error in a Git subprocess on Windows with Python 3.14.

```
error: missing config value GIT_CONFIG_VALUE_0
fatal: unable to parse command-line config
```

## Cause

The launcher supplied indexed Git settings with empty values. Even an empty
`patch.dict(os.environ, {})` restored the whole mapping on exit. Python retained
the empty value, but a subprocess inheriting the native environment lost it.
The Git tests passed when run alone.

## Fix

Use `monkeypatch.setenv` for individual test keys. When exercising the
[workflow claims](../../plugins/dagi-workflow/references/FR-CONVENTIONS.md), pass `env=os.environ.copy()`
to preserve empty settings. Recheck with the configuration tests before Git tests.
