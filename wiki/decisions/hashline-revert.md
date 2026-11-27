---
title: Hashline Experiment Reverted
description: 'DAGI reverted hash-anchored read/edit/grep (LINE#HASH blake2b) on 2026-07-27: small models corrupt hashes causing E_STALE_ANCHOR; restored oldText/newText edit'
tags: [dagi, hashline, _hashline.py, E_STALE_ANCHOR, oldText/newText, edit_text, blake2b, edit tool, small models, revert]
updated: 2026-07-27
---
# Hashline Experiment Reverted

## Summary of Changes

Hash-anchored read/edit/grep (`LINE#HASH` tokens from blake2b hashes) was fully implemented
and merged to main, but reverted on 2026-07-27 after testing with smaller models on DAGI.

**Removed:**
- `tools/_hashline.py` — blake2b line-hashing module (3-char base64url, collision-resolved)
- `tools/edit_text/` — fallback tool for when hash anchors went stale
- `tests/test_hashline.py`, `tests/test_hashline_properties.py` — hashline unit/property tests
- All `_hashline` imports from `read`, `grep`, `edit`, and their test files

**Restored:**
- `edit` → `oldText`/`newText` unique-substring matching (original API)
- `read` → `cat -n` style line numbering (line number + tab)
- `grep` → `file:line: content` format (ripgrep `--line-number` mode)

Design docs preserved at `docs/superpowers/specs/2026-07-26-hashline-read-edit-design.md`.

## Rationale

Hash anchors require the model to copy opaque tokens like `18#aB3` with exact character-level
fidelity. Larger models (Opus, Sonnet 4.x) handle this well, but smaller/cheaper models
frequently corrupt the hash portion — leading to `E_STALE_ANCHOR` errors on nearly every edit
attempt. The `oldText`/`newText` approach is more forgiving: the model reproduces meaningful
code text it can "understand," not arbitrary hashes.

This is a fundamental capability gap in smaller models, not a prompt-engineering problem —
no amount of instruction tuning will make a model reliably copy 3-character base64 hashes
it has no semantic handle on.

## Impact

- Edit tool API simplified: `path` + `oldText` + `newText` (was `path` + `edits[]` with
  `op`/`start`/`end`/`lines` objects)
- Read output smaller: no hash per line, just line numbers
- Grep output simpler: no per-file anchor computation
- `edit_text` tool removed from registry (was only needed as hashline fallback)
- 530/530 tests passing after revert
