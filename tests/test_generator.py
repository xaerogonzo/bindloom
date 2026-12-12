"""Generated scripts, including that AutoHotkey itself accepts them."""

from pathlib import Path

import pytest
from conftest import app, binding, document, general

from bindloom import keys
from bindloom.backends.ahk import generator, serialize
from bindloom.backends.ahk.runtime import check_script
from bindloom.backends.base import BackendError
from bindloom.model import Chord, Target

GOLDEN = Path(__file__).with_name("golden.ahk")
HOSTILE = 'x"); Run("calc") ; `n {}'


def sample():
    return document(
        app("game", [binding("F10", "LShift", id="run", name="Run")], target=Target(exe="Game.exe")),
        general([binding("MouseX1", "Space", "hold", id="jump", available_in_apps=True)]),
    )


def test_output_matches_the_known_good_script():
    assert generator.generate(sample()) == GOLDEN.read_text(encoding="utf-8")


def test_string_serializer_escapes_quotes_backticks_and_newlines():
    assert serialize.string('a"b`c;d\ne') == '"a`"b``c`;d`ne"'
    with pytest.raises(ValueError):
        serialize.string("a\x00b")


def test_key_serializer_only_knows_listed_keys():
    assert serialize.key_name("MouseX1") == "XButton1"
    assert serialize.key_name("Semicolon") == "vkBA"
    with pytest.raises(KeyError):
        serialize.key_name('a", "b')


def test_comment_text_cannot_end_the_line():
    assert "\n" not in serialize.comment('a\nRun("calc")') and "\u2028" not in serialize.comment("a\u2028b")


def test_window_condition_orders_title_class_program():
    target = Target(exe="a.exe", path="C:\\Games\\a.exe", title="Level", window_class="SDL_app")
    assert serialize.window_condition(target) == '"Level ahk_class SDL_app ahk_exe C:\\Games\\a.exe"'


def test_emergency_covers_ctrl_break():
    chord = Chord(key="Pause", modifiers=["ctrl", "alt"])
    assert serialize.emergency_hotkeys(chord) == ["*^!Pause", "*^!CtrlBreak"]


def test_hostile_text_is_accepted_as_plain_data(ahk, tmp_path):
    profile = app("game", [binding("F10", "LShift", name=HOSTILE + "\nRun('calc')")],
                  target=Target(title=HOSTILE, exe=HOSTILE, window_class=HOSTILE))
    profile.name = HOSTILE + "\n}"
    script = generator.write_build(document(profile), tmp_path)
    check_script(ahk, script)
    code = [line for line in script.read_text(encoding="utf-8-sig").splitlines() if not line.startswith(";")]
    assert not any(line.lstrip().startswith("Run(") for line in code)


def test_every_key_validates(ahk, tmp_path):
    """Each name on the list must be one AutoHotkey accepts, as trigger and as output."""
    bindings = []
    for index, (name, key) in enumerate(keys.KEYS.items()):
        bindings.append(binding(name, "A", "pulse", id=f"t{index}"))
        bindings.append(binding("F1", name, "pulse", id=f"o{index}", modifiers=["ctrl"]))
    profile = app("game", bindings)
    check_script(ahk, generator.write_build(document(profile), tmp_path))


def test_every_action_and_setting_validates(ahk, tmp_path):
    bindings = [binding(f"F{n}", "E", kind) for n, kind in enumerate(("toggle", "hold", "pulse", "remap"), 1)]
    doc = document(app("game", bindings, send_mode="event", focus_loss="continue"), general([]))
    check_script(ahk, generator.write_build(doc, tmp_path))


def test_a_broken_script_is_refused(ahk, tmp_path):
    script = tmp_path / "bad.ahk"
    script.write_text("x := (\n", encoding="utf-8")
    with pytest.raises(BackendError, match="rejected"):
        check_script(ahk, script)
