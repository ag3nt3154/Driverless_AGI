---
title: 'Kaggle iteration engine (campaign package): decisions and status'
description: 'Implemented and merged 2026-10-02 (main d4889dc1): one supervised trial per trigger, engine-side scoring with tamper detection, Prefect in a separate env. Open P1: R1.'
tags: [iteration-engine, campaign, kaggle, prefect, finalize_trial, evaluate.py, logs.json, evaluator_modified, rescore]
updated: 2026-10-02
---
# Kaggle iteration engine (campaign package): decisions and status

**Status (2026-10-02, revised):** the Admiral decided the engine should be an
**agent-agnostic separate project**, so dagi must contain no iteration-engine code. The
merge into dagi `main` was undone; dagi `main` is `eb872d17`. The full implementation
lives only on dagi branch `task/iteration-engine` (`6917b131`), and the Admiral is moving
it to a new repo.
- When porting: the dagi coupling is `finalize_trial` (`tools/finalize_trial/`),
  `AgentConfig.campaign_trial`, `main.py --campaign-trial`, and the engine's
  `dagi_launcher`/`build_agent_command`. An agent-agnostic design needs a pluggable
  launcher and a non-dagi "finalize" signal, for example the agent writing `trial.json`
  itself or the CLI exiting with a marker.
- Earlier status: implemented and verified; the full suite gave 1566 passed, plus the
  pre-existing `test_real_docx` failure.
- Spec: `wiki/tasks/2026-10-01_iteration-engine/spec.md` (v2.2).
- Plan: `wiki/tasks/2026-10-01_iteration-engine/plan.md`, which includes every
  review-and-repair cycle.
- User docs: `docs/campaign.md`.

## What it is
- `python -m campaign {init,run,status,rescore} <competition_dir>`. One trigger runs one
  trial; the engine never starts the next one itself.
- dagi side: the `finalize_trial(slug)` tool (registered only when
  `AgentConfig.campaign_trial is True`) and `main.py --campaign-trial`.
- `campaign/prefect_flow.py` runs in its own `prefect` conda env and calls the CLI.

## Decisions (2026-10-01; they supersede the v1 checkpoint)
- **D1:** the agent's `run.py` handoff is replaced by `finalize_trial` + END_TURN. The
  supervisor then runs `inference.py` and the user's `evaluate.py` itself. The v1 design
  deadlocked (dagi blocked waiting on run.py, run.py waiting for dagi) and could not be
  made tamper-resistant.
- **D2:** dagi runs as a Job-Object-contained subprocess, not an in-process thread
  (thread timeouts cannot kill). This resolved Q25: one shared supervisor serves every
  trigger.
- **D3:** `current_trial` is derived state, rebuilt from history at the start and end of
  each run. With an atomic `logs.json` and partial→rename archives, no transaction log is
  needed (Q27).
- **D4:** the incumbent is derived by scanning `logs.json`, honouring `min_improvement`.
  Ties keep the earlier trial.
- **D5:** holdout is recorded, never gating.
- **D6:** no `logs.md`: the `status` command plus a generated `TRIAL_CONTEXT.md` cover it
  (Q28/Q29).
- **D7:** the lockfile never guesses staleness (on Windows `os.kill(pid, 0)` terminates
  the process). Recovery is `--force-unlock`.
- **D8:** Prefect over extending `scheduler/`; Prefect lives in its own env.
- **Q26:** no dagi GUI; manual runs use the CLI or Prefect's "Run" button.
- **Evaluator fingerprint:** every top-level `*.py` in the root, plus labels, plus
  direction. It is re-checked after the agent and after inference, and the evaluator
  runs with a fresh `PYTHONPYCACHEPREFIX`. Rescore trusts only the fingerprint taken at
  its start and aborts on tampering. Details:
  [[knowledge/llm-agents/agent-supervisor-integrity-traps-windows]].

## Open (as of 2026-10-02; tracked in the repo's TODO.md)
- **P1 R1:** tampering during the holdout pass is swallowed by `_holdout_if_better`, so
  the trial can still be accepted. The Admiral chose to merge first and fix later.
- A live smoke test with a real model and the Prefect serve/UI-run/cancel check have not
  been run. Unverified: the flow is defined in local scope, and `campaign/` sits on
  `sys.path`.
- The 2026-10-02 Codex automation review (R2–R7) is recorded in TODO.md. R2 (two END_TURN
  results in one batch) matters more now that `finalize_trial` exists.
- Residual risks accepted for v1:
  - bash can read labels and write engine code;
  - site-packages and root package-dir/sourceless `.pyc` shadowing are not detected;
  - an engine killed mid-agent-stage does not count the attempt.

  The v2 answer is real isolation (a separate OS user or a container).
- Deferred: holdout-gated acceptance, artifact pruning, tree-search modes (see
  [[projects/tree-search-auto-research-loop/context]]), file-tool read access to `data/`.
