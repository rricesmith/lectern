"""Reader and module registration, and loading of project-local plugins.

Decorators only mark a class; registration is explicit (Registry.add), so every context gets a
fresh registry and loading the same plugin twice in one process (tests) cannot leak state.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

from . import NAME
from .config import RESERVED_MODULE_NAMES
from .errors import ConfigError

SHAPES = ("document", "document-meta", "thread-store", "checkpoint", "figure", "artifact",
          "question", "run")
REQUIRED = object()


def reader(name: str, *, shape: str):
    if shape not in SHAPES:
        raise ValueError(f"unknown reader shape {shape!r}; expected one of {', '.join(SHAPES)}")

    def mark(cls):
        cls.reader_name = name
        cls.reader_shape = shape
        return cls
    return mark


def module(cls):
    cls.is_lectern_module = True
    return cls


def _type_name(kind) -> str:
    if isinstance(kind, tuple):
        return " or ".join(k.__name__ for k in kind)
    return kind.__name__


def read_options(options: dict, schema: dict, where: str) -> dict:
    """Validate a reader's options. `schema` maps key -> (type or tuple of types, default);
    a default of REQUIRED makes the key mandatory. Unknown keys are errors."""
    for key in options:
        if key not in schema:
            raise ConfigError(f"{where}.{key}: unknown option; allowed: "
                              f"{', '.join(schema) or '(none)'}")
    out = {}
    for key, (kind, default) in schema.items():
        if key in options:
            value = options[key]
            if not isinstance(value, kind):
                raise ConfigError(f"{where}.{key}: must be {_type_name(kind)}")
            out[key] = value
        elif default is REQUIRED:
            raise ConfigError(f"{where}.{key}: required")
        else:
            out[key] = default
    return out


def _builtin_classes() -> list:
    """Built-in readers and modules. Imported here, not at module level, to avoid cycles."""
    from .modules.checkpoints.module import CheckpointsModule
    from .modules.checkpoints.reader import MarkdownCheckpoints
    from .modules.figures.manifest import FigureManifest
    from .modules.figures.module import FiguresModule
    from .modules.map.module import MapModule
    from .modules.reviewer.documents import MarkdownDocuments
    from .modules.reviewer.latex.reader import LatexDocuments
    from .modules.reviewer.module import ReviewerModule
    from .modules.runs.module import RunsModule
    from .modules.runs.reader import MarkdownRuns
    return [CheckpointsModule, MarkdownCheckpoints, FigureManifest, FiguresModule,
            LatexDocuments, MapModule, MarkdownDocuments, ReviewerModule, MarkdownRuns,
            RunsModule]


class Registry:
    def __init__(self):
        self.readers = {}
        self.modules = {}
        self._origins = {}

    @classmethod
    def with_builtins(cls) -> "Registry":
        registry = cls()
        for klass in _builtin_classes():
            registry.add(klass, "built-in")
        return registry

    def add(self, klass, origin: str) -> None:
        if "reader_name" in klass.__dict__:
            self._put(self.readers, "reader", klass.reader_name, klass, origin)
        if klass.__dict__.get("is_lectern_module"):
            name = getattr(klass, "name", "")
            if not name:
                raise ConfigError(f"{origin}: module class {klass.__name__} has no name")
            if name in RESERVED_MODULE_NAMES:
                raise ConfigError(f"{origin}: the module name {name!r} is reserved for the "
                                  "home page")
            self._put(self.modules, "module", name, klass, origin)

    def _put(self, table: dict, kind: str, name: str, klass, origin: str) -> None:
        if name in table:
            raise ConfigError(f"{origin}: {kind} {name!r} is already registered by "
                              f"{self._origins[(kind, name)]}")
        table[name] = klass
        self._origins[(kind, name)] = origin

    def reader(self, name: str, shape: str):
        klass = self.readers.get(name)
        if klass is None:
            raise ConfigError(f"no reader named {name!r}; registered: "
                              f"{', '.join(sorted(self.readers)) or '(none)'}")
        if klass.reader_shape != shape:
            raise ConfigError(f"reader {name!r} has shape {klass.reader_shape!r}, "
                              f"but {shape!r} is needed here")
        return klass

    def module(self, name: str):
        klass = self.modules.get(name)
        if klass is None:
            raise ConfigError(f"modules.{name}: no module named {name!r}; registered: "
                              f"{', '.join(sorted(self.modules)) or '(none)'}")
        return klass


def load_plugins(directory: Path, registry: Registry) -> list:
    """Import every *.py in `directory` (sorted) and register the readers and modules each one
    defines. Classes a plugin merely imports are not registered again."""
    directory = Path(directory)
    digest = hashlib.sha1(str(directory.resolve()).encode("utf-8")).hexdigest()[:8]
    loaded = []
    for path in sorted(directory.glob("*.py")):
        mod_name = f"{NAME}_plugin_{digest}_{path.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception as exc:
            sys.modules.pop(mod_name, None)
            raise ConfigError(f"plugin {path.name} failed to import: {exc!r}") from exc
        for value in list(vars(mod).values()):
            if isinstance(value, type) and value.__module__ == mod_name:
                registry.add(value, f"plugin {path.name}")
        loaded.append(path)
    return loaded
