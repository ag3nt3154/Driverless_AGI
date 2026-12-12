---
version: 4
---
# Feature request protocol (v4)

Applies to asynchronous work in this repository. Follow AGENTS.md and the user's scope.
This protocol takes precedence over individual requests. Use Git for coordination and
the available hosting tools for PR state. If you cannot verify ownership or PR state,
report the limitation before changing remote state.

## 1. Publish

Record the agreed design, plan and required tests in wiki/design. Use FR-TEMPLATE.md
in wiki/requests. Allocate the next free FR-NNNN on main. Check for concurrent IDs,
acyclic dependencies and runnable Verify commands. Publish ready requests together
with their design on main through the authorized planning workflow. Retry allocation
on a concurrent update. Leave unresolved design choices in draft and consult the user.

Use UTC created timestamps. Status is draft, ready, blocked or done. A branch records
done after successful implementation. Other main requests can depend on that result
only after merge. Keep implementation notes and review findings on the PR branch so
they land with the code. No later documentation sweep is required.

## 2. Select

Fetch origin and list open PRs against main with their current head branches and SHAs.
Read requests at the fetched revisions. Require the PR head to be the original
fr/FR-NNNN in this repository. For forks, renamed or legacy branches, stop and
resolve the mapping with the user. Never create a parallel branch for an existing PR.
Check ready status, dependencies, branch ownership and blockers even for a named ID.
A named assignment selects only that request. Otherwise choose in this order:

1. Oldest eligible follow-up on an open PR branch. Only consider children of
   that branch's original FR. Match parent and target_pr to
   the actual PR. Read sibling dependencies on that branch and other dependencies
   on origin/main. A parent link is not a dependency on the parent's merge.
2. Oldest eligible original on origin/main (parent absent or null), including
   recoverable unfinished branches. Never claim a merged child as a new original.
   Require all dependencies done on main. Skip already delivered work, active claims
   and closed PRs. Inspect existing branches before assuming they are abandoned.

Order by created, then ID. For older files use the first commit date. A blocked
parent or child suspends the entire PR until user resolution. If a branch has an
unresolved legacy review round, the reviewer records its corrections as follow-ups
before work resumes. Report an empty queue only after checking both sources.

## 3. Claim the parent branch

One writer at a time per original FR, including all its follow-ups. Different
branches can proceed independently. Use a clean checkout. Never discard local work.
A new branch starts at origin/main. For an existing branch, start at its exact fetched
tip, verify eligibility again and preserve all prior work. Use the parent ID in the ref.

Make a unique empty commit with subject `claim: <request ID> <role> <agent> <UTC> <nonce>`.
Push before editing. Replace FR-NNNN and EXPECTED below. For creation use an empty
EXPECTED (keep the colon). Otherwise use the full remote tip SHA just inspected.

~~~sh
git push --force-with-lease=refs/heads/fr/FR-NNNN:EXPECTED origin HEAD:refs/heads/fr/FR-NNNN
~~~

Use this same compare-and-swap for every push. Advance EXPECTED only to your own
successfully published SHA. A rejected lease means stop, fetch and reassess.
Never retry by substituting another writer's SHA into an old push. Except for a
reviewer's controlled rebase, every new tip must descend from the expected tip.

The latest coordination subject on the first-parent branch history since divergence
from main determines ownership. A claim stays active through intermediate commits.
Publish checkpoints during long work. End ownership with a final commit whose subject
starts with `handoff:` and identifies the request and next state (review, corrections
or blocked). Reviewers claim the same way before editing the branch. Recheck the
head and PR after acquisition. Do not take over an active writer's work.

After 24 hours without remote progress on an unfinished claim, recheck the tip's
committer time, PR activity and blockers. If still idle, append a fresh claim at
that tip using its exact lease. Resume the interrupted role, retaining commits and
notes, even for a claim with no edits. Never delete or reset the branch. A review
handoff awaiting PR creation can be resumed by opening the missing PR. Recover
interrupted reviews as reviews, never as new implementations. Blocked
work never expires. Escalate unclear ownership.

## 4. Environment (before installing anything)

Each repo has one designated conda environment that is already set up. Use it; do not build
your own.

1. **Find it.** Read `## Commands & Environment` in `AGENTS.md`. If the name is not there,
   search `wiki/notes/` (e.g. `grep -ril "conda" wiki/notes`).
2. **Check it exists.** `conda env list` must show that name.
3. **Use it** for every command: `conda run -n <env> <command>`, or activate it once per shell.
4. **Install only what is missing, only into that env**, and only when a command fails for a
   missing package. List each install under `## Deviations` (package, version, why).
5. Never install into `base`, globally, or into a new env.

Stop with `## Blocker` (draft PR) if the env name is in neither place, or the env does not
exist on your machine. Do not create it.

Write commands that work in both PowerShell and bash: one command per line, no `&&`, `export`,
`source` or shell-specific paths; use forward slashes in repo paths.

## 5. Implement

Read the request, linked design and project instructions. Stay within scope. Run
agreed tests first and confirm the expected failures. Every bug fix requires a
failing regression test before the fix. Choose additional tests as warranted.
Record changes, significant assumptions, decisions, test evidence, deviations and
status in the request. Update relevant project notes on this branch. Use Conventional
Commits with the request ID for the work itself.

For a major blocker, unavailable required test or decision affecting scope, design
or behavior, stop. Set blocked, describe the issue and options under Blocker and
escalate to the user. Preserve existing work and publish a blocked handoff.

## 6. Verify and deliver

Run every Verify command in the designated environment. For a follow-up run the
parent checks too. Failed or unavailable checks prevent completion. Fix within
scope or block with evidence. Set done only on success. If more children remain,
hand off for corrections. Otherwise publish a review handoff
and open or update the single PR from the parent branch to main. Keep blocked
work in draft. For missing or failed verification include unverified in the title.
Use the parent ID and title, summary, decisions, deviations, redacted verification
output and open questions. Record the PR URL and request independent review.
Implementers never merge their own work or push to main.

## 7. Independent review and merge

Wait for all ready corrections before final review. When asked for review only,
report findings without claiming, publishing or merging. Otherwise claim as reviewer.
Review the complete diff and outstanding requests. Record findings, evidence and
outcome in the parent's Review section on the PR branch. A reviewer must be
independent of every implementation on the PR. If a reviewer takes a correction
as implementer, assign another independent reviewer before merging.

- For a major blocker or a design decision, block the parent and escalate as in §5.
- For a minor correction, allocate the next unused suffix on this branch, for
  example FR-0012-01, then FR-0012-02. Always use the original parent. Fill the
  same template with parent, target_pr, changes, tests and dependencies. Publish
  ready follow-ups and findings in a corrections handoff. Keep the PR open.
  Any implementer can claim the existing branch. Review the new head again.
- When behind main, rebase on the latest origin/main under the claim. Preserve
  implementation and review history. Resolve only straightforward conflicts.
  Abort ambiguous rebases and escalate. Review affected changes again.
- Record the review result on the branch and publish it under the lease. Verify
  the final revision against all acceptance criteria, required tests and Verify
  commands for the parent and all children. Confirm required hosting checks pass.
  If checks fail, record findings and follow the correction or blocker path.

For authorized async delivery, merge autonomously only with all requests done,
no outstanding findings, no draft or policy blocks and the verified head still
current. Use a head-SHA-guarded merge and require an up-to-date base. If either
changes, stop and re-review the latest revision. Never bypass branch protections.
Confirm the merge and wiki changes on main. Report the result or remaining blocker.
