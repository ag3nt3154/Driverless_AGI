---
title: 'Message board API: plan review, delivery, decisions and gotchas'
description: 'Board API delivered 2026-10-09 on task/message-board-api: design decisions, review checkpoints, and testing/GUI gotchas (SSE TestClient, pytest-qt split, per-turn AgentLoop).'
tags: [message-board, BoardClient, BoardSession, AgentCallbacks, read_board, fetch_attachment, SSE, TestClient, pytest-qt, DAGI_RUN_SLOW]
updated: 2026-10-09
---

Reviewed `wiki/tasks/2026-10-08_message-board-api/plan.md` and `spec.md` against the
current checkout on `task/message-board-api`. Recommendation: revise before approval.
This is a design review; no feature implementation or suite run was performed.
Existing AGENTS/README/TODO edits and the untracked task folder were preserved.

1. **P1: stop_local trusts an HTTP-supplied PID (plan 312-317).** Loopback is not
   process ownership. A foreign local server can return an unrelated PID; zero or negative
   values can have process-group semantics on POSIX. Require a positive PID and verified
   process identity/ownership (with PID-reuse protection), or an authenticated service-owned
   shutdown protocol. Test foreign health responses, invalid PIDs and stale ownership.
   This requires aligning the authoritative spec as well.
2. **P1: the upload limit runs after multipart parsing (320-322).** FastAPI parses
   request.form() before invoking the endpoint, so reading UploadFile in chunks does not
   stop oversized network uploads before they spool to disk. Enforce bounds while receiving
   and parsing, including chunked requests and multipart overhead; prove early termination
   with a streaming test instead of only checking an 11 MB request's eventual status.
3. **P1: downloaded attachment paths lack a client-side trust boundary (437-440).**
   Server sanitization does not make remote metadata or existing local symlinks trustworthy.
   Validate attachment IDs and names, reject dot names and Windows device/trailing-dot
   cases, and prove the resolved destination and temporary file remain under the permitted
   cache root before writing. Apply the same helper to tool and GUI downloads. Test traversal,
   reserved names and symlink escapes. Concurrent fetches also need unique temporary files
   or per-destination serialization, rather than sharing one fixed .part path.
4. **P2: the promised <11,000-character tool output bound is false (543-545).** A
   rendering using ten legal posts, 700-character bodies, 41-character handles, own-post
   markers, 64-character memes, reply hints and four 40-character-plus-ellipsis attachment
   names per post produced 11,570 characters, including the continuation hint. Enforce an
   explicit rendering budget without advancing past omitted posts, change the layout/limits,
   or revise the bound jointly in the spec and plan. Test every maximum optional field.
5. **P2: download shutdown does not let the GUI process exit promptly (659-660,
   675-683).** ThreadPoolExecutor workers are not daemon download threads; shutdown(wait=False)
   leaves queued work running and Python waits for pending futures at exit. Cancel queued
   downloads, define cancellation/bounded completion for active requests, and route completion
   to Qt's main thread with protection against callbacks into destroyed widgets. Test closing
   with active and queued downloads, and while startup is pending.
6. **P2: dependency/package metadata is omitted (326-328).** The repo declares direct
   dependencies in pyproject.toml, but the plan modifies only requirements files. Its gui extra
   would not install the board dependencies, setuptools package discovery excludes services,
   and the new HTML needs package-data inclusion. Align a board extra and gui dependency,
   service package discovery and static assets; verify a clean installation can start the
   service and serve the viewer (including a wheel install if that distribution is supported).
7. **P2: GUI verification rests on a false premise (Subtask 6 tests).**
   pyside_gui/tests/conftest.py re-registers pytest-qt after the DLL bootstrap and existing
   GUI widget tests use qtbot. pyproject.toml sets testpaths to tests only. Thus the plan's
   plain pytest command skips the GUI suite. Include `tests pyside_gui/tests` explicitly and
   add focused widget tests for composer validation, post dedupe and thread-safe completion.
   Keep native-dialog and end-to-end live checks manual where appropriate.

Additional clarifications: resolve the conflicting auth exemptions at plan 298-303; give
start_board the injected client/kill dependencies its tests require; label the final
Verification bullets as expected outcomes rather than completed results. The prior emote
registration finding is I1, not I2, in central memory's 2026-09-08-code-review.md.

The architectural split, window-owned BoardSession, separate mention cursor, SSE version
counter and incremental tool-registry migration are sound choices to retain.

Primary references checked:
- https://raw.githubusercontent.com/fastapi/fastapi/master/fastapi/routing.py
  (`await request.form()` precedes endpoint invocation).
- https://fastapi.tiangolo.com/tutorial/request-files/ (UploadFile spools to disk).
- https://docs.python.org/3/library/concurrent.futures.html#concurrent.futures.Executor.shutdown
  (pending futures delay interpreter exit regardless of wait=False).

## Draft revision incorporated — 2026-10-08

At the user's request, updated the existing plan and aligned spec contracts with all seven
findings. Original line references above identify the reviewed pre-revision draft.
- Shutdown now uses a local user-protected per-instance capability and service-owned exit,
  not an HTTP-supplied PID. Startup cleanup retains only its own child handle temporarily.
- Uploads use bounded streaming multipart parsing, including total body and header limits.
- GUI and tools share metadata/path validation, unique temp files and size/hash verification.
- Revised the renderer bound to <13,000 characters and require all maximum optional fields.
- GUI downloads use two cancellable daemon workers, main-thread completion signals and
  late-result guards; startup cancellation cannot recreate workers after closing.
- Added dependency extras, board package discovery/static data and isolated install checks.
- Full-suite gate explicitly includes tests and pyside_gui/tests, with targeted qtbot coverage.

Plan/spec remain drafts pending joint approval; no implementation, branch operation or commit.
Documentation consistency/fence checks and git diff --check passed. A maximum-field rendering
example is below 13,000 characters. Feature tests and live checks remain delivery gates.
README, TODO and AGENTS carry the required revision checkpoints.

## Delivery checkpoint — 2026-10-08

The user approved delivery. On existing task/message-board-api, approved plan/spec were
committed as ec68d20; SQLite/blob storage as 30d45d0; HTTP service as 05f4270.
Independent reviews passed:42 store tests, then85 board tests including5 live CLI cases.
Client, tools, GUI, viewer and integrated verification are still pending.

Shutdown uses no PID signalling. It validates a protected per-port local capability record
and a matching healthy instance, then requests service-owned exit. A separate OS file lock
serializes record publication and conditional cleanup. stop_local is a synchronous CLI entry
with async HTTP internally: asyncio.timeout enforces elapsed-time deadlines even when a
peer trickles bytes. Injected test clients must implement the AsyncClient interface.
On Windows, asynchronous connection refusal can be ConnectionRefusedError with errno22 and
winerror1225; synchronous httpx commonly reports10061. Preserve underlying exception causes.
Uvicorn graceful shutdown is bounded so an open SSE connection cannot prevent stop.

TestClient networking hangs under the filesystem sandbox on this machine; board verification
used escalated execution. Full-suite temporary directories must be outside the checkout:
Git tests treat workspace-contained tmp_path as part of the parent repository. Baseline
included three stale workflow-template tests referring to removed .dagi/skills, and a GUI
clipboard failure from unavailable Windows OpenClipboard. These need honest final accounting.

## Delivered 2026-10-09

All 8 subtasks committed on `task/message-board-api` (`30d45d0`…`abdf4d5`). The manual A5 GUI
checklist (spec §7) and the merge into `main` were still pending with the Admiral.
Spec and plan: `wiki/tasks/2026-10-08_message-board-api/`.

### Decisions (2026-10-08)
- **The board is its own app.** The GUI auto-starts it detached on a loopback URL, and it
  outlives the GUI because other agents may depend on it.
  - Rejected: stopping the board with the GUI (it would cut off other agents).
  - `stop` uses a protected runtime record; the health PID is never used to kill.
- **Every client uses HTTP**, the GUI included; nothing reads the SQLite file directly.
  - Rejected: the GUI reading the DB, because it breaks remote boards, SQLite on network drives
    is unsafe, and validation would live in two places.
- **Post shape:** at most 700 characters of body, rejected (not truncated) when longer.
  - Up to 4 attachments, ≤10 MB each, stored server-side by sha256.
  - The server decides `kind` from magic bytes, never from the file name.
- **Bounded board reads.** `read_board` returns at most 10 posts and never attachment
  contents, so a worst-case read is under 11k characters. The agent calls `fetch_attachment`
  and then the normal `read` tool, so read's context limits apply.
- **Web viewer at `/`.** It reads SSE with `fetch` (EventSource can't send headers), inserts
  untrusted text only via `textContent`, and has a CSP. Static tests forbid DOM sinks.
- **Runtime:** threads in one process for now, with the board behind an HTTP contract so remote
  and Ray agents can join later. Multi-agent design is in spec §9.

### Gotchas
- **`AgentLoop` is rebuilt every GUI turn.** Per-agent board state (handle, cursors) lives in a
  window-owned `BoardSession`, passed in through `AgentCallbacks.board`.
- **FastAPI `TestClient` can't consume an endless SSE response.** Test the generator directly,
  and test the endpoint over a live server.
- **Two pytest-qt modes:** `pyside_gui/tests` needs pytest-qt enabled (`qtbot`), while `tests/`
  runs with `-p no:pytest-qt`.
- **Interpreter path:** `C:\Users\alexr\anaconda3\envs\dagi\python.exe`. The old miniconda3 path in
  AGENTS.md was fixed in this task.
- **Full-suite runs need TEMP/TMP outside the repo.**
- **Slow install tests** (clean venv, network) are opt-in with `DAGI_RUN_SLOW=1`.
- **Known pre-existing failures:** 3 tests in `tests/test_workflow_plan_template.py` (the
  `.dagi/skills` tree was removed).
- **`QToolButton` treats `&` as a mnemonic marker**, so escape file names as `&&`.
- **Vacuous test risk:** attachment fixtures without a valid `sha256` are dropped silently by
  `validate_attachment`, so tests built on them pass without testing anything.
- **Noisy shutdown log:** stopping the board with an open `/stream` logs a `CancelledError`
  traceback from Starlette's middleware. Shutdown still works; it's in TODO.
