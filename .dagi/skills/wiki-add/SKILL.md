---
name: wiki-add
description: >-
  File an entry into the project wiki (<project>/wiki/). Use after fixing an error, after a
  decision is approved, at task end (todos, ideas, reusable knowledge, completed todos), or
  when the user says remember this, save to memory, note this down, log this, add a todo.
---

# wiki-add

The project wiki is `<project>/wiki/`, where `<project>` is the repo root (the working
directory). Do it yourself in a few tool calls; for a large batch of entries you may hand
the writing to a subagent instead.

## 1. Choose the folder
- `wiki/decisions/` — one approved decision per file.
- `wiki/design/` — how a part of the system works, one file per topic.
- `wiki/notes/` — facts, errors + fixes, gotchas, terms.
- `wiki/todo/` — unplanned ideas and todos, one per file.

Create the folder if missing. Never write `wiki/requests/` (feature requests have their own
protocol). No index or log files.

## 2. Check for an existing entry
`grep -rin -e "^title:.*<kw>" -e "^tags:.*<kw>" wiki/` with 1–3 specific keywords
(identifiers, library names). Same subject → edit that file (merge, don't duplicate).

## 3. Write
New file `wiki/<folder>/<slug>.md`, slug = kebab-case of the title, ≤50 chars:

```markdown
---
title: '<specific one-line title>'
description: '<one line, ≤200 chars: what it says / the fix>'
tags: [<3-10 grep keywords: identifiers, libraries, error class names, domain terms>]
updated: <YYYY-MM-DD today>
---
<body>
```

Rules:
- Exactly these four keys, each on one line; `tags` is an inline list. Editing = bump `updated`.
- **YAML quoting:** wrap `title` and `description` in single quotes, and single-quote any tag
  with punctuation other than `-`, `_`, `.` (write a literal `'` as `''`), e.g.
  `description: 'Fix: pass ambiguous=''infer'''` and `tags: [pandas, 'messages[0]']`.
- Tags are search keywords, not categories. No `notes`, `misc`, `info`.
- **Errors:** quote the error message verbatim in a code block, then `## Cause`, `## Fix`.
- **Decisions:** the choice, alternatives rejected, why, and the date.
- **Todos:** one file per todo; state a due date in the body if there is one.
- **Completed todo:** file any lesson as a normal entry first, then delete the todo file.

Report the path written and whether it was created or updated.
