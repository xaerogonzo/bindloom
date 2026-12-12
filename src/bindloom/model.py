"""Declarative profile model. It says what should happen, never how a backend does it."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .keys import KEYS, MODIFIERS

SCHEMA_VERSION = 1

ActionType = Literal["toggle", "hold", "pulse", "remap"]
FocusPolicy = Literal["reset", "continue"]
SendMode = Literal["input", "event"]

ID_PATTERN = r"^[a-z0-9_-]{1,64}$"


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


def _known_key(value: str) -> str:
    if value not in KEYS:
        raise ValueError(f"unknown key or button: {value!r}")
    return value


class Chord(_Model):
    key: str
    modifiers: list[str] = Field(default_factory=list)

    _check_key = field_validator("key")(_known_key)

    @field_validator("modifiers")
    @classmethod
    def _check_modifiers(cls, value: list[str]) -> list[str]:
        unknown = set(value) - set(MODIFIERS)
        if unknown:
            raise ValueError(f"unknown modifier: {', '.join(sorted(unknown))}")
        return [m for m in MODIFIERS if m in value]


class Action(_Model):
    type: ActionType
    output: str

    _check_output = field_validator("output")(_known_key)


class Binding(_Model):
    id: str = Field(default_factory=new_id, pattern=ID_PATTERN)
    name: str = ""
    enabled: bool = True
    trigger: Chord
    action: Action
    # Only meaningful in the global profile: stay active inside app profiles too.
    available_in_apps: bool = False


class Target(_Model):
    """Which window a profile belongs to. Every field that is set must match."""

    exe: str = ""
    path: str = ""
    title: str = ""
    window_class: str = ""

    @field_validator("exe", "path", "title", "window_class")
    @classmethod
    def _check_text(cls, value: str) -> str:
        value = value.strip()
        if not value.isprintable():
            raise ValueError("control characters are not allowed")
        if "ahk_" in value.lower():
            raise ValueError("'ahk_' is not allowed in a window condition")
        return value

    @model_validator(mode="after")
    def _not_empty(self) -> "Target":
        if not (self.exe or self.path or self.title or self.window_class):
            raise ValueError("a target needs a program, title or window class")
        return self


class Profile(_Model):
    id: str = Field(default_factory=new_id, pattern=ID_PATTERN)
    name: str
    enabled: bool = True
    target: Target | None = None  # None means the global profile
    priority: int = 0
    focus_loss: FocusPolicy = "reset"
    send_mode: SendMode = "input"
    press_duration_ms: int = Field(default=30, ge=1, le=5000)
    inter_event_delay_ms: int = Field(default=0, ge=0, le=1000)
    bindings: list[Binding] = Field(default_factory=list)

    @property
    def is_global(self) -> bool:
        return self.target is None


class Document(_Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    emergency: Chord = Field(default_factory=lambda: Chord(key="Pause", modifiers=["ctrl", "alt"]))
    profiles: list[Profile] = Field(default_factory=list)
