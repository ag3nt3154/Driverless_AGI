---
name: enter-workflow
description: "Start a task, classify work, or route requests for planning, implementation, PR creation and review."
---

Read the project's instructions. Search wiki tags for relevant topics, then follow links
between entries to find decisions, open requests and known failures. Use full-text search
when tags and links leave gaps. Check the working tree and preserve unrelated changes.
Follow the user's scope and the host's permission rules throughout.

Choose the most specific route. Load siblings from this package using the host's registered
name (for example dagi-workflow:plan-features in a namespaced host or plan-features in Dagi).
Do not restart intake when a sibling takes over.

- Guided discovery or Socratic questioning: use q-me, one question at a time.
- Teach a topic or walk through a concept: use explain. It hands off to q-me for verification.
- Short factual questions and investigation: answer from evidence without changing the project.
- Explicit FR ID for implementation or "next request": use implement-fr.
- Create a PR from existing work: use make-pr. Review an existing PR: use review-pr.
- Plan a feature or create requests: use plan-features. For substantial work in a repo with
  wiki/requests/PROTOCOL.md, prefer this route unless the user requests direct implementation.
- Direct work: state assumptions, resolve material ambiguity, read callers and tests, reproduce
  defects first, make the smallest coherent change and run relevant checks. For larger changes
  agree on the design before risky work. Follow project branch and commit conventions.

At close, record durable project decisions where requested. Report what changed, verification
and unresolved risks. Distinguish local changes from published work.
