---
title: 'Bounded workflow: AGENTS.md Git rules contradict enter-workflow'
description: 'AGENTS.md and README demand branch + spec + plan for implementation, while enter-workflow keeps bounded changes on the current branch with an inline plan. Policy undecided.'
tags: [bounded-workflow, enter-workflow, AGENTS.md, git-workflow, branch, spec, plan, policy]
updated: 2026-10-02
---
Open · found 2026-09-20 (`workflow-review-2026-09-20.md:277`), reconfirmed 2026-10-02.

The contradiction, both sides live today:

- `AGENTS.md` → Git workflow: implementation follows grilling → branch approval →
  `dagi/<task>` branch → spec + plan in `wiki/tasks/YYYY-MM-DD_<task>/` → joint approval →
  commit. `README.md` repeats the branch/spec/plan requirement.
- `enter-workflow` → **Bounded sequence**: "Bounded work stays on the current branch with no
  spec/plan documents"; steps are explore+grill → git status → inline plan → approval → TDD →
  review → commit.

Row 340 of the 2026-10-02 session-log review proposed: choose the policy explicitly, make
AGENTS.md authoritative for project exceptions, and render the other descriptions from it.

Every bounded task steps on this. The 2026-10-02 duplicate-AGENTS.md fix was run on `main` under
the `enter-workflow` bounded reading, with the user's explicit approval — so the bounded path is
the de-facto behaviour, but AGENTS.md still says otherwise.

Related live hazard on this repo: a branch literally named `dagi` exists
(`refs/heads/dagi`), so `git branch dagi/<task>` fails with
`'refs/heads/dagi' exists; cannot create 'refs/heads/dagi/...'`. Any branch-prefix choice must
be checked for collisions before it is proposed.
