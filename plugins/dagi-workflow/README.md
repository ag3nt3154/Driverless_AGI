# Dagi Workflow

One skills-only package for Dagi, Claude Code and Codex. Pick one marketplace source per
host. Use a local checkout for development or the GitHub source once this revision is pushed.
Existing personal skills stay in place. Select the namespaced skill explicitly when a
standalone copy has the same name, for example `/dagi-workflow:enter-workflow` in Claude.

| Skill | Example request |
| --- | --- |
| enter-workflow | Decide how to handle this change in the current repository. |
| explain | Explain coroutine scheduling and show me how the event loop works. |
| q-me | Help me reason through coroutine scheduling one question at a time. |
| wiki-add | Save this decision and link it to the existing design. |
| plan-features | Publish the agreed offline search design as feature requests. |
| implement-fr | Take the next eligible request, prioritizing corrections on open PRs. |
| make-pr | Prepare a draft PR description from this branch without posting it. |
| review-pr | Review this PR and report risks without merging. |

For substantial work, agree on the design and required tests, record them with
wiki-add and choose direct delivery or FRs. Direct work needs approval before a
feature branch is merged. Every bug fix starts with a failing regression test.

Independent reviewers squash-merge verified async work by default.
Minor corrections become follow-ups on the
open PR branch. Ask for review only to prevent changes. The skills guide agents.
They do not launch workers, poll GitHub or schedule reviews on their own.

Use explain for direct STE explanations and HTML views of complex topics. Use q-me
separately for guided practice. In Claude Code use
`/dagi-workflow:explain` or `/dagi-workflow:q-me`. In Codex select the skill under
Dagi Workflow. Standalone copies have independent update histories.

The plugin ships [coordination rules](references/FR-CONVENTIONS.md) and the
[request template](references/FR-TEMPLATE.md). Keep local adjustments, setup and test
commands in AGENTS.md or CLAUDE.md. No project copy of either reference is required.
New requests use names such as `wiki/requests/FR-0012-csv-export.md`. Existing
ID-only files remain valid. The frontmatter ID identifies the request.

Ordinary changes and PRs work independently of the queue. Installation grants no Git
permissions. Use a trusted source and review updates before enabling them.

## Install from this checkout

Run the relevant pair of commands at the repository root. For Dagi use the dagi environment.

~~~sh
python -m agent.skill_plugins install dagi-workflow
python -m agent.skill_plugins list
~~~

Dagi reads the package directly for all sessions launched from this installation. The
plugin overrides bundled skills with matching names, including enter-workflow,
explain and wiki-add. A different project's .dagi/skills wins.
Use `python -m agent.skill_plugins uninstall dagi-workflow` to restore built-in behavior.

~~~sh
claude plugin marketplace add ./
claude plugin install dagi-workflow@dagi
~~~

~~~sh
codex plugin marketplace add .
codex plugin add dagi-workflow@dagi
~~~

## Install from GitHub

Once the marketplace files are on the default branch, users with repository access
can substitute the corresponding command below for the local marketplace add step.
Then run the same plugin install or add command shown above.

~~~sh
claude plugin marketplace add ag3nt3154/Driverless_AGI
codex plugin marketplace add ag3nt3154/Driverless_AGI
~~~

## Update consumers

- Dagi and local marketplace users should pull the checkout first. Reload skills or
  restart Dagi. Added and removed directories are picked up on discovery.
- Claude Code can enable automatic updates for the dagi marketplace in /plugin.
  For a manual update run the two Claude commands below.
- For a Git-backed Codex marketplace run `codex plugin marketplace upgrade dagi`
  first. Skip that step for a local source. Run the Codex add command again to
  refresh the installed copy. Restart the client and open a new session.

~~~sh
claude plugin marketplace update dagi
claude plugin update dagi-workflow@dagi
codex plugin add dagi-workflow@dagi
~~~

Remove the external installations with `claude plugin uninstall dagi-workflow@dagi`
or `codex plugin remove dagi-workflow@dagi`.

## Release a change

Edit the shared skills here. Keep a single SKILL.md per skill directory with matching
lowercase kebab-case name, description and Markdown instructions. Update the inventory
test when membership changes. From the repo root run these commands once per patch release.

~~~sh
python -m agent.skill_plugins bump-patch dagi-workflow
python -m pytest -q -p no:pytest-qt tests/test_skill_plugins.py
claude plugin validate .claude-plugin/marketplace.json
~~~

Review and commit both manifests with the skill edits, then publish through the normal
repository workflow. The command only edits local manifests. It leaves the Agent Plugins
schema URL unchanged. Publishing to GitHub does not immediately refresh installed caches.
