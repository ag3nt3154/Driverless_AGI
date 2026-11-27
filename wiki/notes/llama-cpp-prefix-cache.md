---
title: 'llama.cpp server prefix cache implementation'
description: 'Source audit at 000bee54a544: live slots, RAM snapshots, prefix deduplication, restore selection, FIFO eviction and token limits.'
tags: [llama.cpp, llama-server, server_prompt_cache, cache-ram, prefix-cache, checkpoints]
updated: 2026-10-08
---
Inspected upstream commit 000bee54a544070356b44d68af299b973d391d26 on 2026-10-08.

Each server slot holds one evolving token sequence and model state. RAM snapshots are a list of independent sequence states, not a prefix trie. Snapshot count is variable. Default cache_ram_mib is 8192; n_ctx_checkpoints is 32 per slot; checkpoint_min_step is 8192. Checkpoints are conditional on SWA or restricted sequence rollback.

server_prompt_cache::alloc skips a new sequence if an existing sequence starts with all its tokens; otherwise removes entries that are prefixes of the new sequence, evicts oldest saved entries for space, and appends the new snapshot. Oversized entries are skipped before eviction. State size includes main/draft serialized state and checkpoints, not all allocator/token metadata.

load compares LCP/new_length and LCP/cached_length, requires both ratios to strictly improve over the current slot or previous candidate, and skips candidates retaining less than 25 percent. Successful restore erases the RAM entry, moving it into the live slot. This is not unconditional longest-prefix selection or conventional access-based LRU.

Slot scheduling uses greatest LCP/new_length above the default 0.1 threshold, otherwise least-recently-used idle slot. Cache update is triggered on fallback selection or retention below 0.5: save old state, try load, update limits. With cache_idle_slots (default true), other idle slots are saved at new task launch; unified KV also clears those slots.

update evicts from the front for byte or token limits. Base token limit is server n_ctx. With a positive byte limit, effective token limit=max(n_ctx, floor(limit_bytes/observed_bytes_per_token)); with -1 (unlimited bytes), n_ctx remains the token limit.

Ordinary reuse compares token IDs, truncates after the LCP, and evaluates the suffix. An entirely cached prompt still evaluates at least its final token for logits. Restricted rollback models may restore an earlier checkpoint or recompute from zero.

Sources: https://github.com/ggml-org/llama.cpp/blob/000bee54a544070356b44d68af299b973d391d26/tools/server/server-task.cpp#L1702-L1912
https://github.com/ggml-org/llama.cpp/blob/000bee54a544070356b44d68af299b973d391d26/tools/server/server-context.cpp
https://github.com/ggml-org/llama.cpp/blob/000bee54a544070356b44d68af299b973d391d26/common/common.h#L634-L640

## Black-box reconstruction follow-up (2026-10-08)
Created C:\Users\alexr\Driverless_AGI\LLAMA_CPP_PREFIX_CACHE.md as the requested Markdown deliverable. It explains save admission/deduplication, strict dual-ratio restoration, consumed RAM entries, capacity, and why input prompts since launch cannot uniquely reveal saved state: processed generation and scheduling remain hidden. Includes a step-n pseudocode estimator under explicit one-slot, prompt-only, no-eviction assumptions; returns RAM snapshots separately from live state. For real reconstruction, collect processed token sequences, slot events, state sizes and lifecycle events. Documentation checked with git diff --check; no application code or commits changed.

## Server cache querying (2026-10-08)
Verified pinned server.cpp route registrations and server-context.cpp slot handlers: no built-in HTTP enumeration of server_prompt_cache::states token contents. GET /slots normally returns metrics. LLAMA_SERVER_SLOTS_DEBUG=1 adds prompt/generated task text, but prompt comes from task/task_prev tokens rather than live slot.prompt.tokens and may remain after cache clear. --log-verbosity 4 exposes RAM entry counts/sizes and decisions, not token contents. POST /slots/id?action=save exports one live slot and serialized token data to a server-side binary file, not the RAM cache list. Exact inventory would require a queued read-only server extension exposing RAM and live token sequences. Added findings and source links to LLAMA_CPP_PREFIX_CACHE.md.
