---
name: make-pr
description: "Prepare or open a pull request for an existing branch or feature request, including verification evidence."
---

Read project instructions. Identify the remote, base, head and any existing PR for the same
head. Inspect status, commits and the full base-to-head diff. Exclude unrelated work and secrets.
Stop for an ambiguous base, a shared branch rewrite or an empty diff.

For FRs follow wiki/requests/PROTOCOL.md for branch ownership, verification, handoff
and PR state. Follow-ups update the parent PR. Include status, decisions, deviations,
redacted verification evidence and open questions. Flag missing or failed checks as
unverified and keep blocked work in draft.

For ordinary changes explain the user-visible behavior, test results and remaining
risks. Default to draft unless instructed otherwise.

If authorized to publish, push only the intended branch and use the available GitHub integration
or gh pr create. Reuse an existing PR instead of duplicating it. If publication is unavailable
or the user requested preparation only, provide the title, body, branch and compare URL when
known. State what remains unpublished. Verify any returned PR URL and base. Never merge here.
