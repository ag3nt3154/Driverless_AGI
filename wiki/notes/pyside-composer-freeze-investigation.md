---
title: 'DAGI GUI freezes while typing during an agent run'
description: 'Investigation only: Windows AppHang records confirmed; 6000-character typing and streaming probes pass; root cause unknown, capture stacks during real hang.'
tags: [pyside_gui, PromptInput, composer, AppHangB1, documentSizeChanged, QtWebEngine, freeze]
updated: 2026-10-09
---
Admiral reports longer drafts while the agent runs can freeze the whole window,
including the running display; Windows says Not responding. Explicit scope:
investigate and report before fixing. No fix or diagnostic instrumentation authorized
or implemented in this task.

Windows Application Hang 1002 events for miniconda3/envs/dagi/python.exe:
- 2026-10-08 20:17:24 Singapore; report e82c6c60-5ccf-40d4-82ab-862dd86dbf85.
- 2026-10-09 21:54:56 Singapore; report d24c58b5-6c85-4269-8ba8-53df7e02e396.
The inspected WER archives only contain Report.wer, no thread-stack dump. Paths match
the DAGI environment but do not identify a source line. Worker log ends with an agent
run starting at 21:42:53, without completion; this is not proof of where it blocked.

Two offscreen probes completed: 6000 individual character insertions in PromptInput,
and 6000 characters via QTest.keyClicks beside a real ConversationView receiving
synthetic answer deltas every 5ms from a thread. No real model/tool workload or long
history tested. Composer/paste-card baseline: 25 passed in 2.62s outside sandbox.
Sandbox pytest failed setup due to temp-directory access; not application failures.

The combined offscreen probe emitted Qt/Chromium GPU errors but kept responding.
The sandboxed WebEngine probe crashed in Qt6WebEngineCore.dll (0x80000003) at 21:57:40;
that crash is a probe artifact, distinct from the earlier actual hang. Do not use it
as evidence that graphics caused the user's freeze.

Whole-window freezing is consistent with GUI event-loop blockage/starvation. Candidates
requiring measurement: direct documentSizeChanged -> _fit_editor -> resize;
answer display updates; synchronous active-plan file reads every two seconds on GUI
thread. None established as the cause. Expired ask_user submission-sink bugs do not
match freezing while typing.

Next investigation: capture main/worker stacks during the actual hang. Consider an
opt-in diagnostic launcher with GUI heartbeat and independent watchdog; native waits
may need a Windows process dump. Preserve draft privacy in metadata. No speculative fix.

Full report: C:/Users/alexr/Driverless_AGI/_GUI_FREEZE_INVESTIGATION_2026-10-09.md.
Verified local named dagi environment is C:/Users/alexr/miniconda3/envs/dagi/python.exe;
the previously documented anaconda3 path is absent. AGENTS.md command corrected.

Follow-up (2026-10-09): Admiral clarifies the freeze is intermittent, and closing the
current window then opening a new instance usually makes it go away. This is compatible
with transient process state, accumulated display work, or a timing-dependent stall;
it does not establish a memory leak or exclude native Qt issues. Whether the same
conversation is restored in the new instance remains unknown. Record this distinction
before interpreting restart recovery as evidence for a particular cause.
