---
title: Why doc-converter is a standalone service, not inline conversion
description: 'Five reasons DAGI''s doc-converter is a standalone HTTP service: dependency isolation (docling/torch), fault isolation, independent versioning, shared SHA-256 cache, amortized model load'
tags: [doc-converter, docling, torch, markitdown, ocrmypdf, _doc_service.py, DocServiceError, anti-corruption layer, microservice]
updated: 2026-07-25
---
# Why doc-converter is a standalone service, not inline conversion

Captured from a `/q-me` Socratic tutoring session with the Admiral (2026-07-25), working
through [docs/superpowers/specs/2026-07-25-doc-converter-service-design.md](../../../../docs/superpowers/specs/2026-07-25-doc-converter-service-design.md).

## The five reasons

1. **Dependency isolation** — ~2GB of heavy libraries (`docling`, `torch`, `pymupdf`,
   `ocrmypdf`, `markitdown`) plus a Windows-specific torch DLL preload hack now live in
   `services/doc_converter`'s own conda environment, not DAGI's `pyproject.toml`. Every DAGI
   agent process stays light even though the large majority of `read` calls are plain text
   files that never touch this code path.
2. **Fault isolation** — a converter crash can't take down DAGI. `tools/read/_doc_service.py`
   wraps `httpx.ConnectError`/`TimeoutException` into a clean `DocServiceError` that the LLM
   can reason about, instead of the failure propagating into the agent process.
3. **Independent versioning** — the HTTP boundary is an explicit "anti-corruption layer"
   (per `_doc_service.py`'s own docstring), so a service API change is contained to one file.
   DAGI and the converter can be upgraded on separate schedules.
4. **Shared, global caching** — the service-side cache is content-addressed (SHA-256 of file
   bytes) and reused across every project and agent instance, layered underneath DAGI's own
   per-project local cache (`.dagi/hash_cache/doc_convert/`).
5. **Amortized model-load cost** — because the service is always-on rather than spawned per
   request, `docling`/`torch` model weights load once at service startup, not once per
   conversion. A subprocess-per-call design would have gotten isolation and caching but not
   this.

## Misconception surfaced during the session

The Admiral's first instinct was a runtime-cost framing ("it has to load the tesseract/docling
models"). The real first-order cost is dependency/environment footprint at the
`pyproject.toml` level — import-time and disk/install weight paid on every agent boot,
regardless of whether a document is ever read. He self-corrected once pointed at the
`pyproject.toml` diff (heavy deps removed from DAGI, added to
`services/doc_converter/environment.yml`).

## References

- Design spec: `docs/superpowers/specs/2026-07-25-doc-converter-service-design.md`
- Client (anti-corruption layer): `tools/read/_doc_service.py`
- Integration point: `tools/read/_read.py` (routing on `_DOC_EXTS`)
