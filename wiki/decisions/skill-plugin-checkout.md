---
title: 'Use native marketplaces and checkout-local Dagi plugins'
description: 'Distribute one versioned package through two native catalogs and load it directly in Dagi.'
tags: [plugins, git, skills, codex, claude-code]
updated: 2026-12-12
---
# Native installation

Use native plugin namespaces, installation and update controls for Claude Code and Codex.
The earlier link proposal required individual link reconciliation and a separate ownership
registry. Native installation keeps standalone personal skills intact. Dagi reads its own
checkout directly and stores opt-in state outside tracked files.

On Windows an isolated local marketplace test with Claude Code 2.1.220 and Codex CLI
0.167.0-alpha.4.1 installed five skills and refreshed a changed body from 1.0.0 to 1.0.1.
Claude used marketplace update and plugin update. Codex used plugin add again.
Changing the Agent Plugins schema URL along with the release version broke Codex loading.
Keep the schema version independent. See the [design](../design/skill-plugins.md).
