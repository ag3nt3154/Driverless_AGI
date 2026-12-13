# AGENTS.md

> Last updated: 2026-12-12 | [README](README.md) | [TODO](TODO.md) | [Task specs & plans](wiki/tasks/)

## Overview

Driverless AGI (dagi) is a Python agentic coding assistant with tool use, subagent delegation,
session persistence, and multi-UI support (TUI, PySide desktop, Telegram).
The message board is a standalone browser app; the desktop GUI shows a read-only feed and owns a
private throwaway board only while the configured central board is unavailable.
In the GUI, the main agent can also `spawn_agent` visible, steerable peer agents that take tasks
and report results over the board; typed subagents stay the headless/isolated path
([wiki](wiki/design/model-spawned-gui-peers.md)).
RPA scripts are written by the agent: it explores with `computer_use_*`, then writes ordinary Python
at `.dagi/rpa/<name>/script.py` on the `dagi_rpa` library and runs it with `rpa_run` (the only RPA tool).
The GUI Workflows rail reads their signatures and last run, then sends Run and Repair requests through
the active session. See the [RPA scripts design](wiki/design/rpa-scripts.md).

## Rules

- Feature requests use Dagi Workflow's [conventions](plugins/dagi-workflow/references/FR-CONVENTIONS.md)
  and [template](plugins/dagi-workflow/references/FR-TEMPLATE.md). Follow the bundled
  planning, implementation, PR and review skills. Use `origin/main` and include the FR
  ID in implementation commits. Only an independent reviewer may squash-merge verified
  async work autonomously. Ask before merging direct work.
- Knowledge goes to `wiki/` by type: `design/`, `decisions/`, `notes/` (facts, errors + fixes,
  gotchas), `todo/`; `requests/` holds feature requests; `tasks/` keeps older specs and plans.
- ESC / pause only pauses the targeted agent: no board posts, wake-ups, closes or cascades;
  only user-facing info/displays may be added ([wiki](wiki/decisions/esc-pause-only-pauses.md)).

### Behavioral guidelines

> Stable protocol/standards content — preserve verbatim across routine updates; only edit when
> the user gives an explicit standing behavioral instruction.

- **Calibrate to ambiguity:** high → ask clarifying questions first; medium → ask targeted
  questions, then proceed; low → verify quickly and proceed; trivial → trust user intent.
- **Before acting:** state assumptions; read before write (exports, immediate caller, shared
  utilities); assess downside and reversibility before risky changes.
- **During execution:** simplicity first — minimum code, nothing speculative; surgical scope,
  match conventions. NEVER create files unless necessary. NEVER commit secrets or .env files.
- **Verify invariants before shipping:** state ownership and consistency; feedback and
  observability; blast radius; timing and ordering; existing patterns; security risks.
- **After acting:** ground claims (mark or remove unsupported numbers); fail loud ("done" is
  wrong if anything was skipped silently); checkpoint what was done, verified, and left.
- **Tests** encode *why* behavior matters; a test that can't fail when logic changes is wrong.
- **Hard stops:** flag unclear state ownership, unknown blast radius, timing/race hazards,
  security issues, or significant complexity debt.
- **Errors:** fail fast with clear, actionable messages; never swallow exceptions silently.

## Commands & Environment

- Conda env: `dagi` (Python 3.14; created from `environment.yml`, plus `requirements-*.txt`
  groups). Already set up at `C:\Users\alexr\miniconda3\envs\dagi`, or on some machines at
  `C:\Users\alexr\anaconda3\envs\dagi` (use whichever exists; `conda env list` shows it). Use it for all
  scripts and installs (`DEFAULT_PYTHON_ENV`); never create another env or install into `base`.
- Install missing groups from the repo root: `python -m pip install -r requirements-core.txt`; add
  `-r requirements-gui.txt`, `-r requirements-tui.txt` or `-r requirements-tools.txt` as needed.
- For FRs, block if the designated environment is unavailable. Record necessary installs
  in Implementation. Keep shared verification commands portable across PowerShell and bash.
- Tests (default Verify for feature requests): `python -u -m pytest -q -p no:pytest-qt` with the
  `dagi` env's interpreter (`<env path>\python.exe`, e.g. `C:\Users\alexr\miniconda3\envs\dagi\python.exe` or
  `C:\Users\alexr\anaconda3\envs\dagi\python.exe`). GUI suite
  (`pyside_gui/tests`) only when a request touches the GUI and names it in its Verify.
  `conda run` fully buffers stdout when not on a TTY (looks like a hang) — call the env's
  interpreter directly with `-u`. pytest-qt must be disabled as `-p no:pytest-qt` (not `no:qt`).
  `testpaths = ["tests"]`: a bare run skips the GUI suite; also run `pyside_gui/tests` (unsandboxed).
- Hooks use `envs/dagi/python.exe` directly (`conda run` drops stdin).
- RPA desktop tests (`desktop` marker; real UI, global keyboard hook) are skipped unless
  `DAGI_DESKTOP_TESTS=1`; run them unsandboxed and only with the Admiral's consent.
- Qt (tests, ad-hoc probes) cannot load in the Claude Code sandbox — run unsandboxed. Ad-hoc
  scripts must `import pyside_gui` before any `PySide6` import (DLL bootstrap).

## Memory

- Project wiki: `wiki/` in this repo (layout above). Cross-project knowledge and the user profile
  stay in the shared wiki `G:\My Drive\black_grimoire\wiki\knowledge\`.
- [Shared skill plugins](wiki/design/skill-plugins.md) use native catalogs for Claude Code and Codex.
  Dagi activation is per checkout. See [Dagi Workflow installation and releases](plugins/dagi-workflow/README.md).
  Maintain the shared teaching skills `explain` and `q-me` in `plugins/dagi-workflow/skills/`.
  Use `wiki-add` as the single wiki-writing skill name in Dagi Workflow.
  Keep wiki search in `enter-workflow`. Use tags and follow links between entries.
- Offline PyTorch wheel requests and verified ZIP bundle: [Windows x64 / Python 3.13 reference](wiki/notes/pytorch-offline-windows-python313.md).
- Required checkpoints (see `enter-workflow`)
