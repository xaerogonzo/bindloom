"""What the rest of Bindloom expects from whatever does the input work."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from ..model import Document

Event = dict  # {"type": str, ...}
EventHandler = Callable[[Event], None]  # may be called from a background thread


class BackendError(Exception):
    pass


@dataclass(frozen=True)
class Capabilities:
    backend: str
    actions: tuple[str, ...]
    mouse: bool = True
    app_profiles: bool = True
    screen_recognition: bool = False
    device_specific_input: bool = False


class Backend(Protocol):
    capabilities: Capabilities

    @property
    def running(self) -> bool: ...

    def script_text(self, document: Document) -> str: ...

    def apply(self, document: Document) -> None:
        """Start, or replace the running configuration. Raises BackendError."""

    def stop(self) -> None: ...

    def release_all(self) -> None: ...
