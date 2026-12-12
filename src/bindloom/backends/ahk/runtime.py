"""Running and supervising AutoHotkey."""

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from ... import validate, winrelease
from ...model import Document
from ..base import BackendError, Capabilities, Event, EventHandler
from . import discovery, generator

PROTOCOL = 1
PING_SECONDS = 2.0
KEEP_BUILDS = 5
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def check_script(exe: Path, script: Path) -> None:
    """Syntax check with /validate, which loads the script without running it."""
    result = subprocess.run(
        [str(exe), "/ErrorStdOut=UTF-8", "/validate", str(script)],
        capture_output=True, encoding="utf-8", errors="replace", timeout=30, creationflags=_NO_WINDOW,
    )
    output = (result.stderr + result.stdout).strip()
    if result.returncode != 0 or output:
        raise BackendError(f"AutoHotkey rejected the script:\n{output or result.returncode}")


class Runtime:
    """One AutoHotkey process and the app's mirror of what it is holding down."""

    def __init__(self, exe: Path, script: Path, on_event: EventHandler):
        self.script = script
        self.held: set[str] = set()
        self._on_event = on_event
        self._ready = threading.Event()
        self._armed = threading.Event()
        self._closed = threading.Event()
        self._expected_exit = False
        self._write_lock = threading.Lock()
        self._errors: list[str] = []
        self.process = subprocess.Popen(
            [str(exe), "/ErrorStdOut=UTF-8", str(script), str(os.getpid())],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", bufsize=1, creationflags=_NO_WINDOW,
        )
        for target in (self._read_events, self._read_errors, self._ping):
            threading.Thread(target=target, daemon=True).start()

    @property
    def running(self) -> bool:
        return self.process.poll() is None

    def send(self, command: str) -> None:
        with self._write_lock:
            try:
                self.process.stdin.write(json.dumps({"v": PROTOCOL, "cmd": command}) + "\n")
                self.process.stdin.flush()
            except (OSError, ValueError):
                pass  # the reader thread notices the exit

    def wait_ready(self, timeout: float = 10) -> None:
        self._wait(self._ready, timeout, "start")

    def arm(self, timeout: float = 5) -> None:
        self.send("arm")
        self._wait(self._armed, timeout, "arm")

    def _wait(self, event: threading.Event, timeout: float, what: str) -> None:
        deadline = time.monotonic() + timeout
        while not event.wait(0.02):
            if self._closed.is_set() or time.monotonic() > deadline:
                self.kill()
                detail = "\n".join(self._errors) or "no response"
                raise BackendError(f"AutoHotkey did not {what}:\n{detail}")

    def stop(self, timeout: float = 5) -> None:
        self._expected_exit = True
        self.send("stop")
        try:
            self.process.wait(timeout)
        except subprocess.TimeoutExpired:
            self.kill()
        self._closed.wait(timeout)

    def kill(self) -> None:
        """Forced end. OnExit will not run, so release what it was holding."""
        self._expected_exit = True
        if self.running:
            self.process.kill()
            self.process.wait(5)
        self._closed.wait(5)

    def _read_events(self) -> None:
        for line in self.process.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event: Event = json.loads(line)
                kind = event["type"]
            except (ValueError, TypeError, KeyError):
                self._on_event({"type": "log", "message": line})
                continue
            if kind == "ready":
                self._ready.set()
            elif kind == "armed":
                self._armed.set()
            elif kind == "output":
                (self.held.add if event["down"] else self.held.discard)(event["key"])
            if kind != "pong":
                self._on_event(event)
        code = self.process.wait()
        if self.held:
            winrelease.release(set(self.held))
            self._on_event({"type": "recovered", "keys": sorted(self.held)})
            self.held.clear()
        with self._write_lock:
            try:
                self.process.stdin.close()
            except OSError:
                pass  # unsent bytes for a process that is already gone
        self._closed.set()
        if not self._expected_exit:
            self._on_event({"type": "died", "code": code})

    def _read_errors(self) -> None:
        for line in self.process.stderr:
            if line.strip():
                self._errors.append(line.rstrip())
                self._on_event({"type": "log", "message": line.rstrip()})

    def _ping(self) -> None:
        while not self._closed.wait(PING_SECONDS):
            self.send("ping")


class AhkBackend:
    capabilities = Capabilities(backend="autohotkey", actions=("toggle", "hold", "pulse", "remap"))

    def __init__(self, work_dir: Path, on_event: EventHandler, exe: Path | None = None):
        self.builds = work_dir / "generated"
        self.exe = exe
        self._on_event = on_event
        self._runtime: Runtime | None = None
        self._lock = threading.RLock()

    @property
    def running(self) -> bool:
        return self._runtime is not None and self._runtime.running

    @property
    def held(self) -> set[str]:
        return set(self._runtime.held) if self._runtime else set()

    @property
    def script_path(self) -> Path | None:
        return self._runtime.script if self._runtime else None

    def find_exe(self) -> Path:
        exe = self.exe or discovery.find()
        if not exe or not exe.is_file():
            raise BackendError("AutoHotkey v2 was not found. Install it from https://www.autohotkey.com/.")
        return exe

    def script_text(self, document: Document) -> str:
        return generator.generate(document)

    def apply(self, document: Document) -> None:
        """Replace the running configuration without ever having two armed runtimes."""
        with self._lock:
            problems = validate.errors(document)
            if problems:
                raise BackendError("\n".join(f.message for f in problems))
            exe = self.find_exe()
            script = generator.write_build(document, self._next_build())
            check_script(exe, script)

            new = Runtime(exe, script, self._on_event)  # disarmed: no hotkeys live
            new.wait_ready()
            old = self._runtime
            previous = old.script if old and old.running else None
            if old:
                old.stop()
            try:
                new.arm()
            except BackendError:
                self._runtime = None
                if previous:
                    self._runtime = Runtime(exe, previous, self._on_event)
                    self._runtime.wait_ready()
                    self._runtime.arm()
                raise
            self._runtime = new
            self._prune(keep=script.parent)

    def stop(self) -> None:
        with self._lock:
            if self._runtime:
                self._runtime.stop()
                self._runtime = None

    def release_all(self) -> None:
        runtime = self._runtime
        if runtime and runtime.running:
            runtime.send("release_all")

    def _numbered(self) -> list[Path]:
        if not self.builds.is_dir():
            return []
        found = [p for p in self.builds.glob("runtime_*") if p.name[8:].isdigit()]
        return sorted(found, key=lambda p: int(p.name[8:]))

    def _next_build(self) -> Path:
        existing = self._numbered()
        number = int(existing[-1].name[8:]) + 1 if existing else 1
        return self.builds / f"runtime_{number:04d}"

    def _prune(self, keep: Path) -> None:
        for folder in self._numbered()[:-KEEP_BUILDS]:
            if folder != keep:
                shutil.rmtree(folder, ignore_errors=True)
