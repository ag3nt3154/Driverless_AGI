---
name: wiki-query
description: >-
  Search the project wiki (<project>/wiki/) with grep and answer with citations. Use at the
  start of a task, BEFORE debugging any error (grep the exact error text), before a design
  choice, or when the user asks what do we know about X / have we seen this before / what's
  on the todo list.
---

# wiki-query

Read-only. The project wiki is `<project>/wiki/`, where `<project>` is the repo root (the
working directory): `decisions/`, `design/`, `notes/`, `todo/`, `requests/` (feature
requests), `tasks/` (older specs and plans). Each entry starts with `title:`,
`description:`, `tags:`, `updated:` lines. No `wiki/` folder → say so and proceed.

Search it yourself; for a wide sweep you may hand the reading to a subagent and keep only
its answer.

## How
- At task start, also `ls wiki/todo`.
- **Errors:** grep the distinctive part of the message as a fixed string:
  `grep -rnF "<error text>" wiki/`, then the error class name alone.
- **Topics:** frontmatter first:
  `grep -rin -e "^title:.*<kw>" -e "^tags:.*<kw>" -e "^description:.*<kw>" wiki/`,
  then bodies (`grep -ril "<kw>" wiki/`) if that misses.
- Use 2–4 specific keywords (identifiers, library names), not generic words.
- Read only the best ~5 matching files.

## Answer
- Cite each fact as `wiki/<path>` with its `updated` date.
- Nothing matches → say "No wiki entry found" and proceed normally.
- An entry the current code contradicts is stale: say so, and fix it with wiki-add after the
  task.
