"""The fixed list of inputs Bindloom knows, with their Windows virtual-key codes.

Names here are backend neutral. Nothing outside this list can be a trigger or an
output, which is also what keeps key values safe to put into generated scripts.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Key:
    name: str
    label: str
    vk: int
    extended: bool = False
    mouse: bool = False
    wheel: bool = False


KEYS: dict[str, Key] = {}


def _add(name: str, vk: int, label: str | None = None, **flags: bool) -> None:
    KEYS[name] = Key(name, label or name, vk, **flags)


for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
    _add(_c, ord(_c))
for _n in range(1, 25):
    _add(f"F{_n}", 0x6F + _n)
for _n in range(10):
    _add(f"Numpad{_n}", 0x60 + _n, f"Numpad {_n}")

_add("Space", 0x20)
_add("Tab", 0x09)
_add("Enter", 0x0D)
_add("Escape", 0x1B, "Esc")
_add("Backspace", 0x08)
_add("Delete", 0x2E, extended=True)
_add("Insert", 0x2D, extended=True)
_add("Home", 0x24, extended=True)
_add("End", 0x23, extended=True)
_add("PageUp", 0x21, "Page Up", extended=True)
_add("PageDown", 0x22, "Page Down", extended=True)
_add("Up", 0x26, "Up Arrow", extended=True)
_add("Down", 0x28, "Down Arrow", extended=True)
_add("Left", 0x25, "Left Arrow", extended=True)
_add("Right", 0x27, "Right Arrow", extended=True)
_add("CapsLock", 0x14, "Caps Lock")
_add("ScrollLock", 0x91, "Scroll Lock")
_add("NumLock", 0x90, "Num Lock", extended=True)
_add("PrintScreen", 0x2C, "Print Screen", extended=True)
_add("Pause", 0x13)
_add("AppsKey", 0x5D, "Menu", extended=True)

_add("LShift", 0xA0, "Left Shift")
_add("RShift", 0xA1, "Right Shift")
_add("LCtrl", 0xA2, "Left Ctrl")
_add("RCtrl", 0xA3, "Right Ctrl", extended=True)
_add("LAlt", 0xA4, "Left Alt")
_add("RAlt", 0xA5, "Right Alt", extended=True)
_add("LWin", 0x5B, "Left Windows", extended=True)
_add("RWin", 0x5C, "Right Windows", extended=True)

_add("NumpadDot", 0x6E, "Numpad .")
_add("NumpadDiv", 0x6F, "Numpad /", extended=True)
_add("NumpadMult", 0x6A, "Numpad *")
_add("NumpadAdd", 0x6B, "Numpad +")
_add("NumpadSub", 0x6D, "Numpad -")
_add("NumpadEnter", 0x0D, "Numpad Enter", extended=True)

_add("Semicolon", 0xBA, ";")
_add("Equals", 0xBB, "=")
_add("Comma", 0xBC, ",")
_add("Minus", 0xBD, "-")
_add("Period", 0xBE, ".")
_add("Slash", 0xBF, "/")
_add("Backtick", 0xC0, "`")
_add("LBracket", 0xDB, "[")
_add("Backslash", 0xDC, "\\")
_add("RBracket", 0xDD, "]")
_add("Quote", 0xDE, "'")

_add("VolumeMute", 0xAD, "Volume Mute", extended=True)
_add("VolumeDown", 0xAE, "Volume Down", extended=True)
_add("VolumeUp", 0xAF, "Volume Up", extended=True)
_add("MediaNext", 0xB0, "Next Track", extended=True)
_add("MediaPrev", 0xB1, "Previous Track", extended=True)
_add("MediaPlay", 0xB3, "Play/Pause", extended=True)

_add("MouseLeft", 0x01, "Left Button", mouse=True)
_add("MouseRight", 0x02, "Right Button", mouse=True)
_add("MouseMiddle", 0x04, "Middle Button", mouse=True)
_add("MouseX1", 0x05, "Side Button 1 (Back)", mouse=True)
_add("MouseX2", 0x06, "Side Button 2 (Forward)", mouse=True)
_add("WheelUp", 0, "Wheel Up", mouse=True, wheel=True)
_add("WheelDown", 0, "Wheel Down", mouse=True, wheel=True)
_add("WheelLeft", 0, "Wheel Left", mouse=True, wheel=True)
_add("WheelRight", 0, "Wheel Right", mouse=True, wheel=True)

MODIFIERS = ("ctrl", "alt", "shift", "win")


def describe(key: str, modifiers: list[str] | tuple[str, ...] = ()) -> str:
    parts = [m.capitalize() for m in MODIFIERS if m in modifiers]
    parts.append(KEYS[key].label)
    return "+".join(parts)
