"""The window, driven without a screen and without AutoHotkey."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from conftest import app, binding, document
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bindloom import store
from bindloom.ui.capture import CaptureDialog, key_from_native
from bindloom.ui.dialogs import BindingDialog, ProfileDialog
from bindloom.ui.main_window import Bridge, MainWindow


class FakeBackend:
    running = False

    def stop(self):
        pass

    def release_all(self):
        pass


@pytest.fixture(scope="module", autouse=True)
def qt():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def window(tmp_path):
    doc = document(app("game", [binding("F10", "LShift", id="run", name="Run")]))
    w = MainWindow(FakeBackend(), Bridge(), doc, tmp_path / "profiles.json")
    yield w
    w.close()


@pytest.mark.parametrize("vk, scan, name", [
    (0x10, 0x2A, "LShift"), (0x10, 0x36, "RShift"), (0x11, 0x1D, "LCtrl"), (0x11, 0x11D, "RCtrl"),
    (0x0D, 0x1C, "Enter"), (0x0D, 0x11C, "NumpadEnter"), (0x79, 0x44, "F10"), (0xFF, 0, None),
])
def test_native_key_mapping(vk, scan, name):
    assert key_from_native(vk, scan) == name


@pytest.mark.parametrize("button, name", [
    (Qt.MouseButton.RightButton, "MouseRight"), (Qt.MouseButton.BackButton, "MouseX1"),
])
def test_capture_takes_mouse_buttons(button, name):
    dialog = CaptureDialog()
    QTest.mousePress(dialog, button)
    assert dialog.key == name


def test_window_lists_the_binding(window):
    assert window.table.rowCount() == 1
    assert window.table.item(0, 1).text() == "F10"
    assert window.table.item(0, 3).text() == "Left Shift"


def test_unticking_a_binding_saves(window):
    window.table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
    assert store.load(window.path).profiles[0].bindings[0].enabled is False


def test_duplicate_is_disabled_so_it_cannot_clash(window):
    window.table.selectRow(0)
    window.duplicate_binding()
    original, copy = window.document.profiles[0].bindings
    assert copy.id != original.id and not copy.enabled and copy.trigger == original.trigger


def test_editors_keep_identity(window):
    profile = window.document.profiles[0]
    assert ProfileDialog(window, profile).build() == profile
    assert BindingDialog(window, profile, profile.bindings[0]).build() == profile.bindings[0]


def test_held_keys_show_in_status(window):
    window.backend.running = True
    window.on_event({"type": "profile", "id": "game"})
    window.on_event({"type": "output", "key": "LShift", "down": True})
    assert "game" in window.status.text() and "Left Shift" in window.status.text()
    window.backend.running = False
