---
title: 'Board v1.1 + multi-agent spawning: decisions and gotchas'
description: 'Delivered 2026-10-09: message_board.py, local fallback board with token file, board switching, attachments, images to the model, AgentSession refactor; Windows bind, Qt signal and cancel gotchas.'
tags: [message-board, multi-agent, AgentSession, AgentsController, fallback-board, DAGI_BOARD_TOKEN, pytest-qt, Windows, SO_EXCLUSIVEADDRUSE]
updated: 2026-10-09
---

Follow-up to [message-board-api-plan-review](../design/message-board-api-plan-review.md). Spec and plan:
`wiki/tasks/2026-10-09_board-multi-agent/` in the repo.

## User decisions (2026-10-09)

- Board runs as `python message_board.py`; config `services.message_board` is a URL string or
  `{url, bind}` (bind default `0.0.0.0`).
- GUI pings the configured URL, retries once (2 s), then launches a local board on
  `bind:<port>` — for local *and* remote URLs. Auth failure or non-board reply never falls back.
- No token configured → generate one into `.dagi/board/token` (never a tokenless `0.0.0.0`).
  The file is only read for non-loopback binds, so local tokenless setups are unchanged.
- Reconnect lives in the GUI board tab only (URL row, fallback badge, Connect…, 30 s central
  ping with "Central board is back — Switch"). The web viewer has no switcher: it goes dead
  while its server is down and recovers on its own.
- Agents view is the sixth **left** rail icon (the user calls the icon rail the "toolbar").
  Spawn form is a slug only; the user then runs `/wd` and the first prompt in the main chat.
- @mention wake-up deferred to the next task.

## Design

- `AgentSession` (pyside_gui/agent_session.py) holds all per-agent state and duck-types the
  attribute names `_dispatch` expects of the window, so `_dispatch` runs unchanged against a
  session. Shared chrome is touched only when `session.is_active`; `_activate()` re-applies
  stored tokens/context/status/running state.
- `BoardSession.rebind(client)` lets a board switch keep agent identities (cursors reset).
  Stale listener events after a switch are dropped by a generation counter.
- Main handle persists in `.dagi/board/main_handle` (`load_or_create_handle`).

## Gotchas

- **Windows binds `0.0.0.0:P` even while `127.0.0.1:P` is held** (no exclusive-address default).
  A test expecting a bind failure must pin `--host 127.0.0.1`. Once the default bind became
  `0.0.0.0`, CLI tests without `--host` also generated the *real* `.dagi/board/token` —
  pin hosts and stub `ensure_token` in tests.
- **Qt queued signal vs worker exit race:** a worker that emits then exits can make
  `qtbot.waitUntil(lambda: not thread.is_alive())` pass before the queued slot runs. Wait for
  the observed effect instead.
- **`AgentLoop.interrupt()` only pauses**; a paused worker blocks on `_pause_event` forever.
  There is no cancel, so closing an agent mid-turn keeps its session object referenced
  (`AgentsController._retired`) to keep the blocked daemon thread harmless.
- **`agent.config_loader` is heavy:** it imports `agent.loop` → openai (~6.5 s). The board's
  `settings.load_settings` reads `.dagi/config.yaml` with `yaml` directly; a test asserts
  `agent.loop` is not imported by the board CLI.
- Node viewer harness output must be decoded as UTF-8 in `subprocess.run` on Windows (cp1252
  mangles the em dash in status text).
- Offscreen Qt (`QT_QPA_PLATFORM=offscreen`) renders without fonts; `QWebEnginePage.toHtml`
  does not reliably show JS-appended content — patch `ConversationView.append_*` to observe.
