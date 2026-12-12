---
title: 'Proposed Git checkout installation for shared skill plugins'
description: 'Keep skill content in one checkout so existing skill edits reach all three hosts after pull and refresh.'
tags: [plugins, git, skills, codex, claude-code]
updated: 2026-12-12
---
# Proposed for v1, pending approval

Use an opt-in Dagi registry and per-skill directory links for external clients.
The package is the install unit. External clients see standalone skills. See the
[design](../design/skill-plugins.md) for ownership, collisions and refresh.

The shared wiki test dated 2026-12-03 (knowledge/llm-agents/claude-codex-plugin-packaging.md)
observed cached installs on Claude Code 2.1.56 and codex-cli 0.160.0. Claude needed a
version change and Codex needed another add. A native marketplace alone therefore misses
the pull-only goal on those versions. Copying directories has the same synchronization
problem. Maintaining two install modes would double the conflict cases.

Tradeoffs include trusting the checkout, relinking when membership changes and losing
native plugin management in linked mode. Windows client discovery remains to be tested.
