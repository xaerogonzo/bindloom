"""The programs that currently have a window, for picking a profile's target."""

import ctypes
import os
import sys
from ctypes import wintypes


def open_programs() -> list[tuple[str, str]]:
    """(executable name, window title) pairs, one per program, sorted by name."""
    if sys.platform != "win32":
        return []
    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    found: dict[str, str] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        if not length or not user32.IsWindowVisible(hwnd):
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return True
        process = kernel32.OpenProcess(0x1000, False, pid.value)
        if process:
            path = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(path))
            if kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                found.setdefault(os.path.basename(path.value), title.value)
            kernel32.CloseHandle(process)
        return True

    user32.EnumWindows(visit, 0)
    return sorted(found.items(), key=lambda item: item[0].lower())
