"""The only places where profile data becomes AutoHotkey source text."""

from ...keys import KEYS
from ...model import Chord, Target

_AHK_NAMES = {
    "MouseLeft": "LButton",
    "MouseRight": "RButton",
    "MouseMiddle": "MButton",
    "MouseX1": "XButton1",
    "MouseX2": "XButton2",
    "Volume" + "Mute": "Volume_Mute",
    "VolumeDown": "Volume_Down",
    "VolumeUp": "Volume_Up",
    "MediaNext": "Media_Next",
    "MediaPrev": "Media_Prev",
    "MediaPlay": "Media_Play_Pause",
}
# Punctuation is addressed by virtual-key code, so no character ever needs escaping.
_BY_CODE = ("Semicolon", "Equals", "Comma", "Minus", "Period", "Slash", "Backtick",
            "LBracket", "Backslash", "RBracket", "Quote")
_PREFIX = {"ctrl": "^", "alt": "!", "shift": "+", "win": "#"}


def key_name(name: str) -> str:
    key = KEYS[name]  # KeyError for anything not on the fixed list
    if name in _BY_CODE:
        return f"vk{key.vk:02X}"
    return _AHK_NAMES.get(name, name)


def hotkey(chord: Chord) -> str:
    """A wildcard hotkey, so it still fires while another key is being held."""
    return "*" + "".join(_PREFIX[m] for m in chord.modifiers) + key_name(chord.key)


def emergency_hotkeys(chord: Chord) -> list[str]:
    result = [hotkey(chord)]
    # Windows turns Ctrl+Pause into Ctrl+Break.
    if chord.key == "Pause" and "ctrl" in chord.modifiers:
        result.append(result[0].replace("Pause", "CtrlBreak"))
    return result


def string(value: str) -> str:
    """A double-quoted AutoHotkey v2 string literal."""
    if any(not c.isprintable() and c not in "\t\r\n" for c in value):
        raise ValueError("control characters are not allowed")
    for old, new in (("`", "``"), ('"', '`"'), (";", "`;"), ("\r", "`r"), ("\n", "`n"), ("\t", "`t")):
        value = value.replace(old, new)
    return f'"{value}"'


def window_condition(target: Target) -> str:
    """A WinActive() title expression, as a string literal."""
    parts = [target.title] if target.title else []
    if target.window_class:
        parts.append(f"ahk_class {target.window_class}")
    program = target.path or target.exe
    if program:
        parts.append(f"ahk_exe {program}")
    return string(" ".join(parts))


def comment(value: str) -> str:
    """Text for the rest of a comment line: it must not be able to end the line."""
    return "".join(c for c in value if c.isprintable())[:80]
