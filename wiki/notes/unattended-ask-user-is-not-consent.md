---
title: 'The default ask_user answer is not consent: approval gates use can_ask_person'
description: 'Bug found 2026-12-07 in the 2048 RPA test: the CLI had no on_ask_user, so the AgentCallbacks default (recommended or first option) approved app permission, sensitive clicks, rpa_run confirms and rpa_patch. Fixed with unattended_ask_user + can_ask_person and a TTY prompt in the CLI.'
tags: [ask_user, on_ask_user, approval, SafetyGate, rpa_run, rpa_patch, cli, log_callbacks, unattended_ask_user, can_ask_person]
updated: 2026-12-07
---
# The default ask_user answer is not consent

## Error

`python main.py "<task>"` (CLI) used `build_cli_callbacks`, which set no `on_ask_user`. The
`AgentCallbacks` default returned the recommended option, else `options[0]`. Approval questions
put the allow label first, so in the CLI:

- `SafetyGate.check_app` answered "Allow" (dagi got control of Firefox with no question),
- `SafetyGate.check_action` answered "Allow once" for sensitive clicks (Send, Delete …),
- `rpa_run` confirm lines answered "Allow once",
- `rpa_patch` answered "Apply patch".

The gates checked only that a callback *exists* (`_ask_wrapper`, `_run._can_ask`).

## Fix

- `agent/_loop_config.py`: `unattended_ask_user` (the old default, marked `.unattended = True`)
  and `can_ask_person(callbacks)`. `AgentCallbacks.on_ask_user` and `agent.tools._default_ask_user`
  use it.
- Gates use `can_ask_person`: `tools/ui/_session._ask_wrapper`, `tools/rpa/_run._can_ask`
  (also guards `rpa_patch`).
- CLI: `_stdin_ask_user` when stdin is a TTY (number = option, text = answer, EOF = "").
  Without a TTY the unattended default stays, so the gates deny.

## Gotchas

- On Windows, stdin redirected from `NUL` reports `isatty() == True`; the prompt then reads EOF
  and returns "", which every gate denies. A pipe is not a TTY.
- Scheduler and benchmark callbacks answer "Proceed with your best judgment"; `is_allow_answer`
  rejects it, so they deny too.
- Rule: a new approval gate must check `can_ask_person`, not `on_ask_user is not None`.
- So computer use / RPA needs a person: run such tests from the GUI, the TUI or a CLI in a terminal.
