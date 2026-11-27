---
title: Remove Numerical VAD and Affect Architecture
description: 'Approved 2026-08-30: remove numerical VAD/affect computation; replace AffectController with media-only ExpressionController picking random .dagi/emotes/vad assets'
tags: [VAD, AffectController, ExpressionController, affect, emote, .dagi/emotes/vad, process state caption, remove-vad-affect]
updated: 2026-08-30
---
Related: [context](../design/context.md), [dsh-report-summary](../notes/dsh-report-summary.md)

# Remove Numerical VAD and Affect Architecture

## Status

Approved on 2026-08-30. This supersedes the earlier decision in this page to retain
numerical affect/VAD vectors and change only media selection.

## Decision

Remove all numerical VAD/affect computation and associated vectors, drift, configuration,
persistence, history restoration, prompt context, callbacks, and display. Replace
`AffectController` with a media-only `ExpressionController` that selects random assets from
`.dagi/emotes/vad` without reading coordinate metadata and avoids immediate repeats.

Keep alternating random expression and process-state images with the existing GIF/static
playback timing. Process state is the sole sidebar caption source, formatted as
`PROCESS <state>`. Change the emote tool to required meme-only behavior while retaining the
two-expression-cycle meme display.

Legacy affect configuration must warn and be ignored. Legacy affect session events remain
readable for compatibility, but are neither restored nor rewritten.

## Source artifacts

The approved local specification is `docs/superpowers/specs/2026-08-30-remove-vad-affect-design.md`.
The implementation plan is `docs/superpowers/plans/2026-08-30-remove-vad-affect.md`.