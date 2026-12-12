"""Command line entry point. With no command it opens the window."""

import argparse
import sys
import time
from pathlib import Path

from . import __version__, store, validate
from .backends.ahk.runtime import AhkBackend, check_script
from .backends.ahk import generator
from .backends.base import BackendError


def _load(path: Path):
    if not path.exists():
        raise store.StoreError(f"{path} does not exist.")
    document = store.load(path)
    for finding in validate.check(document):
        print(f"{finding.level}: {finding.message}")
    return document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bindloom", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    for name, help_text in (("check", "validate a profile file"), ("run", "run a profile file")):
        commands.add_parser(name, help=help_text).add_argument("file", type=Path)
    args = parser.parse_args(argv)

    if args.command is None:
        from .ui.app import run_app

        return run_app()

    try:
        document = _load(args.file)
        if validate.errors(document):
            return 1
        backend = AhkBackend(store.data_dir(), lambda event: print(event, flush=True))
        if args.command == "check":
            script = generator.write_build(document, store.data_dir() / "check")
            check_script(backend.find_exe(), script)
            print("OK")
            return 0
        backend.apply(document)
        print("Running. Press Ctrl+C to stop.", flush=True)
        try:
            while backend.running:
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            backend.stop()
        return 0
    except (BackendError, store.StoreError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
