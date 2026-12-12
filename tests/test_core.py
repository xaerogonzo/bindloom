import pytest
from conftest import app, binding, document, general
from pydantic import ValidationError

from bindloom import resolve, store, validate
from bindloom.model import Binding, Chord, Document, Profile, Target


def messages(doc, level="error"):
    return [f.message for f in validate.check(doc) if f.level == level]


def test_unknown_keys_are_rejected():
    with pytest.raises(ValidationError):
        Chord(key='F10"::Run("calc")')
    with pytest.raises(ValidationError):
        binding("F10", "NotAKey")


def test_ids_cannot_carry_code():
    with pytest.raises(ValidationError):
        Profile(id='x", "y")', name="x")


@pytest.mark.parametrize("fields", [{}, {"exe": "a\nb"}, {"title": "x ahk_exe y.exe"}])
def test_bad_targets_are_rejected(fields):
    with pytest.raises(ValidationError):
        Target(**fields)


def test_duplicate_trigger_is_an_error():
    doc = document(app("game", [binding("F10", "LShift"), binding("F10", "Space")]))
    assert any("bound twice" in m for m in messages(doc))


def test_same_trigger_with_other_modifiers_is_allowed():
    doc = document(app("game", [binding("F10", "LShift"), binding("F10", "Space", modifiers=["ctrl"])]))
    assert messages(doc) == []


def test_wheel_rules():
    assert messages(document(app("g", [binding("WheelUp", "E", "hold")])))
    assert messages(document(app("g", [binding("F9", "WheelUp", "toggle")])))
    assert messages(document(app("g", [binding("WheelUp", "E", "pulse")]))) == []


def test_emergency_shortcut_is_reserved():
    doc = document(app("g", [binding("Pause", "E", modifiers=["alt", "ctrl"])]))
    assert any("emergency" in m for m in messages(doc))


def test_identical_targets_at_one_priority_are_ambiguous():
    target = Target(exe="game.exe")
    doc = document(app("a", [], target=target), app("b", [], target=target))
    assert messages(doc)
    doc.profiles[1].priority = 1
    assert messages(doc) == []


def test_priority_then_specificity():
    doc = document(
        app("by_name", [], target=Target(exe="x.exe")),
        app("by_title", [], target=Target(exe="x.exe", title="Level 1")),
        app("urgent", [], target=Target(exe="x.exe"), priority=5),
    )
    assert [p.id for p in resolve.app_profiles(doc)] == ["urgent", "by_title", "by_name"]


def test_global_binding_reaches_apps_only_when_marked_and_not_overridden():
    doc = document(
        app("game", [binding("F1", "A", id="own")]),
        app("editor", []),
        general([
            binding("F1", "B", id="shared", available_in_apps=True),
            binding("F2", "C", id="private"),
        ]),
    )
    live = {p.binding.id: set(p.live_in) for p in resolve.placements(doc)}
    assert live == {"own": {"game"}, "shared": {"general", "editor"}, "private": {"general"}}


def test_disabled_things_are_left_out():
    doc = document(app("game", [binding("F1", "A", enabled=False)]), app("off", [binding("F2", "B")], enabled=False))
    assert resolve.placements(doc) == []


def test_store_round_trip_keeps_a_backup(tmp_path):
    path = tmp_path / "profiles.json"
    doc = document(app("game", [binding("F10", "LShift", id="run")]))
    store.save(doc, path)
    assert store.load(path) == doc
    doc.profiles[0].name = "Renamed"
    store.save(doc, path)
    assert store.load(path.with_name("profiles.json.bak")).profiles[0].name == "game"


@pytest.mark.parametrize("text", ["not json", "[]", '{"schema_version": 99}', '{"schema_version": 1, "extra": 1}'])
def test_broken_files_raise_a_readable_error(tmp_path, text):
    path = tmp_path / "profiles.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(store.StoreError):
        store.load(path)


def test_empty_document_when_nothing_saved(tmp_path):
    assert store.load(tmp_path / "none.json") == Document()
    assert Binding(trigger=Chord(key="A"), action={"type": "hold", "output": "B"}).id
