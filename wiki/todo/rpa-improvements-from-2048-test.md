---
title: 'RPA improvement ideas from the 2048 test (2026-12-07): perception, batching, script read helpers'
description: 'Ten ideas, ranked: observe= after act, batched actions, ctx.text/has_text, rpa_watch provenance, name_contains rung, explore vs procedure, pending approvals, reasoning logs, image probe, computer_use in code.'
tags: [rpa, computer_use_interact_with_window, observe, diff, has_text, provenance, rpa_watch, name_contains, rpa_patch, 2048]
updated: 2026-12-13
---
# RPA improvement ideas from the 2048 test

Status (2026-12-13): items 3, 5 and 6 are in the agreed [agent-authored design](../design/rpa-scripts.md); item 4 is obsolete (no provenance); item 7 is obsolete (no patch approval). Other items: ideas only, not planned. The Admiral will decide later. Recommended start: items 1–3 as
one `plan-features` set (3 independent FRs, different files), then repeat the 2048 test from the
GUI with a clear "until Game over" prompt and compare calls per move and the final tile.

## The test (2026-12-07)

dagi (`deepseek-flash`, CLI) played a local 2048 page in Firefox with `rpa_record` +
`computer_use_*`, then `rpa_save` and a self-play diff via `rpa_patch`. Result: 129 moves, best
tile 128, score 1288, game not over; a 2,144-line straight-line script (160 clicks); the self-play
diff was refused (`locator_not_in_provenance` for `{"css": "#status:not(:empty)"}`). It also found
the approval bug fixed in 78663a88 — see
[unattended-ask-user-is-not-consent](../notes/unattended-ask-user-is-not-consent.md).

Why dagi stopped: the prompt said "until game over" in the goal but "at least 30 moves" in the
step; one or two tool calls per move grew the context to ~59k tokens; at move 129 the board had
opened up again. Its reasoning (in `session_end.raw_messages[].reasoning_content`) said so.

## Tier 1 — what the test exposed

1. **`observe` after an act.** `computer_use_interact_with_window(observe=diff|outline|screenshot|both)`,
   default `diff`. A cut diff must say so (`… N more changes not shown`); today `rpa/observe.py`
   cuts at `_MAX_DIFF_LINES` = 15 with no marker, and dagi built a wrong board from it.
   The 15-line diff came from the RPA computer-use plan, Subtask 4
   (`wiki/tasks/2026-10-10_rpa-computer-use/plan.md`), to save tokens on forms.
2. **Several actions in one call**, one observation at the end; and `key` with no target in a
   browser tab (sent to the document). dagi had to send arrow keys "to the Down button".
3. **Script read helpers** in `rpa/scriptgen/templates/core.py`: `ctx.text(root, locators)`,
   `ctx.has_text(root, "…") -> bool`, maybe `ctx.outline(root)`. Today a script can act but not
   read, so self-play is only a fixed key cycle. `ctx.wait_text` halts on timeout, so a loop must
   catch `Halt` to use it as a check.

## Tier 2 — recording and provenance

4. **`rpa_watch(obs, index, label)`** during recording: put a locator into provenance for an
   element that is read, not clicked (the status line). Elements with no name cannot be passed as
   `{obs, index}` in `new_locators` today.
5. **Partial-name rung**, e.g. `{"aria": {"role": "status", "name_contains": "Game over"}}`, for
   names with scores, dates or counts in them (`match_aria` is exact today).
6. **Separate exploring from the procedure**: `rpa_record` pause/resume, or the generator folds
   repeated acts into a loop. Trial-and-error must not go into the script.

## Tier 3 — operations and trust

7. **Approvals that wait for a person**: a headless run writes `pending/<ts>.diff`; the GUI
   Workflows view shows "1 patch waits for approval". (Headless runs now deny all approvals.)
8. **Reasoning visible by default**: write `[thinking]` to the log file always (`--verbose`
   only for stdout); a small `python -m agent.logs show <session>` that prints reasoning next to
   each tool call.
9. **Image probe**: `deepseek-flash.yaml` says `supports_images: true`, but it was not verified
   that DeepSeek reads screenshots. A startup probe with a known word in a test image.
10. **`computer_use_*` inside the `code` tool**, so the agent can write its own short loops
    while it explores; the gates still apply because the tools call `SafetyGate` themselves.

## Theme

The design is strong on trust (provenance gate, confirm gates, desktop lock) and weak on
perception (diffs, no read helpers, provenance only for clicked elements). Items 1, 3, 4 and 5
fix perception without weakening trust. Items 2 and 10 cut the main cost: one model call per UI
action, which matters for repeated tasks.
