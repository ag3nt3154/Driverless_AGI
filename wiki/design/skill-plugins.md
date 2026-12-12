---
title: 'Shared workflow skills for Dagi, Claude Code and Codex'
description: 'Draft v1 contract for one Git checkout, opt-in skill packages and portable FR-to-PR workflows.'
tags: [plugins, skills, enter-workflow, codex, claude-code]
updated: 2026-12-12
---
# Shared skill plugins (v1 proposal)

Use a stable, trusted Driverless_AGI checkout on main as the source for every host.
Develop changes in a separate worktree. A branch switch or uncommitted edit in the linked
checkout also changes what agents can read. Review changes before pulling. Installation
does not authorize any Git operation in a target project.

## Package

One directory per plugin under `plugins/<name>/`. Use a root Agent Plugins `plugin.json`
and a Claude `.claude-plugin/plugin.json` with matching name, description and version.
Use default `skills/<skill-name>/SKILL.md` layout. Dagi reads the root manifest and only
discovers direct skill directories. Require lowercase kebab-case names matching directories,
nonempty descriptions and bodies. Reject duplicate names, escaping links and invalid packages
as a unit with path and reason. V1 distributes Markdown only. No scripts, hooks, services,
agent definitions, automatic Git operations or plugin UI.

## Workflow package

`plugins/dagi-workflow/` ships these portable skills. Author them from the behavior below
and the tracked protocol. No dependency on an author's home directory or private wiki.

| Skill | Expected behavior |
|---|---|
| enter-workflow | Read project instructions, search local wiki and check working tree. Answer queries directly. Keep bounded changes scoped and verified. Route planned work to plan-features, queued implementation to implement-fr and explicit PR creation to make-pr. Outside an onboarded repo offer an inline plan. |
| plan-features | Read project protocol and template. Resolve design choices, record decisions, allocate next available FR IDs and dependencies, write testable draft requests with Verify commands. Present the queue and require explicit approval before publication. |
| implement-fr | Follow the target protocol for selection, claims, rework, project environment, tests, blockers and deviations. Hand off to make-pr. Never claim drafts. |
| make-pr | Check branch, scope and verification. For FRs follow protocol sections 6 and 7 including rebase, re-verification, draft rules and required body. For an ordinary branch summarize diff, tests and uncertainties. Respect authorization, detect existing PRs, use available GitHub tooling or return the compare link and prepared body if unable to open. Never self-merge. |

Use logical skill names and explain how to resolve a sibling in the same plugin namespace.
Keep local memory lookup and recording inline. Avoid fixed model names and compulsory
vendor-specific tools. An absent project protocol is a reason to offer setup before FR work.
PR review and merge automation remain outside v1.

## Installation and updates

Proposed interface from checkout root, using the designated interpreter:

~~~sh
python -m scripts.skill_plugins install dagi-workflow --host all --dry-run
python -m scripts.skill_plugins install dagi-workflow --host all
python -m scripts.skill_plugins list
python -m scripts.skill_plugins uninstall dagi-workflow --host all
~~~

Allow individual dagi, claude and codex targets. Record ownership and absolute source in a
user-local registry under ~/.dagi/ outside git. Dagi enables the whole package by reference.
For Claude Code and Codex link each skill directory into ~/.claude/skills and ~/.codex/skills
respectively. Use directory symlinks on Unix and verified directory junctions on Windows.
Check other active skill locations such as ~/.agents/skills for collisions. Report all conflicts
before writing. Identical owned installs are idempotent. Never replace unmanaged files. Give
manual backup instructions for existing standalone copies, including enter-workflow. Roll back
links created by a failed operation. Only unlink owned links whose targets still match.
Never traverse a link to delete its contents.

After push on the author machine, pull in the stable checkout elsewhere. Restart clients
or reload skills to refresh catalogs. No copy, version bump or reinstall for content edits.
Re-run install to reconcile added, renamed or removed external skill links. A moved checkout
requires relinking. Linked skills appear under bare skill names in external hosts. Native
marketplace caches have a separate update cycle and must not be enabled alongside links.
Validate both external hosts with temporary profiles on Windows before claiming compatibility.

## Dagi discovery

Share discovery between agent/loop.py, agent/_reload.py and tool lookup. Precedence from
low to high is built-in, enabled plugin, project. Deduplicate identical roots before applying
precedence so working inside Driverless_AGI itself cannot mask the plugin with the old
built-in enter-workflow. Preserve unmodified behavior when no plugins are enabled.
Report shadowing and reject ambiguous plugin-to-plugin collisions. Show plugin identity
and path on errors. Ignore a missing checkout with a visible diagnostic. Do not extend
script execution, shell permissions or general filesystem roots to plugin directories.
Keep the existing system prompt, SkillTool and reload results consistent after refresh.

## End-to-end check

Install into fresh test profiles. Check each host discovers all four skills once. Edit a
description and body in a disposable clone, commit and pull into the linked clone. Reload
and check both changes in each host. Exercise draft FR creation and PR preparation offline
with fixture projects. Uninstall and verify original skills and checkout files remain intact.
