---
title: 'Shared workflow skills for Dagi, Claude Code and Codex'
description: 'One tracked skills tree with native external catalogs and checkout-local Dagi activation.'
tags: [plugins, skills, enter-workflow, codex, claude-code, wiki-search]
updated: 2026-12-12
---
# Shared skill plugins

The first package is **Dagi Workflow**. Its install ID and skill namespace stay
`dagi-workflow` in the `dagi` marketplace.

Interactive work and asynchronous FR delivery share the same entry point. Release
the learning skills together from plugins/dagi-workflow/skills. Standalone personal
copies remain separate.

## Agreed workflow and implementation plan (pending implementation)

Keep skills short. Capture the user's preferences, decisions and hard requirements.
Leave routine engineering choices to the model.

Keep wiki retrieval in `enter-workflow`. Search tags, follow relevant links and
use full-text search to fill gaps. No separate query skill is needed.

For substantial work, investigate and discuss design alternatives, trade-offs and
required tests with the user. Once agreed, use `wiki-add` to summarize the design,
implementation plan and tests in one project wiki document. Ask whether to implement
directly or open FRs unless the user already chose. Straightforward work can proceed
directly without this ceremony.

For direct implementation, commit straightforward changes on the current branch.
For substantial changes, create a feature branch and ask before merging. Return to
discussion for new design decisions. Write agreed tests first and verify that they fail
for the expected reason. Every bug fix requires a failing regression test reproducing
the bug before the fix, even for a small change. Surface blockers instead of skipping
required tests. Choose additional tests and independent review as warranted.

Verify the outcome. Reconcile the design with the implementation, record durable
lessons and update AGENTS.md or CLAUDE.md only for standing changes. Report changes,
verification, outstanding issues and any merge decision.

Implement this guidance in enter-workflow. Consolidate the two wiki writers as
`wiki-add`, retaining project-specific filing, existing-entry lookup and updates.
Route teaching notes through the same helper. Check package discovery, sibling
references and upgrades, then exercise a small bug fix, a substantial direct change
and a request with a previously stated execution preference.

### Asynchronous delivery (agreed, pending implementation)

Split agreed work by complexity, dependencies, reviewability and parallelism. Publish
eligible FRs as ready immediately unless the split raises a new design decision.
Implementers decide routine details and document significant assumptions. Escalate
major blockers and decisions affecting design, scope or behavior to the user.

Scan open PR branches for the oldest eligible follow-up first, then main for the
oldest eligible new FR. Use Git claims to allow one implementer per PR branch.
Independent branches can proceed concurrently. After 24 hours of inactivity, reclaim
an untouched claim or inspect and resume partial work, preserving commits and notes.
Blocked requests stay blocked until the user resolves them.

On the PR branch, implementers record implementation notes, deviations, tests and
status. Independent reviewers record findings and outcomes. For minor corrections,
publish a ready follow-up such as FR-0012-01 on that branch with the parent FR,
target PR, corrections and tests. Any available implementer can take it. Keep the
same PR open and review again after corrections.

The independent reviewer may merge autonomously after verifying the agreed design,
acceptance criteria and required tests. Rebase a behind branch onto main, resolve
straightforward conflicts, rerun required tests and review affected changes before
merging. Escalate ambiguous conflicts. All branch documentation lands with the PR.

Align the request protocol, template and planning, implementation and review skills
before activation. Verify competing claims, stale recovery without losing progress,
blocked work, follow-up priority and re-review after a changed head.

### Learning (agreed, pending implementation)

Keep the two skills independent. Start Socratic questioning only on request.

- `explain` answers directly in ASD-STE100 Simplified Technical English. For a
  complex topic, create and display a self-contained HTML file that shows how the
  concept works. Answer follow-ups directly. Skip preliminary quizzes and automatic
  handoffs to q-me.
- `q-me` verifies the subject matter first, asks one question at a time and adapts
  to each answer. Use hints and counterexamples to help the learner find mistakes.
  Correct misconceptions directly when progress stalls. Give the answer when asked
  and close with a short summary.
- Both skills use judgment to save useful insights, corrected misconceptions and
  reusable knowledge through `wiki-add`. Update existing notes when appropriate.
  Routine exchanges need no entry.

Remove the handoff from the router, both skills and the old handoff test. Check a
simple direct answer, a complex explanation with a working HTML view, a stalled
Socratic exchange, an explicit request for the answer and selective note-taking.

## Package and installation

See [installation and releases](../../plugins/dagi-workflow/README.md) and
[distribution decision](../decisions/skill-plugin-checkout.md).

A package lives in plugins/<name>. Dagi reads the root plugin.json name and version and
direct skills/<name>/SKILL.md children. Use lowercase kebab-case names and supply a
description and instructions. The Claude manifest has the same name and version.
Both catalogs reference the package directory. Keep every distributed package Markdown-only.
Dagi neither runs plugin hooks nor exposes plugins through run_skill_script.

## Selection and refresh

Install creates an ignored .dagi/enabled-plugins/<name>.enabled marker in the Dagi
checkout. Uninstall removes only this marker. A project opened with Dagi cannot opt into
a plugin on behalf of a different Dagi installation. Trust the checkout before enabling.
Branch switches and uncommitted changes affect all projects served by that checkout.

SkillLoader reads each distinct root once. It inserts enabled plugins after the built-in
root. Thus the workflow replaces the legacy enter-workflow even in Dagi's own repository,
while a separate project's skill takes precedence. Uninstall restores the previous skill.
The prompt, skill tool and slash catalogs use this loader. Tool calls reread files.
Refresh after changes to rebuild session metadata and restart for cached slash menus.

Reject conflicting installs. If a later pull introduces a duplicate, load packages in
name order and skip the entire later conflicting package. Missing or malformed packages
and redirected paths also skip a package. Startup logs diagnostics and reload returns
them. A rejected package can expose a previously shadowed built-in skill.

## Verification

Run tests/test_skill_plugins.py with the designated interpreter. For native checks set
CLAUDE_CONFIG_DIR and CODEX_HOME to separate temporary directories and work in a disposable
copy. Install locally, change a skill body, run bump-patch, then the local update commands.
Check the new version's cached SKILL.md contains the edit in both profiles. This checks
packaging and refresh independently of model behavior or background update schedules.
