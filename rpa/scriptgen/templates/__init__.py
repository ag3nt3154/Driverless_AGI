"""Helper templates for generated RPA scripts.

Each module here is self-contained (stdlib + its own third-party backend library, imported
lazily) and imports nothing from dagi, because FR-0003 copies its source text into a
standalone `script.py`. The modules never import each other: `core.Ctx` receives the
backends and the desktop lock as objects, so the templates can be concatenated in any order.
"""
