---
name: enter-workflow
description: "Start work, discuss a design, or choose direct implementation or feature requests."
---

Use judgment. Respect the user's scope, project instructions and existing changes.
Search wiki tags and follow links to relevant decisions, requests and known failures.
Use full-text search to fill gaps. Prefer siblings from this package (for example
`dagi-workflow:wiki-add` on namespaced hosts or `wiki-add` in Dagi).

- Answer questions directly. Use explain for teaching and q-me only on request.
- For an existing task use implement-fr, make-pr or review-pr as appropriate.
- Handle straightforward changes directly. Commit on the current branch.
- For substantial work, investigate and discuss design decisions, trade-offs and
  required tests with the user. Use wiki-add to record the agreed design, implementation
  plan and tests together. Honor an earlier choice, otherwise ask whether to implement
  here or create FRs with plan-features.

For substantial direct work, create a feature branch and ask before merging. Implement
autonomously until a new design decision needs discussion. Run agreed tests first
and confirm the expected failures. Every bug fix, however small, requires a failing
regression test that reproduces the bug before the fix. Raise any blocker. Choose
additional tests and independent review as warranted.

Verify the outcome. Reconcile the design and use wiki-add for durable lessons. Update
AGENTS.md or CLAUDE.md only for standing changes. Commit the intended changes and
report results, checks, remaining issues and any merge decision.
