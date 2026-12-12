---
name: make-pr
description: "Prepare or open a pull request for a branch or update a feature request PR."
---

Check the remote, base, head, commits and full diff. Exclude secrets and unrelated
changes. Stop on an ambiguous base, shared branch rewrite or empty diff. Follow
AGENTS.md or CLAUDE.md. For ordinary work summarize behavior, tests and risks.
Default to draft unless instructed otherwise.

For FRs read the bundled [FR conventions](../../references/FR-CONVENTIONS.md) relative to
this skill. Respect the branch lease and handoff. Reuse the parent PR for all
follow-ups. Target the default branch. Include the parent ID and title, summary,
decisions, deviations, verification results, links to redacted evidence and open
questions. Keep blocked work in draft. Mark failed or missing checks unverified
in the title. Request independent review when all corrections are complete.

Publish only when authorized. Verify the resulting URL and base. If preparing
only or unable to publish, provide the branch, title, body and known compare URL.
State what remains unpublished. Never merge here.
