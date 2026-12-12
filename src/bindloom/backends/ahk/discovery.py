"""Finding an installed AutoHotkey v2 interpreter."""

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

EXE = "AutoHotkey64.exe"


def _registry_dirs() -> list[Path]:
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, r"SOFTWARE\AutoHotkey") as key:
                found.append(Path(winreg.QueryValueEx(key, "InstallDir")[0]))
        except OSError:
            pass
    return found


def candidates() -> list[Path]:
    paths = []
    if override := os.environ.get("BINDLOOM_AHK"):
        paths.append(Path(override))
    roots = _registry_dirs()
    for variable, tail in (("ProgramFiles", "AutoHotkey"), ("LOCALAPPDATA", r"Programs\AutoHotkey")):
        if base := os.environ.get(variable):
            roots.append(Path(base) / tail)
    for root in roots:
        paths += [root / "v2" / EXE, root / EXE]
    return paths


def version(path: Path) -> tuple[int, int, int] | None:
    if sys.platform != "win32":
        return None
    api = ctypes.windll.version
    size = api.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return None
    data = ctypes.create_string_buffer(size)
    if not api.GetFileVersionInfoW(str(path), 0, size, data):
        return None
    block, length = ctypes.c_void_p(), wintypes.UINT()
    if not api.VerQueryValueW(data, "\\", ctypes.byref(block), ctypes.byref(length)):
        return None
    info = ctypes.cast(block, ctypes.POINTER(wintypes.DWORD))
    high, low = info[2], info[3]
    return high >> 16, high & 0xFFFF, low >> 16


def find() -> Path | None:
    for path in candidates():
        if path.is_file() and (v := version(path)) and v[0] == 2:
            return path
    return None
