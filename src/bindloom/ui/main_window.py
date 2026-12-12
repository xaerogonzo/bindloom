"""The main window: profiles on the left, their bindings on the right."""

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from .. import keys, store, validate
from ..backends.base import Backend, BackendError
from ..model import Document, Profile
from .dialogs import BindingDialog, ProfileDialog


class Bridge(QObject):
    """Carries events and results from background threads to the window."""

    event = Signal(dict)
    applied = Signal(str)  # empty on success, otherwise the error
    stopped = Signal()


def _button(text: str, action, layout) -> QPushButton:
    button = QPushButton(text)
    button.clicked.connect(lambda: action())
    layout.addWidget(button)
    return button


class MainWindow(QMainWindow):
    def __init__(self, backend: Backend, bridge: Bridge, document: Document, path: Path):
        super().__init__()
        self.backend, self.bridge, self.document, self.path = backend, bridge, document, path
        self.wanted = False  # the user pressed Start
        self.active_profile = ""
        self.held: set[str] = set()
        self.worker = ThreadPoolExecutor(max_workers=1)  # runtime changes happen one at a time
        self.setWindowTitle("Bindloom")
        self.resize(980, 660)

        top = QHBoxLayout()
        self.start_button = _button("Start", self.start, top)
        self.stop_button = _button("Stop", self.stop, top)
        release = _button("Emergency Release", self.release_all, top)
        release.setStyleSheet("font-weight: bold; color: #c0392b;")
        release.setToolTip(f"Also: {keys.describe(document.emergency.key, document.emergency.modifiers)}")
        _button("View script", self.view_script, top)
        top.addStretch(1)
        self.status = QLabel()
        top.addWidget(self.status)

        self.profiles = QListWidget()
        self.profiles.currentRowChanged.connect(lambda _: self.show_bindings())
        self.profiles.itemDoubleClicked.connect(lambda _: self.edit_profile())
        self.profiles.itemChanged.connect(self.profile_checked)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("Profiles"))
        left_layout.addWidget(self.profiles)
        row = QHBoxLayout()
        _button("New", self.add_profile, row)
        _button("Edit", self.edit_profile, row)
        _button("Delete", self.delete_profile, row)
        left_layout.addLayout(row)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["On", "When you press", "Do this", "To", "Name"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        for column, width in enumerate((44, 160, 110, 170)):
            self.table.setColumnWidth(column, width)
        self.table.cellDoubleClicked.connect(lambda *_: self.edit_binding())
        self.table.itemChanged.connect(self.binding_checked)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(QLabel("Bindings"))
        right_layout.addWidget(self.table)
        self.problems = QLabel()
        self.problems.setWordWrap(True)
        self.problems.setStyleSheet("color: #b9770e;")
        right_layout.addWidget(self.problems)
        row = QHBoxLayout()
        _button("New binding", self.add_binding, row)
        _button("Edit", self.edit_binding, row)
        _button("Duplicate", self.duplicate_binding, row)
        _button("Delete", self.delete_binding, row)
        row.addStretch(1)
        right_layout.addLayout(row)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)

        sides = QSplitter()
        sides.addWidget(left)
        sides.addWidget(right)
        sides.setSizes([240, 740])
        stack = QSplitter(Qt.Orientation.Vertical)
        stack.addWidget(sides)
        stack.addWidget(self.log)
        stack.setSizes([480, 140])

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(top)
        layout.addWidget(stack)
        self.setCentralWidget(central)

        bridge.event.connect(self.on_event)
        bridge.applied.connect(self.on_applied)
        bridge.stopped.connect(self.update_status)

        # Edits are applied a moment after the last one.
        self.reapply = QTimer(self, singleShot=True, interval=400)
        self.reapply.timeout.connect(self.apply)

        self.show_profiles()
        self.update_status()

    # ---- showing --------------------------------------------------------------

    def show_profiles(self, select: str = "") -> None:
        current = select or (self.profile.id if self.profile else "")
        self.profiles.blockSignals(True)
        self.profiles.clear()
        for profile in self.document.profiles:
            item = QListWidgetItem(profile.name + ("  (global)" if profile.is_global else ""))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if profile.enabled else Qt.CheckState.Unchecked)
            self.profiles.addItem(item)
        ids = [p.id for p in self.document.profiles]
        self.profiles.setCurrentRow(ids.index(current) if current in ids else (0 if ids else -1))
        self.profiles.blockSignals(False)
        self.show_bindings()

    def show_bindings(self) -> None:
        profile = self.profile
        bindings = profile.bindings if profile else []
        self.table.blockSignals(True)
        self.table.setRowCount(len(bindings))
        for row, binding in enumerate(bindings):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            check.setCheckState(Qt.CheckState.Checked if binding.enabled else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, check)
            cells = [
                keys.describe(binding.trigger.key, binding.trigger.modifiers),
                binding.action.type.capitalize(),
                keys.KEYS[binding.action.output].label,
                binding.name,
            ]
            for column, text in enumerate(cells, 1):
                self.table.setItem(row, column, QTableWidgetItem(text))
        self.table.blockSignals(False)
        findings = validate.check(self.document)
        self.problems.setText("\n".join(f"{f.level.capitalize()}: {f.message}" for f in findings))
        self.problems.setVisible(bool(findings))

    def update_status(self) -> None:
        if self.backend.running:
            names = {p.id: p.name for p in self.document.profiles}
            text = f"Running — active profile: {names.get(self.active_profile, 'none')}"
            if self.held:
                text += f" — holding: {', '.join(keys.KEYS[k].label for k in sorted(self.held))}"
        else:
            text = "Stopped"
        self.status.setText(text)
        self.start_button.setEnabled(not self.wanted)
        self.stop_button.setEnabled(self.wanted)

    def note(self, message: str) -> None:
        self.log.appendPlainText(f"{time.strftime('%H:%M:%S')}  {message}")

    # ---- editing --------------------------------------------------------------

    @property
    def profile(self) -> Profile | None:
        row = self.profiles.currentRow()
        return self.document.profiles[row] if 0 <= row < len(self.document.profiles) else None

    @property
    def binding_row(self) -> int:
        row = self.table.currentRow()
        return row if self.profile and 0 <= row < len(self.profile.bindings) else -1

    def changed(self, select: str = "") -> None:
        try:
            store.save(self.document, self.path)
        except OSError as error:
            QMessageBox.critical(self, "Bindloom", f"Could not save your profiles:\n{error}")
        self.show_profiles(select)
        if self.wanted:
            self.reapply.start()

    def add_profile(self) -> None:
        dialog = ProfileDialog(self)
        if dialog.exec():
            self.document.profiles.append(dialog.result_value)
            self.changed(dialog.result_value.id)

    def edit_profile(self) -> None:
        if not self.profile:
            return
        dialog = ProfileDialog(self, self.profile)
        if dialog.exec():
            self.document.profiles[self.profiles.currentRow()] = dialog.result_value
            self.changed()

    def delete_profile(self) -> None:
        profile = self.profile
        if not profile:
            return
        answer = QMessageBox.question(self, "Bindloom", f"Delete '{profile.name}' and its bindings?")
        if answer == QMessageBox.StandardButton.Yes:
            del self.document.profiles[self.profiles.currentRow()]
            self.changed()

    def profile_checked(self, item: QListWidgetItem) -> None:
        row = self.profiles.row(item)
        self.document.profiles[row].enabled = item.checkState() == Qt.CheckState.Checked
        self.changed()

    def add_binding(self) -> None:
        if not self.profile:
            QMessageBox.information(self, "Bindloom", "Create a profile first.")
            return
        dialog = BindingDialog(self, self.profile)
        if dialog.exec():
            self.profile.bindings.append(dialog.result_value)
            self.changed()

    def edit_binding(self) -> None:
        row = self.binding_row
        if row < 0:
            return
        dialog = BindingDialog(self, self.profile, self.profile.bindings[row])
        if dialog.exec():
            self.profile.bindings[row] = dialog.result_value
            self.changed()

    def duplicate_binding(self) -> None:
        row = self.binding_row
        if row < 0:
            return
        original = self.profile.bindings[row]
        data = original.model_dump(exclude={"id"})
        data["enabled"] = False  # same trigger: enable it after changing that
        self.profile.bindings.insert(row + 1, type(original).model_validate(data))
        self.changed()

    def delete_binding(self) -> None:
        row = self.binding_row
        if row >= 0:
            del self.profile.bindings[row]
            self.changed()

    def binding_checked(self, item: QTableWidgetItem) -> None:
        if item.column() == 0 and self.profile:
            self.profile.bindings[item.row()].enabled = item.checkState() == Qt.CheckState.Checked
            self.changed()

    # ---- running --------------------------------------------------------------

    def start(self) -> None:
        self.wanted = True
        self.update_status()
        self.apply()

    def apply(self) -> None:
        if not self.wanted:
            return
        snapshot = self.document.model_copy(deep=True)

        def work() -> None:
            try:
                self.backend.apply(snapshot)
            except (BackendError, OSError) as error:
                self.bridge.applied.emit(str(error))
            else:
                self.bridge.applied.emit("")

        self.worker.submit(work)

    def on_applied(self, error: str) -> None:
        if error:
            self.wanted = self.backend.running
            self.note(error)
            kept = "\n\nThe previous setup is still running." if self.backend.running else ""
            QMessageBox.warning(self, "Bindloom", error + kept)
        else:
            self.note("Configuration applied.")
        self.update_status()

    def stop(self) -> None:
        self.wanted = False
        self.reapply.stop()
        self.update_status()

        def work() -> None:
            self.backend.stop()
            self.bridge.stopped.emit()

        self.worker.submit(work)

    def release_all(self) -> None:
        self.backend.release_all()

    def view_script(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Generated script (read only)")
        dialog.resize(800, 560)
        text = QPlainTextEdit(self.backend.script_text(self.document))
        text.setReadOnly(True)
        text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        text.setFont(QFont("Consolas", 10))
        QVBoxLayout(dialog).addWidget(text)
        dialog.exec()

    def on_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "profile":
            self.active_profile = event["id"]
        elif kind == "output":
            (self.held.add if event["down"] else self.held.discard)(event["key"])
        elif kind == "toggle":
            self.note(f"Toggle {'on' if event['active'] else 'off'}.")
        elif kind == "emergency":
            self.note("Emergency release: everything let go.")
        elif kind == "warning" and event.get("code") == "elevated_window":
            self.note("This program runs as administrator, so it will ignore Bindloom's input.")
        elif kind == "error":
            self.note(f"Runtime error: {event['message']}")
        elif kind == "recovered":
            self.held.clear()
            self.note(f"Released keys the runtime left down: {', '.join(event['keys'])}")
        elif kind == "died":
            self.wanted = False
            self.held.clear()
            self.note(f"AutoHotkey stopped unexpectedly (exit code {event['code']}).")
        elif kind == "log":
            self.note(event["message"])
        self.update_status()

    def closeEvent(self, event) -> None:
        self.wanted = False
        self.reapply.stop()
        self.worker.shutdown(wait=True)
        self.backend.stop()
        event.accept()
