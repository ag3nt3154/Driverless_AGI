---
title: 'PySide chat pane stops auto-scrolling after the user sends a message'
description: 'IntersectionObserver sentinel flipped _autoScroll off when the composer grew; fix: follow flag from scroll events only, re-pin on resize and on send.'
tags: [pyside_gui, conversation.js, _autoScroll, IntersectionObserver, scroll-sentinel, auto-scroll, QWebEngine, composer, scrollToBottom]
updated: 2026-10-03
---
Symptom (no error text): after sending from the composer, the chat pane stayed above the
new message and stopped following the streamed reply; only the right sidebar's
**Scroll to bottom** button recovered it.

## Cause
`pyside_gui/resources/conversation.js` set `_autoScroll` from an `IntersectionObserver` on
the 1px `#scroll-sentinel`. While typing, the composer grows (up to 240px), shrinking the
webview; Chromium keeps scrollTop, so the sentinel leaves the viewport and the observer
sets `_autoScroll = false` without any user scroll. On send the composer collapses and the
message is appended in the same event-loop tick, before the observer recovers, so
`_insert()` skips the scroll and the inserted content keeps the sentinel hidden.

## Fix
Commit `67d9b5a5` (2026-10-03):
- `_autoScroll` changes only on `scroll` events: `scrollHeight - scrollTop - clientHeight < 48`.
- `window` `resize` → `_scrollToBottom()` (keeps the pin while the composer grows).
- User messages (`appendMessage('user')`, `appendUserMessageWithImages`,
  `appendQueuedMessage`) force the pin, even when scrolled up (Admiral's decision).
- Re-scroll after `_capUserBubble` adds "Show more" and on sent-thumbnail `load`.

## Lessons
- Visibility observers conflate layout changes with user intent. Chromium fires no
  `scroll` for viewport shrink or content growth, so a scroll-event flag survives both.
- Verify with an offscreen `ConversationView` probe reading
  `scrollHeight - scrollTop - clientHeight` (28px = container padding = at bottom).
  Pumping the event loop between the composer collapse and the append hides the bug;
  call them back-to-back.
- QJSEngine tests of `conversation.js` need a stub DOM and a `String.prototype.matchAll`
  polyfill (QJSEngine lacks it). See `pyside_gui/tests/test_scroll_to_bottom.py`.
