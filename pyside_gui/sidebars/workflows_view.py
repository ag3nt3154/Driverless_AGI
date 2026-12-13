"""List saved RPA scripts and dispatch their actions through the active session."""
from __future__ import annotations

import ast
import json
import math
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from pyside_gui.icons import icon
from pyside_gui.theme import qss, solid
from rpa import RPA_HOME_DIRNAME, RpaError
from rpa.api import Detail, list_workflows, repair_request, workflow_detail

__all__ = ["WorkflowsView"]

_STATUS_COLORS = {
    "ok": solid("success"),
    "degraded": solid("warn"),
    "halted": solid("danger"),
    "cancelled": solid("fg_tertiary"),
    "denied": solid("warn"),
    "error": solid("danger"),
}
_UNKNOWN_STATUS_COLOR = solid("fg_secondary")
_LIST_CSS = qss("""
QListWidget {
    background: @app_bg; color: @fg; border: none; outline: none;
    font-family: @font_ui; font-size: 13px; padding: 0 6px;
}
QListWidget::item { border: none; border-radius: 8px; padding: 4px 2px; }
QListWidget::item:hover { background: @hover_bg; }
QListWidget::item:selected { background: @active_bg; color: @fg; }
""")

_USE_SCRIPT_DEFAULT = object()


def _plain(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _parameters(signature: str) -> list[tuple[ast.arg, ast.expr | None]]:
    """Read the parameters from rpa.api's AST-generated signature."""
    args = ast.parse(f"def {signature}: pass").body[0].args
    positional = args.posonlyargs + args.args
    defaults = [None] * (len(positional) - len(args.defaults)) + args.defaults
    return [
        (arg, default)
        for arg, default in [*zip(positional, defaults), *zip(args.kwonlyargs, args.kw_defaults)]
        if arg.arg != "ctx"
    ]


def _kind(arg: ast.arg) -> str:
    annotation = arg.annotation
    if isinstance(annotation, ast.Constant):
        return str(annotation.value)
    return ast.unparse(annotation) if annotation is not None else "str"


def _editable_default(node: ast.expr | None) -> object:
    if node is not None:
        try:
            value = ast.literal_eval(node)
        except (ValueError, SyntaxError):
            return _USE_SCRIPT_DEFAULT
        if type(value) in (str, bool, int, float):
            return value
    return _USE_SCRIPT_DEFAULT


class WorkflowsView(QWidget):
    """Left-rail panel for saved scripts when computer use is enabled."""

    action_requested = Signal(str)

    _NAME_ROLE = Qt.ItemDataRole.UserRole

    def __init__(self) -> None:
        super().__init__()
        self._project_path: Path | None = None
        self._detail: Detail | None = None
        self._params: list[tuple[ast.arg, ast.expr | None]] = []
        self._run_fields: dict[str, QLineEdit | QCheckBox] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(8, 8, 8, 0)
        header = _plain("WORKFLOWS")
        header.setStyleSheet(qss("color: @fg_secondary; font-weight: bold;"))
        header_row.addWidget(header, 1)
        self._refresh_button = QToolButton()
        self._refresh_button.setIcon(icon("history", 16))
        self._refresh_button.setToolTip("Refresh")
        self._refresh_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_button.clicked.connect(self.refresh)
        header_row.addWidget(self._refresh_button)
        outer.addLayout(header_row)

        self._list = QListWidget()
        self._list.setStyleSheet(_LIST_CSS)
        self._list.setMaximumHeight(160)
        self._list.currentItemChanged.connect(self._on_selected)
        outer.addWidget(self._list)

        self._detail_title = _plain()
        self._detail_title.setStyleSheet(qss("color: @fg; font-weight: bold; padding: 4px 8px;"))
        outer.addWidget(self._detail_title)

        self._description_label = _plain()
        self._params_label = _plain()
        self._last_run_label = _plain()
        for label in (self._description_label, self._params_label, self._last_run_label):
            label.setStyleSheet(qss("color: @fg_secondary; padding: 2px 8px;"))
            outer.addWidget(label)

        self._run_button = QPushButton("Run…")
        self._run_button.clicked.connect(self._show_run_form)
        self._repair_button = QPushButton("Repair")
        self._repair_button.clicked.connect(self._request_repair)
        self._open_folder_button = QPushButton("Open folder")
        self._open_folder_button.clicked.connect(self._open_folder)
        actions = QGridLayout()
        actions.addWidget(self._run_button, 0, 0)
        actions.addWidget(self._repair_button, 0, 1)
        actions.addWidget(self._open_folder_button, 1, 0, 1, 2)
        outer.addLayout(actions)

        self._run_form = QWidget()
        form_layout = QVBoxLayout(self._run_form)
        self._field_layout = QGridLayout()
        form_layout.addLayout(self._field_layout)
        self._form_error_label = _plain()
        self._form_error_label.setStyleSheet(qss("color: @danger;"))
        form_layout.addWidget(self._form_error_label)
        self._submit_run_button = QPushButton("Run")
        self._submit_run_button.clicked.connect(self._submit_run)
        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self._close_run_form)
        form_actions = QHBoxLayout()
        form_actions.addWidget(self._submit_run_button)
        form_actions.addWidget(cancel_button)
        form_layout.addLayout(form_actions)
        outer.addWidget(self._run_form)
        outer.addStretch(1)

        self._clear_detail()
        self._show_placeholder()

    def set_project(self, path: Path) -> None:
        self._project_path = Path(path)
        self._list.clear()
        self._clear_detail()
        self._show_placeholder()

    def refresh(self) -> None:
        """Reload the script list from disk and keep a selection that still exists."""
        if self._project_path is None:
            return
        current = self._list.currentItem()
        selected_name = current.data(self._NAME_ROLE) if current is not None else None
        summaries = list_workflows(self._project_path)
        self._list.clear()
        self._clear_detail()
        if not summaries:
            self._show_placeholder()
            return
        for summary in summaries:
            item = QListWidgetItem(f"{summary.name} — {summary.display_status}")
            colour = _STATUS_COLORS.get(summary.display_status, _UNKNOWN_STATUS_COLOR)
            item.setForeground(QBrush(QColor(colour)))
            item.setData(self._NAME_ROLE, summary.name)
            self._list.addItem(item)
            if summary.name == selected_name:
                self._list.setCurrentItem(item)

    def _show_placeholder(self) -> None:
        item = QListWidgetItem("No workflows yet")
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self._list.addItem(item)

    def _on_selected(self, item: QListWidgetItem | None) -> None:
        self._clear_detail()
        name = item.data(self._NAME_ROLE) if item is not None else None
        if self._project_path is None or name is None:
            return
        self._detail_title.setText(name)
        try:
            self._detail = workflow_detail(self._project_path, name)
        except RpaError as exc:
            self._last_run_label.setText(str(exc))
            return
        self._render_detail(self._detail)

    def _clear_detail(self) -> None:
        self._detail = None
        self._params.clear()
        self._close_run_form()
        for label in (self._detail_title, self._description_label, self._params_label, self._last_run_label):
            label.clear()
        for button in (self._run_button, self._repair_button, self._open_folder_button):
            button.hide()

    def _render_detail(self, detail: Detail) -> None:
        self._description_label.setText(detail.goal)
        self._params = _parameters(detail.signature)
        signature = []
        for arg, default in self._params:
            text = ast.unparse(arg)
            if default is not None:
                text += f" = {ast.unparse(default)}"
            signature.append(text)
        self._params_label.setText("Parameters: " + (", ".join(signature) or "none"))
        if detail.last_run is None:
            self._last_run_label.setText("Last run: none")
        else:
            status = f"Last run: {detail.display_status}"
            if reason := detail.last_run.get("reason"):
                status += f" ({reason})"
            self._last_run_label.setText(status)
        self._run_button.show()
        self._open_folder_button.show()
        self._repair_button.setVisible(detail.display_status == "halted")

    def _show_run_form(self) -> None:
        if self._detail is None or not self._run_form.isHidden():
            return
        for row, (arg, node) in enumerate(self._params):
            label = _plain(arg.arg)
            default = _editable_default(node)
            if _kind(arg) == "bool":
                field = QCheckBox()
                field.setChecked(default is True)
            else:
                field = QLineEdit()
                if default is not _USE_SCRIPT_DEFAULT:
                    field.setText(str(default))
                elif node is not None:
                    field.setPlaceholderText(ast.unparse(node))
                field.returnPressed.connect(self._submit_run)
            label.setBuddy(field)
            self._field_layout.addWidget(label, row, 0)
            self._field_layout.addWidget(field, row, 1)
            self._run_fields[arg.arg] = field
        self._run_form.show()
        next(iter(self._run_fields.values()), self._submit_run_button).setFocus()

    def _close_run_form(self) -> None:
        self._run_form.hide()
        self._form_error_label.clear()
        self._run_fields.clear()
        while self._field_layout.count():
            widget = self._field_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()

    def _submit_run(self) -> None:
        if self._detail is None or self._run_form.isHidden():
            return
        values = {}
        for arg, node in self._params:
            field = self._run_fields[arg.arg]
            if isinstance(field, QCheckBox):
                values[arg.arg] = field.isChecked()
                continue
            value = field.text()
            if not value and node is not None and _editable_default(node) is _USE_SCRIPT_DEFAULT:
                continue
            kind = _kind(arg)
            try:
                if kind == "int":
                    value = int(value)
                elif kind == "float":
                    value = float(value)
                    if not math.isfinite(value):
                        raise ValueError("non-finite number")
            except ValueError:
                expected = "an integer" if kind == "int" else "a finite number"
                self._form_error_label.setText(f"{arg.arg} must be {expected}.")
                field.setFocus()
                return
            values[arg.arg] = value

        message = f"Run script `{self._detail.name}` with args {json.dumps(values)} (rpa_run)."
        self._close_run_form()
        self.action_requested.emit(message)

    def _request_repair(self) -> None:
        if self._detail is not None and self._detail.display_status == "halted":
            run_dir = (self._detail.last_run or {}).get("run_dir")
            self.action_requested.emit(repair_request(self._detail.name, run_dir))

    def _open_folder(self) -> None:
        if self._detail is None or self._project_path is None:
            return
        folder = self._project_path / RPA_HOME_DIRNAME / self._detail.name
        if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.warning(self, "Open folder", f"Could not open {folder}")
