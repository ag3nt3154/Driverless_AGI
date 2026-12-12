---
name: make-pr
description: "Prepare or open a pull request for an existing branch or feature request, including verification evidence."
---

Read project instructions. Identify the remote, base, head and any existing PR for the same
head. Inspect status, commits and the full base-to-head diff. Exclude unrelated work and secrets.
Stop for an ambiguous base, a shared branch rewrite or an empty diff.

For an FR read wiki/requests/PROTOCOL.md and the request. Apply its finish rules, including
rebasing when required and rerunning Verify if the base changed. Confirm status and deviations
on the branch. Use the required title and include Summary, Decisions, Deviations, Verify output
and Open questions. Flag missing or failed checks as unverified and keep blocked work in draft.
For ordinary changes explain the user-visible behavior, test results and remaining risks.
Default to draft unless instructed otherwise. Redact credentials from evidence.

If authorized to publish, push only the intended branch and use the available GitHub integration
or gh pr create. Reuse an existing PR instead of duplicating it. If publication is unavailable
or the user requested preparation only, provide the title, body, branch and compare URL when
known. State what remains unpublished. Verify any returned PR URL and base. Never merge here.
