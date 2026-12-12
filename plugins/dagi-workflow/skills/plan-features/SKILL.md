---
name: plan-features
description: "Design a feature and write draft feature requests (FRs) with acceptance criteria, dependencies and verification."
---

Read AGENTS.md, wiki/requests/PROTOCOL.md and FR-TEMPLATE.md in the same requests directory.
If the protocol or template is missing, offer setup or an inline plan and wait for the user's
choice before inventing a queue. Respect the local protocol over these defaults.

1. Check the base branch, working tree, existing IDs, remote claims and blocked requests.
   Do not switch away from dirty work. Check existing designs, decisions and relevant todos.
2. Clarify only choices that change behavior. Record agreed interfaces, state ownership,
   failure handling and migration in wiki/design. Capture decisions and tradeoffs in wiki/decisions.
3. Split into independently reviewable increments that leave the base working. Allocate unused
   FR-NNNN IDs in order. Copy the template for each file, set status to draft, link the design
   and list explicit acyclic dependencies. Include scope, exclusions, files, observable acceptance
   checks, runnable Verify commands and concrete conditions to stop. Include enough context
   for an implementer without this chat. Leave claimed requests alone.
4. Validate links, IDs and commands. Present ID, goal and dependencies. Keep implementation
   separate. Follow repo rules for draft commits. Only publish approved IDs after explicit
   approval, rechecking for concurrent claims or ID conflicts before changing status to ready.
