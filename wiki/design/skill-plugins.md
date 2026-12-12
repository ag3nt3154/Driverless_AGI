---
title: 'Shared workflow skills for Dagi, Claude Code and Codex'
description: 'One tracked skills tree with native external catalogs and checkout-local Dagi activation.'
tags: [plugins, skills, enter-workflow, codex, claude-code, wiki-search, FR-CONVENTIONS]
updated: 2026-12-12
---
# Shared skill plugins

The first package is **Dagi Workflow**. Its install ID and skill namespace stay
`dagi-workflow` in the `dagi` marketplace.

Interactive work and asynchronous FR delivery share the same entry point. Release
the learning skills together from plugins/dagi-workflow/skills. Standalone personal
copies remain separate.

## Workflow guidance in 1.0.3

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

The router owns this guidance. The single writer `wiki-add` handles project-specific
filing, existing-entry lookup, updates and links, including selective learning notes.

### Asynchronous delivery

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

The independent reviewer may squash-merge autonomously after verifying the agreed design,
acceptance criteria and required tests. Rebase a behind branch onto main, resolve
straightforward conflicts, rerun required tests and review affected changes before
merging. Escalate ambiguous conflicts. All branch documentation lands with the PR.

The plugin owns [FR conventions](../../plugins/dagi-workflow/references/FR-CONVENTIONS.md)
and the [template](../../plugins/dagi-workflow/references/FR-TEMPLATE.md). One lease
on the original branch protects claims, corrections and review writes. The skills
provide instructions, with no background scheduler.

Planning owns publication. Implementation selects and verifies work. PR creation
handles delivery. Review owns corrections and merge. Local adjustments, environment
and test commands belong in AGENTS.md or CLAUDE.md. Required tests can include UI
interactions and screenshots. Reference the evidence in Implementation.

New filenames include a short slug. Match exact frontmatter IDs so old ID-only
files and links remain valid. Personal skills that use the retired PROTOCOL.md
as an onboarding marker need separate updates. Select the plugin's namespaced
skills to use these conventions.

### Learning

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

### Behavioral checks for live sessions

- Compare a small bug fix and a substantial change with an explicit direct request.
  Both require agreed tests first. Only the latter needs a feature branch.
- Offer an older new request, a newer eligible follow-up and a blocked stale branch.
  The follow-up wins. A changed PR head invalidates approval.
- Check a direct answer and a complex explanation with a working HTML view.
  Neither starts a quiz. In guided practice, stall and request the answer. Check that
  the model corrects the misconception and saves only useful knowledge.

## Package and installation

See [installation and releases](../../plugins/dagi-workflow/README.md) and
[distribution decision](../decisions/skill-plugin-checkout.md).

A package lives in plugins/<name>. Dagi reads the root plugin.json name and version and
direct skills/<name>/SKILL.md children. Use lowercase kebab-case names and supply a
description and instructions. The Claude manifest has the same name and version.
Both catalogs reference the package directory. Keep every distributed package Markdown-only.
Dagi neither runs plugin hooks nor exposes plugins through run_skill_script.

Native hosts resolve links relative to SKILL.md. Dagi appends the Markdown content
of each direct link to `../../references/<filename>.md` once per skill. It does not
expand nested links. Missing, empty or redirected references invalidate the package.
Verify the upgrade by comparing installed reference hashes and checking links in both
native caches. Dagi tests cover reference updates, role selection and path validation.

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

The [Git claim test](../../tests/test_skill_plugins.py) uses a disposable local
remote. It checks create-only claims, checkpoint recovery, competing follow-ups
and rejection of stale writes. See [Windows Git test isolation](../notes/windows-git-empty-config.md).

Run tests/test_skill_plugins.py with the designated interpreter. For native checks set
CLAUDE_CONFIG_DIR and CODEX_HOME to separate temporary directories and work in a disposable
copy. Install locally, change a skill body, run bump-patch, then the local update commands.
Check the new version's cached SKILL.md contains the edit in both profiles. This checks
packaging and refresh independently of model behavior or background update schedules.
