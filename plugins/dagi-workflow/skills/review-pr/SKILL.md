---
name: review-pr
description: "Independently verify PRs, file corrections and merge eligible asynchronous work."
---

Inspect the actual head, diff, design, acceptance criteria and required tests.
Report concrete findings with evidence. Respect review-only requests. For ordinary
PRs, ask before merging. Never approve or merge your own implementation.

For asynchronous FRs follow wiki/requests/PROTOCOL.md. Record findings and outcome
on the PR branch. Escalate major blockers and design decisions to the user. For
minor corrections publish ready follow-up FRs on this branch with parent, target
PR, required fixes and tests. Keep the PR open and review again after corrections.

Rebase a behind branch onto main. Resolve straightforward conflicts and escalate
ambiguity. Rerun required checks and review affected changes. Merge autonomously
only when the protocol permits it and the current revision meets all requirements.
Verify the merge and report the result.
