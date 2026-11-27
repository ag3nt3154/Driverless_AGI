---
title: 'Duplicate AGENTS.md injection fixed with single-source prompt assembly (2026-10-02)'
description: 'dagi injected AGENTS.md twice when self-hosting; prompt_sections() now dedupes by resolved path and feeds both the system string and system_parts. Commit 039ce94.'
tags: [AGENTS.md, prompt_sections, build_preamble, deduplication, system_parts, cache-prefix, resolved-path]
updated: 2026-10-02
---
Fixed and committed on `main` as `039ce94` (2026-10-02) — bounded task, no branch.

## Defect
`agent/_system_prompt.py` built the persona/context layer twice and deduped nothing.
`build_preamble` looped `[dagi_root / "AGENTS.md", config.project_path / "AGENTS.md"]` and
`assemble_system_string` built `system_parts` from the same two paths separately. Self-hosting
dagi (`dagi_root == project_path`) therefore injected the identical file twice.

Measured on this repo before the fix:

```
prompt_sections-equivalent (build_preamble) → preamble chars 9278, "# AGENTS.md" headings = 2
_system_breakdown(repo, repo) → {'sys-prompt': 1293, 'dagi/ag': 1057, 'proj/ag': 1057}
```

4,235 chars (~16%) of every request header was a byte-identical copy, persisted in every
`request/header` event, plus one file billed to two sidebar rows summed into Total.
(`_toks` divides *decoded* characters, so the 4,327-byte AGENTS.md reads as 1,057, not 1,081.)

## Decision
- **Dedupe by resolved path**, first-wins; both files still injected when the roots genuinely
  differ. Rejected: project-precedence override (project AGENTS.md replacing dagi's, the model
  used by `load_soul`/`load_main_system_prompt`) — it would silently drop dagi's conventions in
  every real project; and dagi-copy-dropped-entirely.
- **Single-source assembly**: `prompt_sections(config, dagi_root) -> list[(label, text)]` now
  feeds both the model-facing `system` string and `system_parts`. `build_preamble` was deleted
  (its only production caller was `assemble_system_string`). Rejected: the minimal two-site
  dedupe patch, which left two independently-built lists that had already drifted — the
  benchmark `system_prompt_preamble` reached the model but never appeared in `system_parts`.
- **Sidebar row = `0`**, not `None`/`~`, when both paths resolve to one file: a `0` flows through
  `sys_parts.get(key, 0)` and `sum(values)` in both frontends with no UI change. Rejected
  `None`/`~` (would have required touching `tui/sidebar.py` and `pyside_gui/right_sidebar.py`).

After: preamble 9,278 → 5,043 chars with one `# AGENTS.md` heading; `proj/ag` 1,057 → 0;
`sys-prompt` and `dagi/ag` unchanged.

## Verification
RED then GREEN with `tests/test_system_prompt.py` + new `tests/tui/test_system_breakdown.py`
(2 failed/9 passed → 11 passed; `assert 2 == 1` on the doubled marker, `assert 100 == 0` on
`proj/ag`), then 142 passed across the focused set including `test_agent_loop.py`,
`test_session_log_shadow.py`, `test_subagent_main.py`. Independent `review_work` PASS, including
sensitivity simulations (injecting a duplicate, and over-deduping) to prove the tests can fail.
Byte-identity of the distinct-roots assembly against a reconstruction of the pre-fix algorithm
was confirmed.

## Consequences and non-goals
- First system message bytes changed: each live session pays one cold cache prefix, then sends
  ~4.2 KB less per request. Supersedes the still-present-tense claim at
  `dsh-report-summary.md:129` and row 339 of the 2026-10-02 session-log review.
- `system_parts` now gains a `"Preamble"` entry when `config.system_prompt_preamble` is set.
  It has no production consumer; `tests/test_subagent_main.py:979` asserts `parts[-1]` only.
- Historical session logs keep their duplicate copies; nothing was rewritten.
- Not fixed (deliberate): the sidebar's dead `dagi_root/"soul.md"` read and ignored project
  `.dagi/prompts/main_system.md` override; symlinked/junction AGENTS.md roots are untested.
  See `todo/dagi-sidebar-system-prompt-accounting-gaps.md`.
