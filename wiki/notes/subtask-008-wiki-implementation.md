---
title: DAGI Wiki Implementation (D1/D2/D3/O1/O2)
description: 'DAGI project wiki implementation D1/D2/D3/O1/O2: /init wiki scaffold, wiki_query/wiki_add delegation tools and skills, AGENTS.md compaction; 33 tests with -p no:pytest-qt'
tags: [_init_templates.py, build_init_files, _wiki_tools.py, wiki_query, wiki_add, /init, no:pytest-qt, wiki scaffold]
updated: 2026-09-05
---
# DAGI Wiki Implementation (D1/D2/D3/O1/O2)

**Completed:** 2026-09-05

## Plan items implemented

| Item | Description |
|------|-------------|
| D1 | `agent/_init_templates.py` (`build_init_files`) + `agent/cli_utils.py` (`_cmd_init`) create the wiki scaffold (7 files) and compact AGENTS.md on `/init` |
| D2 | `tools/_wiki_tools.py` + `.dagi/subagents/wiki-{query,add}/` + `.dagi/skills/wiki-{query,add,refresh}/SKILL.md` implement wiki delegation tools; `config.yaml` includes `wiki_query` and `wiki_add` |
| D3 | All skill files (plan, deliver, dagi-execute, update-project-context, run_subagent, worker prompt, main_system.md) updated with wiki lifecycle instructions |
| O1 | Wiki scaffold at `<project_root>/wiki/` with index.md, architecture.md, workflows.md, business-context.md, decisions/index.md, errors/index.md, notes/index.md |
| O2 | Existing project knowledge migrated from AGENTS.md/TODO.md into wiki pages; AGENTS.md compacted to identity + standing rules + commands + wiki lifecycle |

**Deferred:** Codex-specific items C1/C2/C3.

## Key files added/modified

- `agent/_init_templates.py` — new; wiki scaffold builder
- `agent/cli_utils.py` — `_cmd_init` updated
- `tools/_wiki_tools.py` — new; wiki_query + wiki_add tools
- `.dagi/subagents/wiki-add/`, `.dagi/subagents/wiki-query/` — new subagent prompts
- `.dagi/skills/wiki-add/SKILL.md`, `.dagi/skills/wiki-query/SKILL.md`, `.dagi/skills/wiki-refresh/SKILL.md` — new skills
- `.dagi/config.yaml` — wiki_query + wiki_add added to tool list
- All skill + subagent prompt files — wiki lifecycle instructions added
- `AGENTS.md` — compacted
- `tests/test_wiki_tools.py`, `tests/test_project_init.py` — new test files

## Test command

```bash
python.exe -m pytest --noconftest -p "no:pytest-qt" \
  tests/test_wiki_tools.py tests/test_project_init.py tests/test_subagent_configs.py -v
```

All **33 tests pass**. The `-p "no:pytest-qt"` flag is required on Windows due to PySide6
DLL chain import failure without full conda activation (see knowledge/python-testing/pytest-qt-windows-workarounds.md).
