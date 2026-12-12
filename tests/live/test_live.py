"""End-to-end behaviour with real input.

Opt in with BINDLOOM_LIVE=1. Two small windows appear and take focus for a few
seconds. Only F13-F22 are sent, which ordinary programs ignore. Do not type or
click while these run.
"""

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import app, binding, document

from bindloom import keys
from bindloom.backends.ahk import generator
from bindloom.backends.ahk.runtime import AhkBackend
from bindloom.model import Target

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("BINDLOOM_LIVE") != "1", reason="set BINDLOOM_LIVE=1 to send real input"),
]


def down(name):
    return bool(ctypes.windll.user32.GetAsyncKeyState(keys.KEYS[name].vk) & 0x8000)


def until(condition, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


class Driver:
    def __init__(self, exe):
        self.process = subprocess.Popen(
            [str(exe), "/ErrorStdOut", str(Path(__file__).with_name("driver.ahk"))],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
        )
        self._expect_ok()

    def _expect_ok(self):
        assert self.process.stdout.readline().strip() == "ok"

    def __call__(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        self._expect_ok()
        time.sleep(0.15)

    def tap(self, key):
        self(f"send {{{key}}}")

    def close(self):
        self.process.kill()
        self.process.wait(5)


def config(**profile_extra):
    bindings = [
        binding("F13", "F14", id="toggle_a"),
        binding("F15", "F16", "hold", id="hold"),
        binding("F17", "F18", "pulse", id="pulse"),
        binding("F19", "F14", id="toggle_b"),
        binding("F20", "F21", "remap", id="remap"),
    ]
    profile = app("test", bindings, target=Target(title="Bindloom Test A"), press_duration_ms=400, **profile_extra)
    return document(profile)


@pytest.fixture
def driver(ahk):
    d = Driver(ahk)
    d("activate A")
    yield d
    for key in ("F14", "F16", "F18", "F21"):
        d(f"send {{{key} up}}")
    d.close()


@pytest.fixture
def events():
    return []


@pytest.fixture
def backend(ahk, tmp_path, events):
    b = AhkBackend(tmp_path, events.append, exe=ahk)
    yield b
    b.stop()


def test_toggle(backend, driver):
    backend.apply(config())
    driver.tap("F13")
    assert until(lambda: down("F14")) and backend.held == {"F14"}
    driver.tap("F13")
    assert until(lambda: not down("F14")) and backend.held == set()


def test_hold_and_remap_follow_the_trigger(backend, driver):
    backend.apply(config())
    for trigger, output in (("F15", "F16"), ("F20", "F21")):
        driver(f"send {{{trigger} down}}")
        assert until(lambda: down(output))
        driver(f"send {{{trigger} up}}")
        assert until(lambda: not down(output))


def test_pulse_releases_by_itself(backend, driver):
    backend.apply(config())
    driver.tap("F17")
    assert until(lambda: down("F18"))
    assert until(lambda: not down("F18"))


def test_shared_output_stays_down_until_both_let_go(backend, driver):
    backend.apply(config())
    driver.tap("F13")
    driver.tap("F19")
    driver.tap("F13")
    assert down("F14")
    driver.tap("F19")
    assert until(lambda: not down("F14"))


def test_focus_loss_releases_and_return_does_not_press_again(backend, driver):
    backend.apply(config())
    driver.tap("F13")
    assert until(lambda: down("F14"))
    driver("activate B")
    assert until(lambda: not down("F14"))
    driver("activate A")
    time.sleep(0.3)
    assert not down("F14")
    driver.tap("F13")
    assert until(lambda: down("F14")), "the toggle should have been reset to off"


def test_continue_policy_keeps_the_key(backend, driver):
    backend.apply(config(focus_loss="continue"))
    driver.tap("F13")
    driver("activate B")
    time.sleep(0.3)
    assert down("F14")


def test_trigger_does_nothing_in_other_windows(backend, driver):
    backend.apply(config())
    driver("activate B")
    driver.tap("F13")
    time.sleep(0.2)
    assert not down("F14")


def test_reassert_after_someone_else_releases(backend, driver):
    backend.apply(config())
    driver.tap("F13")
    driver("send {F14 up}")
    assert until(lambda: down("F14"))


@pytest.mark.parametrize("how", ["stop", "release_all", "emergency"])
def test_ways_of_letting_go(backend, driver, how):
    backend.apply(config())
    driver.tap("F13")
    assert until(lambda: down("F14"))
    if how == "stop":
        backend.stop()
    elif how == "release_all":
        backend.release_all()
    else:
        driver("send ^!{Pause}")
    assert until(lambda: not down("F14"))


def test_app_recovers_keys_when_the_runtime_is_killed(backend, driver, events):
    backend.apply(config())
    driver.tap("F13")
    assert until(lambda: down("F14") and backend.held == {"F14"})
    backend._runtime.process.kill()
    assert until(lambda: not down("F14"), 5)
    assert until(lambda: any(e["type"] == "died" for e in events))
    assert {"type": "recovered", "keys": ["F14"]} in events


def test_script_releases_when_the_app_dies(ahk, driver, tmp_path):
    script = generator.write_build(config(), tmp_path)
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    runtime = subprocess.Popen([str(ahk), str(script), str(parent.pid)], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, encoding="utf-8")
    try:
        for line in runtime.stdout:
            if '"ready"' in line:
                break
        runtime.stdin.write('{"v":1,"cmd":"arm"}\n')
        runtime.stdin.flush()
        time.sleep(0.3)
        driver.tap("F13")
        assert until(lambda: down("F14"))
        parent.kill()
        assert until(lambda: not down("F14"), 5)
        assert runtime.wait(5) == 0
    finally:
        parent.kill()
        runtime.kill()


def test_reload_leaves_one_runtime_and_nothing_held(backend, driver):
    backend.apply(config())
    first = backend._runtime
    driver.tap("F13")
    backend.apply(config())
    assert not first.running and backend.running
    assert until(lambda: not down("F14"))
    driver.tap("F13")
    assert until(lambda: down("F14"))
