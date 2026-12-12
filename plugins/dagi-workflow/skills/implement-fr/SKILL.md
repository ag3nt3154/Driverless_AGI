---
name: implement-fr
description: "Implement a named FR or take the next eligible request, including corrections on an open PR."
---

Follow the target project's wiki/requests/PROTOCOL.md for selection, Git claims,
recovery, verification and delivery. Prioritize eligible follow-ups on open PR
branches over new requests on main. Claim the parent branch before editing.

Read the request and agreed design. Run required tests first. Reproduce every bug
with a failing regression test before fixing it. Make routine decisions independently.
Block and escalate major obstacles or choices affecting design, scope or behavior.

Record implementation notes, significant assumptions, deviations, verification
results and status on the branch. Use make-pr to open or update the same PR for
independent review. Never merge your own implementation.
