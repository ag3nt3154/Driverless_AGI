---
name: review-pr
description: "Independently verify PRs, file corrections and squash-merge eligible asynchronous work."
---

Inspect the head, full diff, design, acceptance criteria and evidence. Follow
AGENTS.md or CLAUDE.md. For review-only requests report findings without claiming,
publishing or merging. Ask before merging ordinary PRs. Never approve or merge
your own implementation.

For async FRs read the bundled [FR conventions](../../references/FR-CONVENTIONS.md) and
[FR template](../../references/FR-TEMPLATE.md) relative to this skill. Claim as an
independent reviewer. If you implement a correction, another reviewer must take over.

Record each round on the parent PR branch under Review with revision, evidence,
findings and outcome. Escalate design decisions or major blockers to the user and
publish a blocked handoff. For minor fixes, create ready follow-ups with sequential
parent suffixes, target PR, corrections and required tests. Publish a corrections
handoff on the same branch. Keep the PR open and re-review after all fixes.

Rebase behind branches under the lease. Resolve only straightforward conflicts.
Abort ambiguous rebases and escalate. Review affected changes again. Publish the
review record and verify the final head against all parent and follow-up criteria,
required tests, visual evidence and hosting checks. Address failures as above.

For authorized async work, squash-merge autonomously by default only when all FRs
are done with no unresolved findings, drafts or policy blocks. Guard the merge
with the verified head SHA and require an up-to-date base. Re-review changes to
either revision. Respect branch protections. Confirm the code and wiki landed.
