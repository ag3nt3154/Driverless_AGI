---
name: implement-fr
description: "Implement a named FR or take the next eligible request, including corrections on an open PR."
---

Read the bundled [FR conventions](../../references/FR-CONVENTIONS.md) relative to this skill.
Apply AGENTS.md or CLAUDE.md for local adjustments, environment and test commands.

Fetch the default branch and inspect open PR heads. For a named ID, check only that
request. Otherwise take the oldest eligible follow-up on its matching open PR first,
then the oldest eligible original on the default branch. Break timestamp ties by ID.
Check status, dependencies, blockers and claims in either mode. Skip closed PRs and
delivered work. Check for recoverable claims before reporting an empty queue.

Claim the parent branch before editing. Read the request and design. Run agreed
tests first and confirm expected failures. Always reproduce a bug with a failing
regression test before fixing it. Make routine decisions independently.

Verify every required outcome, including manual checks and screenshots. For a
follow-up also verify the parent. Honor legacy Verify commands. Choose additional
tests as needed. Record decisions, deviations, results and evidence in Implementation.
Fix failures in scope. For unavailable checks, major blockers or design decisions,
mark blocked, explain the impact and escalate to the user.

Set done only after successful verification. Publish a blocked, corrections or
review handoff as appropriate. Use make-pr for delivery. Never merge your own
work or push implementation changes directly to the default branch.
