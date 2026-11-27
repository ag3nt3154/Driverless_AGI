---
id: FR-NNNN
title: <short imperative title>
status: draft
depends_on: []
design: wiki/design/<topic>.md
swept: false
---
## Goal
One or two sentences: what changes for the user or the system, and why.

## Context
What the implementer must know that is not in the design file. Links to code by path.

## Scope
- What to build.

## Not in scope
- What not to touch, even if it looks related.

## Files
- `path/to/file` — create / modify / delete, and why.

## Acceptance
- [ ] Checkable condition (behaviour, test that exists and passes).

## Verify
<!-- Run inside the designated conda env (PROTOCOL §4). One command per line; must work in
PowerShell and bash; exit code 0 = pass. -->
```sh
<commands that must all pass, in order>
```

## If blocked
Stop and write `## Blocker` (do not guess) if:
- <condition>

## Deviations
<!-- Implementer: differences from this request or the design, and why. Write "none" if none. -->

## Blocker
<!-- Implementer: only if stuck. What, why, options. -->

## Review
<!-- Reviewer: one entry per review round.
### Round 1 — YYYY-MM-DD
Status: changes requested
- <feedback>
Addressed: <implementer note>
-->
