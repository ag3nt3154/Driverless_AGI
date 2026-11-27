---
title: 'bash tool schema now names the real OS and shell (cmd.exe / /bin/sh)'
description: 'Model issued Unix commands on Windows because the bash tool claimed bash; BashTool description now states OS, version and the shell Popen really runs.'
tags: [BashTool, COMSPEC, cmd.exe, PIPESTATUS, exit-code, 'shell=True', main_system.md, tool-description, platform.release, windows-11]
updated: 2026-10-03
---
Session review (2026-10-03) observation #1: sessions opened with Unix paths/commands on
Windows and failed twice before recovering with cmd syntax.

## Cause
Harness, not just model. `tools/bash/_bash.py` advertised "Execute a bash command", but
`subprocess.Popen(shell=True)` runs `%COMSPEC%` (cmd.exe) on Windows and `/bin/sh` (dash on
Debian/Ubuntu) on POSIX — bash on neither. `main_system.md` asked the model to spend its
first command detecting the OS, which the harness already knows.

## Fix (commit e2e04a06)
- `_describe_platform()` builds `Platform: <OS> (<version>); shell: <path>; ...` from the
  same facts Popen uses; `BashTool.__init__` sets a per-instance `self.description`
  (class attribute untouched). Tool name kept as `bash` (renaming breaks configs/logs).
- Prompt OS-detection paragraph replaced by a one-line pointer to the tool description.
- Test `test_described_shell_is_the_shell_that_runs` asks the live shell for its path
  (`echo %COMSPEC%` / `echo $0`) and asserts the description names it.

## Lessons
- Tool descriptions are seen on every call and beat a one-off system-prompt instruction;
  derive them from the code path that executes so they cannot drift.
- Python 3.11 `platform.release()` returns `'10'` on Windows 11 (fixed in 3.12, which also
  returns e.g. `'2022Server'`). With `requires-python >=3.11` the build >= 22000 check stays;
  switch to `release()` once the floor is 3.12. Server editions are mislabelled 10/11 meanwhile.
- Keep tool-description text ASCII: an em dash printed as mojibake in the cp1252 console.

## Follow-up: pipes hide exit status (commit 38045c53)
`pytest | findstr` reported findstr's exit 0, so a real failure had no `[exit code]` marker.
cmd.exe has no PIPESTATUS, so instead: the description says output is already head/tail-trimmed
(no need to filter) and every piped result ends with
`[note: piped command, exit status is from the last command only]`. `_has_pipe` ignores `||`,
`\|`/`^|` and quoted text; on cmd.exe only `"` quotes (an apostrophe is literal, so
`echo don't | sort` must still count). Known regex misses: `^^|`, `\\|`, PowerShell-internal
pipes; heredoc/comment `|` false-positives. Extracting `_format_result` and
`_process_group_kwargs` brought `BashTool.run` complexity from 11 to 8.
