"""'Press a key or mouse button' dialog."""

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

from ..keys import KEYS

_BUTTONS = {
    Qt.MouseButton.LeftButton: "MouseLeft",
    Qt.MouseButton.RightButton: "MouseRight",
    Qt.MouseButton.MiddleButton: "MouseMiddle",
    Qt.MouseButton.BackButton: "MouseX1",
    Qt.MouseButton.ForwardButton: "MouseX2",
}
_MODIFIER_KEYS = {
    "LCtrl": "ctrl", "RCtrl": "ctrl", "LAlt": "alt", "RAlt": "alt",
    "LShift": "shift", "RShift": "shift", "LWin": "win", "RWin": "win",
}
TIMEOUT_MS = 10_000


def key_from_native(vk: int, scan: int) -> str | None:
    """Map Windows virtual-key and scan codes to a Bindloom key name."""
    extended = bool(scan & 0x100)
    if vk == 0x10:
        return "RShift" if scan & 0xFF == 0x36 else "LShift"
    if vk == 0x11:
        return "RCtrl" if extended else "LCtrl"
    if vk == 0x12:
        return "RAlt" if extended else "LAlt"
    matches = [k for k in KEYS.values() if k.vk == vk and not k.wheel and not k.mouse]
    for key in matches:
        if key.extended == extended:
            return key.name
    return matches[0].name if matches else None


class CaptureDialog(QDialog):
    """After exec(), `key` and `modifiers` hold what was pressed."""

    def __init__(self, parent=None, allow_modifiers: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Capture input")
        self.key: str | None = None
        self.modifiers: list[str] = []
        self._allow_modifiers = allow_modifiers
        self._held: list[str] = []

        layout = QVBoxLayout(self)
        prompt = QLabel("Press a key or mouse button here, or turn the wheel.\n\n"
                        "Esc cancels. Stop Bindloom first if a bound key does not register.")
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prompt.setWordWrap(True)
        prompt.setMinimumSize(360, 140)
        cancel = QPushButton("Cancel")
        cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cancel.clicked.connect(self.reject)
        layout.addWidget(prompt)
        layout.addWidget(cancel)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        QTimer.singleShot(TIMEOUT_MS, self.reject)

    def _finish(self, name: str) -> None:
        self.key = name
        if self._allow_modifiers:
            own = _MODIFIER_KEYS.get(name)
            found = {_MODIFIER_KEYS[m] for m in self._held if m != name}
            self.modifiers = sorted(found - {own})
        self.accept()

    def event(self, event):
        kind = event.type()
        if kind == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            if not event.isAutoRepeat():
                self._key_event(event, kind == QEvent.Type.KeyPress)
            return True  # keeps Tab, Enter and Space from operating the dialog
        return super().event(event)

    def _key_event(self, event, pressed: bool) -> None:
        if pressed and event.key() == Qt.Key.Key_Escape:
            self.reject()
            return
        name = key_from_native(event.nativeVirtualKey(), event.nativeScanCode())
        if not name:
            return
        if name in _MODIFIER_KEYS:
            # A modifier on its own counts once it is let go.
            if pressed:
                self._held.append(name)
            elif name in self._held:
                self._finish(name)
        elif pressed:
            self._finish(name)

    def mousePressEvent(self, event):
        if name := _BUTTONS.get(event.button()):
            self._finish(name)

    def wheelEvent(self, event):
        delta = event.angleDelta()
        if delta.y():
            self._finish("WheelUp" if delta.y() > 0 else "WheelDown")
        elif delta.x():
            self._finish("WheelLeft" if delta.x() > 0 else "WheelRight")
