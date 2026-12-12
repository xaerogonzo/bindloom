# Bindloom

Set up keyboard and mouse automation on Windows by choosing what should happen,
not by writing scripts. Bindloom writes the [AutoHotkey v2](https://www.autohotkey.com/)
script, checks it, runs it and cleans up after it.

**Early development.** Expect rough edges.

## What it does now

- **Toggle**: press once to hold a key down, press again to let go.
- **Hold**: the output stays down while you hold the trigger.
- **Pulse**: one short press.
- **Remap**: one key or button acts as another.
- Profiles per program (by name, path, window title or class) plus a global one.
- Held keys are released when you switch away, stop, or hit the emergency
  shortcut (**Ctrl+Alt+Pause** by default).

## Why Bindloom

- **One supervised runtime** for all profiles, not a pile of separate scripts.
- **Held keys are tracked.** A key shared by two bindings stays down until both
  let go, and the app can recover if the runtime dies.
- **Profiles are plain data** with no AutoHotkey syntax in them.
- **Scripts are generated the same way every time**, validated before use, and a
  replacement only takes over once it has started.

If you want more features today, look at
[KeyTik](https://github.com/Fajar-RahmadJaya/KeyTik).

## Requirements

- Windows 10 or 11
- AutoHotkey v2, installed separately
- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/)

## Run it

```powershell
uv run bindloom
```

To run a profile file without the window:

```powershell
uv run bindloom run examples/notepad.json
```

## Limits worth knowing

- Key release on crashes is **best effort**. If Windows itself fails, or the app
  and the runtime are killed at the same moment, a key can stay down until you
  press and release it.
- A game running as administrator ignores input from a normal program. Bindloom
  never raises its own privileges.
- Online games may forbid automation or treat injected input as cheating. Check
  the rules before using it there.
- Mice with many buttons: Windows only has five standard buttons. Map the others
  to unused keys in your mouse software, then bind those keys.

## Development

```powershell
uv run pytest
```

The live tests send real input (F13–F22 only) and open two small windows. Don't
type or click while they run.

```powershell
$env:BINDLOOM_LIVE = "1"; uv run pytest; Remove-Item Env:BINDLOOM_LIVE
```

See [the roadmap](docs/ROADMAP.md). MIT licensed; third-party components are
listed in [THIRD_PARTY.md](THIRD_PARTY.md).
