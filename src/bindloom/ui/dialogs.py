"""Editors for a profile and for a binding."""

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QWidget,
)
from pydantic import ValidationError

from ..keys import KEYS, MODIFIERS
from ..model import Action, Binding, Chord, Profile, Target
from .capture import CaptureDialog
from .windows import open_programs

ACTIONS = {
    "toggle": "Toggle: press to hold the output down, press again to release",
    "hold": "Hold: output stays down while the trigger is held",
    "pulse": "Pulse: one short press",
    "remap": "Remap: the trigger acts as the output",
}


def _combo(items: dict[str, str], current: str) -> QComboBox:
    box = QComboBox()
    for value, label in items.items():
        box.addItem(label, value)
    box.setCurrentIndex(max(box.findData(current), 0))
    return box


def _spin(value: int, low: int, high: int, suffix: str = "") -> QSpinBox:
    box = QSpinBox()
    box.setRange(low, high)
    box.setValue(value)
    box.setSuffix(suffix)
    return box


def _show_invalid(parent: QWidget, error: ValidationError) -> None:
    QMessageBox.warning(parent, "Bindloom", "\n".join(e["msg"].removeprefix("Value error, ") for e in error.errors()))


class _Editor(QDialog):
    def __init__(self, parent, title: str):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(500)
        self.form = QFormLayout(self)
        self.result_value = None

    def add_buttons(self) -> None:
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)

    def _save(self) -> None:
        try:
            self.result_value = self.build()
        except ValidationError as error:
            _show_invalid(self, error)
            return
        self.accept()

    def build(self):
        raise NotImplementedError


class KeyPicker(QWidget):
    """A list of every known input, plus a button to press the one you want."""

    def __init__(self, current: str, modifiers: list[str] | None = None):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.checks: dict[str, QCheckBox] = {}
        if modifiers is not None:
            for name in MODIFIERS:
                check = QCheckBox(name.capitalize())
                check.setChecked(name in modifiers)
                self.checks[name] = check
                layout.addWidget(check)
        self.box = _combo({k.name: k.label for k in KEYS.values()}, current)
        press = QPushButton("Press…")
        press.clicked.connect(self._capture)
        layout.addWidget(self.box, 1)
        layout.addWidget(press)

    def _capture(self) -> None:
        dialog = CaptureDialog(self, allow_modifiers=bool(self.checks))
        if dialog.exec() and dialog.key:
            self.box.setCurrentIndex(self.box.findData(dialog.key))
            for name, check in self.checks.items():
                check.setChecked(name in dialog.modifiers)

    @property
    def key(self) -> str:
        return self.box.currentData()

    @property
    def modifiers(self) -> list[str]:
        return [name for name, check in self.checks.items() if check.isChecked()]


class BindingDialog(_Editor):
    def __init__(self, parent, profile: Profile, binding: Binding | None = None):
        super().__init__(parent, "Edit binding" if binding else "New binding")
        self.original = binding
        self.name = QLineEdit(binding.name if binding else "")
        self.name.setPlaceholderText("Optional, for example: Run")
        self.trigger = KeyPicker(binding.trigger.key if binding else "F10",
                                 binding.trigger.modifiers if binding else [])
        self.action = _combo(ACTIONS, binding.action.type if binding else "toggle")
        self.output = KeyPicker(binding.action.output if binding else "LShift")
        self.everywhere = QCheckBox("Also active while a program profile is in use")
        self.everywhere.setChecked(bool(binding and binding.available_in_apps))
        self.form.addRow("Name", self.name)
        self.form.addRow("When you press", self.trigger)
        self.form.addRow("Do this", self.action)
        self.form.addRow("To", self.output)
        if profile.is_global:
            self.form.addRow("", self.everywhere)
        self.add_buttons()

    def build(self) -> Binding:
        fields = dict(
            name=self.name.text().strip(),
            enabled=self.original.enabled if self.original else True,
            trigger=Chord(key=self.trigger.key, modifiers=self.trigger.modifiers),
            action=Action(type=self.action.currentData(), output=self.output.key),
            available_in_apps=self.everywhere.isChecked(),
        )
        if self.original:
            fields["id"] = self.original.id
        return Binding(**fields)


class ProfileDialog(_Editor):
    def __init__(self, parent, profile: Profile | None = None):
        super().__init__(parent, "Edit profile" if profile else "New profile")
        self.original = profile
        target = profile.target if profile else None

        self.name = QLineEdit(profile.name if profile else "")
        self.kind = _combo({"app": "A particular program", "global": "Global: whenever no program profile applies"},
                           "global" if profile and profile.is_global else "app")
        self.exe = QComboBox()
        self.exe.setEditable(True)
        for exe, title in open_programs():
            self.exe.addItem(f"{exe}  —  {title[:60]}", exe)
        self.exe.setCurrentIndex(-1)
        self.exe.setEditText(target.exe if target else "")
        self.exe.activated.connect(lambda i: self.exe.setEditText(self.exe.itemData(i)))
        self.exe.lineEdit().setPlaceholderText("game.exe, or pick an open program")
        self.path = QLineEdit(target.path if target else "")
        self.path.setPlaceholderText("Optional: full path, if two programs share a name")
        self.title = QLineEdit(target.title if target else "")
        self.title.setPlaceholderText("Optional: text the window title contains")
        self.window_class = QLineEdit(target.window_class if target else "")
        self.priority = _spin(profile.priority if profile else 0, -100, 100)
        self.focus_loss = _combo(
            {"reset": "Release everything and reset toggles", "continue": "Keep toggled keys held"},
            profile.focus_loss if profile else "reset",
        )
        self.send_mode = _combo({"input": "SendInput (usual)", "event": "SendEvent (if a program misses presses)"},
                                profile.send_mode if profile else "input")
        self.press = _spin(profile.press_duration_ms if profile else 30, 1, 5000, " ms")
        self.delay = _spin(profile.inter_event_delay_ms if profile else 0, 0, 1000, " ms")

        self.form.addRow("Name", self.name)
        self.form.addRow("Applies to", self.kind)
        self.app_rows = [("Program", self.exe), ("Program path", self.path), ("Window title", self.title),
                         ("Window class", self.window_class), ("Priority", self.priority)]
        for label, widget in self.app_rows:
            self.form.addRow(label, widget)
        self.form.addRow("When you switch away", self.focus_loss)
        self.form.addRow("Sending method", self.send_mode)
        self.form.addRow("Pulse length", self.press)
        self.form.addRow("SendEvent delay", self.delay)
        note = QLabel("Programs running as administrator ignore input from Bindloom.")
        note.setWordWrap(True)
        self.form.addRow(note)
        self.kind.currentIndexChanged.connect(self._show_rows)
        self._show_rows()
        self.add_buttons()

    def _show_rows(self) -> None:
        for _, widget in self.app_rows:
            self.form.setRowVisible(widget, self.kind.currentData() == "app")

    def build(self) -> Profile:
        target = None
        if self.kind.currentData() == "app":
            target = Target(exe=self.exe.currentText(), path=self.path.text(), title=self.title.text(),
                            window_class=self.window_class.text())
        fields = self.original.model_dump() if self.original else {}
        fields.update(
            name=self.name.text().strip() or (target.exe if target else "Global") or "Profile",
            target=target,
            priority=self.priority.value(),
            focus_loss=self.focus_loss.currentData(),
            send_mode=self.send_mode.currentData(),
            press_duration_ms=self.press.value(),
            inter_event_delay_ms=self.delay.value(),
        )
        return Profile.model_validate(fields)
