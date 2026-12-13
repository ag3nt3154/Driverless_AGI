"""tests/dagi_rpa/fixtures/copy_fixture.py — a Qt window for the dagi_rpa copy -> transform -> paste test.

Run standalone from the repo root: `python -m tests.dagi_rpa.fixtures.copy_fixture [ORDER_NO]`.
A caption "Order no:" with the value in the next label (no accessible name of its own, so only a
label-relative locator finds it across runs), and an "Order number" input to paste into.
"""
from __future__ import annotations

import sys

import pyside_gui  # noqa: F401 - register Qt DLL paths before any PySide6 import (AGENTS.md)
from PySide6.QtWidgets import QApplication, QFormLayout, QLabel, QLineEdit, QWidget

WINDOW_TITLE = "dagi_rpa Copy Fixture"


def main() -> int:
    app = QApplication(sys.argv[:1])
    window = QWidget()
    window.setWindowTitle(WINDOW_TITLE)
    layout = QFormLayout(window)
    layout.addRow(QLabel("Order no:", window), QLabel(sys.argv[1] if len(sys.argv) > 1 else "12345", window))
    target = QLineEdit(window)
    target.setAccessibleName("Order number")
    layout.addRow("Order number", target)
    window.resize(320, 120)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
