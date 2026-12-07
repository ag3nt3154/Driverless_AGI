---
title: '2048 RPA test page: the game-over signal has no locator the recorder can observe'
description: 'Serving page at 127.0.0.1:8765 sets #status text to "Game over! Score N, best tile M"; role=status with a dynamic name means no aria rung matches, and #status:not(:empty) is never observed, so rpa_patch refuses the ctx.exists stop condition.'
tags: [rpa, rpa_record, rpa_save, rpa_patch, provenance, locator_not_in_provenance, ctx.exists, 2048, check_script]
updated: 2026-12-07
---
# 2048 RPA test page: the game-over signal has no locator the recorder can observe

Playing http://127.0.0.1:8765/ (the RPA test page used by the `play_2048` recording) shows the
page exposes exactly one end-of-game signal:

```js
document.getElementById('status').textContent =
  over ? `Game over! Score ${score}, best tile ${best}`
       : (best >= 2048 ? 'You reached 2048!' : '');
```

`<div id="status" role="status" aria-live="polite">` — always in the DOM, empty while playing.

## Cause

- `match_aria` compares names **exactly**, and the name is `Game over! Score 1052, best tile 128`,
  so no `aria` rung can express "the game ended".
- The status node is in the raw outline (it is the index the inspect display skips between the
  last gridcell and the first button), but it has no name while playing, so it cannot be
  referenced as `{obs, index}` either.
- The working condition is a CSS text-state selector, `{"css": "#status:not(:empty)"}`, which the
  recording never observes (clicks on the direction buttons do not touch it).

Result: `rpa_patch` refuses the self-play diff with

```
locator_not_in_provenance (line 1032): locator {"css": "#status:not(:empty)"} was never observed in a recording
```

## Fix / workaround

- Approve that one locator into `provenance.json`, or make the recorder emit locators for the
  status region while recording (an act on it puts its locators into provenance).
- Until then, a bounded loop (`--max-moves N`, no `ctx.exists`) is the only check-clean shape.
- Arrow keys are the cheap way to avoid a missing button locator: the page listens on
  `document`, so `ctx.key(root, <any recorded button locator>, "down"|"left"|"right"|"up")`
  moves the board — verified live; `_BR_NAMED_KEYS` accepts the lowercase names, not
  `ArrowUp`. This avoids needing `{"css": "#up"}` when the recording never clicked Up.
