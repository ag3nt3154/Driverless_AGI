---
name: review-pr
description: "Review a pull request or queue of FR branches, verify the change and recommend a disposition."
---

Read the repo rules, PR description, base and exact head revision, full diff and check results.
For FRs compare the request, linked design, Verify commands, deviations and previous review
rounds against wiki/requests/PROTOCOL.md. Use an isolated checkout when running checks would
disturb other work. Inspect untrusted changes before executing code.

Report concrete findings in severity order with file, line, failing scenario and impact.
Distinguish reproduced failures from gaps in verification. If none, say so and note residual
risk. Give a recommendation per PR and wait for a decision.

Only post feedback when authorized. For requested FR rework record a numbered Review round
with actionable items and Status: changes requested per protocol. Leave the PR open.
Merge only after explicit approval for that specific PR and a fresh check of head, base and
required checks. Re-review a changed head. Never self-merge an implementation. Confirm the
result on the base branch and report any remaining follow-up.
