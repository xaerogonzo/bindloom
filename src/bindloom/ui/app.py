"""Starting the window."""

import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import store
from ..backends.ahk.runtime import AhkBackend
from .main_window import Bridge, MainWindow


def run_app() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Bindloom")
    folder = store.data_dir()
    folder.mkdir(parents=True, exist_ok=True)

    lock = QLockFile(str(folder / "bindloom.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "Bindloom", "Bindloom is already running.")
        return 0

    path = store.default_path()
    try:
        document = store.load(path)
    except store.StoreError as error:
        QMessageBox.critical(None, "Bindloom", f"{error}\n\nThe file has been left untouched.")
        return 1

    bridge = Bridge()
    backend = AhkBackend(folder, bridge.event.emit)
    window = MainWindow(backend, bridge, document, path)
    window.show()
    try:
        return app.exec()
    finally:
        backend.stop()
        lock.unlock()
