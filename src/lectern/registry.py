"""The registry of projects on this computer: `<home>/projects.json`.

`<home>` is `~/.lectern`, or the directory named by the `LECTERN_HOME` environment variable. The
file is a JSON object `{"projects": [{"path": <absolute project root>, "port": <int>}, ...]}`
in registration order; a project's index in that list is how the hub names it. Each project
keeps the port it was given when it was registered (the lowest free one from FIRST_PORT up), so
a bookmarked project page keeps working. Nothing else about a project is stored here: its title
and status are read from the project itself whenever they are shown.

Registering writes only this file, never into the project. Writes go through
`safewrite.update`, UTF-8 with `\\n`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import NAME, safewrite
from .errors import BadRequest, ConfigError

HOME_ENV = f"{NAME.upper()}_HOME"
REGISTRY_FILENAME = "projects.json"
FIRST_PORT = 8770


def home() -> Path:
    """The directory holding the registry and the hub's logs."""
    override = os.environ.get(HOME_ENV)
    return Path(override) if override else Path.home() / f".{NAME}"


def registry_path() -> Path:
    return home() / REGISTRY_FILENAME


def logs_dir() -> Path:
    return home() / "logs"


def folder_key(path) -> str:
    """How two spellings of one folder compare: resolved, and case-folded where the file system
    is case-insensitive (Windows)."""
    return os.path.normcase(str(Path(path).resolve()))


def _parse(text: str) -> list:
    """The entries in the registry's text ("" when the file does not exist yet)."""
    if not text.strip():
        return []
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ConfigError(f"{registry_path()}: not valid JSON ({exc})") from None
    projects = data.get("projects") if isinstance(data, dict) else None
    if not isinstance(projects, list):
        raise ConfigError(f"{registry_path()}: expected an object with a \"projects\" list")
    entries = []
    for n, entry in enumerate(projects):
        if (not isinstance(entry, dict) or not isinstance(entry.get("path"), str)
                or not isinstance(entry.get("port"), int)):
            raise ConfigError(f"{registry_path()}: projects[{n}] needs a string path and an "
                              "integer port")
        entries.append({"path": entry["path"], "port": entry["port"]})
    return entries


def _render(entries: list) -> str:
    return json.dumps({"projects": entries}, ensure_ascii=False, indent=2) + "\n"


def load() -> list:
    """Every registered project, `[{"path", "port"}]`, in registration order."""
    text, _sha = safewrite.read_file(registry_path())
    return _parse(text)


def _change(edit):
    """Read the registry, let `edit(entries)` change the list in place and return a result, and
    write the list back when it changed. The write is sha-checked against the read, so a
    concurrent change from another process is refused (409) rather than silently lost."""
    path = registry_path()
    text, sha = safewrite.read_file(path)
    entries = _parse(text)
    before = [dict(e) for e in entries]
    value = edit(entries)
    if entries != before:
        new_text = _render(entries)
        safewrite.update(path, sha, lambda _current: new_text)
    return value


def project_root(directory) -> Path:
    """`directory` resolved, after checking it holds a project's config file."""
    from .config import CONFIG_FILENAME
    root = Path(directory).resolve()
    if not (root / CONFIG_FILENAME).is_file():
        raise BadRequest(f"{root} has no {CONFIG_FILENAME}; run `{NAME} init` there first")
    return root


def register(directory) -> tuple[dict, bool]:
    """Add the project at `directory` (which must hold a config file). Returns (entry, added):
    a project already registered keeps its entry and port, and `added` is False."""
    root = project_root(directory)

    def edit(entries):
        for entry in entries:
            if folder_key(entry["path"]) == folder_key(root):
                return dict(entry), False
        taken = {e["port"] for e in entries}
        port = FIRST_PORT
        while port in taken:
            port += 1
        entry = {"path": str(root), "port": port}
        entries.append(entry)
        return dict(entry), True

    return _change(edit)


def unregister(directory) -> dict | None:
    """Remove the project at `directory` (it need not exist any more). Returns the removed
    entry, or None when it was not registered. Its port becomes free for the next project."""
    def edit(entries):
        for n, entry in enumerate(entries):
            if folder_key(entry["path"]) == folder_key(directory):
                return entries.pop(n)
        return None

    return _change(edit)
