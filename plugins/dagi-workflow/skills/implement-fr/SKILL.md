---
name: implement-fr
description: "Implement a named FR or take the next eligible queued request through verification and PR preparation."
---

Read the target repo's AGENTS.md and wiki/requests/PROTOCOL.md first. Stop if the protocol
is missing. It controls eligibility, locking, environment, scope, verification and delivery.

- For a named ID check status, dependencies and ownership. For queue mode handle outstanding
  rework first, then the lowest eligible ready ID. Report an empty queue when appropriate.
- Use the protocol's exact claim procedure before editing. For a create-only remote lock,
  a rejected push means another agent may own the request. Never overwrite their branch.
  Rework uses the existing branch and records the response in the review round.
- Read the request and linked design. Use the designated environment, reproduce the issue
  with a failing test where practical, implement within scope and run every Verify command.
  Preserve outputs. Record deviations and any required downstream status changes.
- On a material blocker record the reason and options in the request and follow the blocked
  draft PR path. Failed or missing verification requires an unverified draft. Follow the
  protocol for completion status on the branch and commit messages.
- Load sibling make-pr (dagi-workflow:make-pr where namespaced) with the ID, branch,
  verification output and decisions. Report PR URL or prepared branch, verification,
  deviations and blockers. Never merge your own implementation.
