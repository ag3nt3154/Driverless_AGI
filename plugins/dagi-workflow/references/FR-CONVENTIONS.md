# Feature request conventions

Respect user scope and project adjustments in AGENTS.md or CLAUDE.md. Use the
project's remote and default branch. The Git example assumes origin. Confirm the
target repository, PR state and ownership before writing.

## Identity and state

Store requests in wiki/requests/. Use FR-NNNN-short-slug.md for originals and
FR-NNNN-NN-short-slug.md for follow-ups. For example, FR-0012-csv-export.md
and FR-0012-01-quote-commas.md share the branch `fr/FR-0012`. Allocate sequential
IDs and check for collisions. Match the exact frontmatter ID across files,
including older ID-only filenames. Never derive a new branch from a slug or child ID.

Use UTC creation times. For older requests missing created, use the first commit
date. Missing parent and target_pr mean an original. A follow-up names its original
parent and the open PR URL. Keep it on that PR branch until merge.

- draft — awaiting a decision or approval.
- ready — eligible when dependencies and ownership allow.
- blocked — suspend the entire PR until user resolution. Add a Blocker section
  with the issue, impact and decision needed. Never reclaim blocked work.
- done — implemented and verified. Other branches can depend on it only after merge.

Reference dependencies by ID. Reject cycles. Require done on the default branch,
except that siblings in one PR may depend on work done on that PR branch.
Parent identifies the PR and does not require a merge. Keep status, implementation
notes and chronological review findings on the PR branch so they land with the code.

## One writer per original branch

Use a clean checkout. Start a new branch at the fetched default branch. For an
existing PR verify the source repository and exact parent ref, then start at its
fetched tip. Resolve ambiguous mappings with the user. Preserve existing work.

The latest claim or handoff subject in first-parent history since divergence
determines ownership. A claim survives intermediate commits. Before editing,
implementers and reviewers publish a unique empty commit with this subject:

`claim: <FR-ID> <role> <agent> <UTC> <nonce>`

Replace FR-NNNN with the original ID. For creation leave EXPECTED empty, keeping
the colon. Otherwise use the full remote tip SHA inspected before the claim.

~~~sh
git push --force-with-lease=refs/heads/fr/FR-NNNN:EXPECTED origin HEAD:refs/heads/fr/FR-NNNN
~~~

Use that explicit lease for every branch push. Advance EXPECTED only to your own
successfully pushed SHA. On rejection stop, fetch and reassess ownership. Never
retry an old push with a new expected SHA. Preserve ancestry except during a
reviewer's controlled rebase. Recheck eligibility and PR state after claiming.

Checkpoint long work remotely. Release ownership with a final commit whose subject
is `handoff: <FR-ID> <state>`. Use review for independent verification, corrections
for pending follow-ups, or blocked for user intervention. If delivery stopped after
a review handoff, check for an existing PR before opening the missing one.

## Recovery

After 24 hours of inactivity, confirm the remote tip, commit time, PR activity and
blockers again. If still idle and unblocked, append a new claim with the exact lease.
Resume the interrupted role, including an unfinished review. Keep partial commits
and notes even when only a claim exists. Never reset or delete the branch to take
it over. Escalate uncertain ownership.
