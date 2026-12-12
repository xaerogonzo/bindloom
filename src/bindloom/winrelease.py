"""Last-resort key release, used only when the runtime died while holding something."""

import ctypes
import sys
from ctypes import wintypes

from .keys import KEYS

_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_MOUSE_UP = {
    "MouseLeft": (0x0004, 0),
    "MouseRight": (0x0010, 0),
    "MouseMiddle": (0x0040, 0),
    "MouseX1": (0x0100, 1),
    "MouseX2": (0x0100, 2),
}


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def release(names: set[str]) -> None:
    """Send a key-up for each named input. Pass only what is known to be held."""
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    for name in names:
        key = KEYS.get(name)
        if key is None or key.wheel:
            continue
        event = _INPUT()
        if key.mouse:
            flags, data = _MOUSE_UP[name]
            event.type = 0
            event.u.mi = _MOUSEINPUT(0, 0, data, flags, 0, 0)
        else:
            flags = _KEYEVENTF_KEYUP | (_KEYEVENTF_EXTENDEDKEY if key.extended else 0)
            event.type = 1
            event.u.ki = _KEYBDINPUT(key.vk, user32.MapVirtualKeyW(key.vk, 0), flags, 0, 0)
        user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT))
