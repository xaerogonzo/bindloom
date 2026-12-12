"""Loading and saving the profile document."""

import json
import os
import shutil
from pathlib import Path

from .model import SCHEMA_VERSION, Document


def data_dir() -> Path:
    override = os.environ.get("BINDLOOM_HOME")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "Bindloom"


def default_path() -> Path:
    return data_dir() / "profiles.json"


class StoreError(Exception):
    pass


def load(path: Path) -> Document:
    if not path.exists():
        return Document()
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        version = data.get("schema_version")
        if isinstance(version, int) and version > SCHEMA_VERSION:
            raise StoreError(f"{path} was saved by a newer version of Bindloom.")
        return Document.model_validate(data)
    except (OSError, ValueError, AttributeError) as exc:
        raise StoreError(f"Could not read {path}:\n{exc}") from exc


def save(document: Document, path: Path) -> None:
    """Write atomically, keeping the previous file as <name>.bak."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(document.model_dump_json(indent=2) + "\n", encoding="utf-8")
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    os.replace(temp, path)
