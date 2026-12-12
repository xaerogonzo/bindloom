import pytest

from bindloom.backends.ahk import discovery
from bindloom.model import Action, Binding, Chord, Document, Profile, Target


def binding(trigger, output, kind="toggle", id=None, modifiers=(), **extra):
    fields = {"trigger": Chord(key=trigger, modifiers=list(modifiers)), "action": Action(type=kind, output=output)}
    if id:
        fields["id"] = id
    return Binding(**fields, **extra)


def app(id, bindings, **extra):
    extra.setdefault("target", Target(exe=f"{id}.exe"))
    return Profile(id=id, name=id, bindings=bindings, **extra)


def general(bindings, id="general"):
    return Profile(id=id, name=id, bindings=bindings)


def document(*profiles):
    return Document(profiles=list(profiles))


@pytest.fixture(scope="session")
def ahk():
    exe = discovery.find()
    if not exe:
        pytest.skip("AutoHotkey v2 is not installed")
    return exe
