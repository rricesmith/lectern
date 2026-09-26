"""Load and validate the project's configuration file (`lectern.toml` at the project root)."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import NAME
from .errors import ConfigError

CONFIG_FILENAME = f"{NAME}.toml"
AGENT_GUIDE_FILENAME = f"{NAME.upper()}.md"
ROLES = ("reviewer", "agent")
SPEAKER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
ROOT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
MODULE_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
TOP_LEVEL_KEYS = ("project", "people", "roots", "modules")
PROJECT_KEYS = ("title", "plugins")
PERSON_KEYS = ("name", "role")
RESERVED_MODULE_NAMES = ("home",)   # "#/" is the home page, never a module


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    role: str

    def to_json(self) -> dict:
        return {"key": self.key, "name": self.name, "role": self.role}


@dataclass(frozen=True)
class ModuleConfig:
    name: str
    enabled: bool | None  # None: not stated, the module class's default applies
    options: dict


@dataclass(frozen=True)
class Config:
    path: Path
    root: Path
    title: str
    people: dict
    plugins: Path | None
    roots: dict
    modules: dict

    @property
    def reviewer(self) -> Person:
        return next(p for p in self.people.values() if p.role == "reviewer")

    @property
    def speakers(self) -> list:
        return list(self.people)


def find_config(start: Path) -> Path:
    here = Path(start).resolve()
    for folder in (here, *here.parents):
        candidate = folder / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
    raise ConfigError(f"no {CONFIG_FILENAME} in {here} or any parent directory")


def _table(value, where: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{where}: must be a table")
    return value


def _string(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}: must be a non-empty string")
    return value


def _relative(root: Path, value, where: str) -> Path:
    text = _string(value, where)
    if Path(text).is_absolute() or text.startswith(("/", "\\")):
        raise ConfigError(f"{where}: must be a path relative to the project root, got {text!r}")
    return root / text


def load_config(path: Path) -> Config:
    path = Path(path).resolve()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"{path}: not found") from None
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path.name}: {exc}") from None
    root = path.parent

    unknown = [k for k in data if k not in TOP_LEVEL_KEYS]
    if unknown:
        raise ConfigError(f"{path.name}: unknown top-level key(s) {', '.join(unknown)}; "
                          f"allowed: {', '.join(TOP_LEVEL_KEYS)}")

    project = _table(data.get("project", {}), "project")
    for key in project:
        if key not in PROJECT_KEYS:
            raise ConfigError(f"project.{key}: unknown key; allowed: {', '.join(PROJECT_KEYS)}")
    title = _string(project["title"], "project.title") if "title" in project else root.name
    plugins = (_relative(root, project["plugins"], "project.plugins")
               if "plugins" in project else None)

    people = {}
    for key, entry in _table(data.get("people", {}), "people").items():
        where = f"people.{key}"
        if not SPEAKER_RE.match(key):
            raise ConfigError(f"{where}: speaker labels must match {SPEAKER_RE.pattern}")
        entry = _table(entry, where)
        for k in entry:
            if k not in PERSON_KEYS:
                hint = (" (put 'plugins' under [project]: TOML assigns a key written after a "
                        "table header to that table)") if k == "plugins" else ""
                raise ConfigError(f"{where}.{k}: unknown key; allowed: name, role{hint}")
        name = _string(entry.get("name"), f"{where}.name")
        role = entry.get("role")
        if role not in ROLES:
            raise ConfigError(f"{where}.role: must be one of {', '.join(ROLES)}")
        people[key] = Person(key, name, role)
    reviewers = [p for p in people.values() if p.role == "reviewer"]
    if len(reviewers) != 1:
        raise ConfigError(f"people: exactly one person must have role \"reviewer\", "
                          f"found {len(reviewers)}")

    roots = {}
    for name, value in _table(data.get("roots", {"project": "."}), "roots").items():
        if not ROOT_NAME_RE.match(name):
            raise ConfigError(f"roots.{name}: root names must match {ROOT_NAME_RE.pattern}")
        roots[name] = _relative(root, value, f"roots.{name}")

    modules = {}
    for name, entry in _table(data.get("modules", {}), "modules").items():
        where = f"modules.{name}"
        if not MODULE_NAME_RE.match(name):
            raise ConfigError(f"{where}: module names must match {MODULE_NAME_RE.pattern}")
        if name in RESERVED_MODULE_NAMES:
            raise ConfigError(f"{where}: the name {name!r} is reserved for the home page")
        options = dict(_table(entry, where))
        enabled = options.pop("enabled", None)
        if enabled is not None and not isinstance(enabled, bool):
            raise ConfigError(f"{where}.enabled: must be true or false")
        modules[name] = ModuleConfig(name, enabled, options)

    return Config(path=path, root=root, title=title, people=people, plugins=plugins,
                  roots=roots, modules=modules)
