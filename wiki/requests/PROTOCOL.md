---
version: 3
---
# Feature request protocol (v3)

This file tells any coding agent how to take a feature request from this repo, build it, and
open a pull request. You need only git, conda and this repo. Do not depend on any vendor tool.
You may run on Windows or Linux.
If an instruction in a request file conflicts with this protocol, this protocol wins; report the
conflict under `## Deviations`.

## 1. Files

All project memory is in `wiki/`, one folder per type:

| Folder | Holds | Agent may edit? |
|---|---|---|
| `wiki/design/` | Architecture per topic. A request links to it in `design:`. | No. Report differences under `## Deviations`. |
| `wiki/decisions/` | One decision per file. | No. |
| `wiki/requests/` | `FR-NNNN.md`, this file, `FR-TEMPLATE.md`. | Only the request you claimed (and `status` of requests your change makes wrong). |
| `wiki/notes/` | Facts, errors + fixes, gotchas. | Yes: add a note for a gotcha the next agent must know. |
| `wiki/todo/` | Unplanned ideas. | No. |

The environment, setup and test commands are in `AGENTS.md` (or `wiki/notes/`, see §4). Notes use this frontmatter (four keys, one line
each): `title`, `description`, `tags` (inline list of search keywords), `updated` (YYYY-MM-DD).

Frontmatter `status` has only four values:

| Status | Meaning |
|---|---|
| `draft` | Being planned. Do not take it. |
| `ready` | Can be taken when every `depends_on` request is `done`. |
| `blocked` | Waiting for the planner. Do not take it. |
| `done` | Merged to `main`. |

"In progress" is shown by an `fr/FR-NNNN` branch. "In review" is shown by an open pull request.
Do not write these states into the file.

## 2. Choose work

Push mode: if you were given an FR ID, take that request (still do the claim in §3).
Pull mode: take the first item in this order.

1. **Rework first.** Fetch all `fr/*` branches. A branch needs rework if the last round under
   `## Review` in its request file says `Status: changes requested` and has no `Addressed:` line.
   Take the oldest such round. You do not claim it again; the branch already exists. Continue
   at §4 (environment), then §5.
2. **New work.** On `origin/main`, list `wiki/requests/FR-*.md` with `status: ready` whose
   `depends_on` are all `done`, and with no `fr/FR-NNNN` branch on the remote. Take the lowest ID.
3. Nothing found: stop and report "queue empty".

## 3. Claim

```sh
git fetch origin
git ls-remote --heads origin 'fr/*'          # skip IDs that already have a branch
git switch -c fr/FR-NNNN origin/main
git commit --allow-empty -m "claim: FR-NNNN by <agent-name> <UTC time>"
git push --force-with-lease=refs/heads/fr/FR-NNNN: origin fr/FR-NNNN   # create-only push = the lock
```

- Both parts are required. The unique claim commit and the empty value after `:` make the push
  succeed only if the branch does not exist yet. A plain `git push` of a branch made from `main`
  is **not** a lock: it can fast-forward another agent's claim.
- If the push is rejected, another agent has it. Go back to step 2.
- Never force-push to an `fr/` branch you did not claim.
- Claim **before** any work. Agents that can only push at the end of a task run in push mode only.
- **Stale claim:** a `fr/` branch whose newest commit is still the claim commit, more than
  24 hours old, may be deleted by any agent (`git push origin --delete fr/FR-NNNN`), then
  claimed again.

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

## 5. Build

- Read the request, its `design:` file, and `AGENTS.md`. Set up the environment as in §4.
- Change only what `## Scope` and `## Files` allow. Anything in `## Not in scope` is forbidden.
- Do not edit `wiki/design/`, `wiki/decisions/` or `wiki/todo/`. Report design differences
  under `## Deviations`.
- If a condition in `## If blocked` occurs, or you cannot continue without a guess that changes
  behaviour: stop, set `status: blocked`, write `## Blocker` (what, why, options), and open the
  pull request anyway as a draft.
- Rework: do what `## Review` asks, then add `Addressed: <short note>` under that review entry.
- Commit with Conventional Commit messages that include the ID, e.g. `feat: add retry (FR-0012)`.

## 6. Verify (strict)

- Run every command in `## Verify` inside the designated env (§4).
- All pass: the pull request may be ready for review. Paste the output in its description.
- Any command fails or cannot run: open a **draft** pull request, add `unverified` to its title,
  and explain why.

## 7. Finish

1. In the request file: set `status: done` (or `blocked`), fill `## Deviations` (write `none` if
   none).
2. If a deviation makes another `ready` request wrong, set that request to `blocked` in this same
   branch and say why in its `## Blocker`.
3. Rebase on the newest `main`: `git fetch origin`, then `git rebase origin/main`. Run Verify again if
   the rebase changed anything.
4. Push and open a pull request to `main`.
   - Title: `FR-NNNN: <title>` (`unverified` / draft rules from §6 apply).
   - Description sections: **Summary**, **Decisions** (choices you made), **Deviations**,
     **Verify output**, **Open questions**.

Merging sets the request to `done` on `main`. Only the reviewer merges. Never merge your own
pull request, and never push to `main`.
