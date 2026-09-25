"""Context: the loaded project -- config, registry, file roots, enabled modules, threads."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import Config, find_config, load_config
from .errors import ConfigError, NotFound
from .plugins import Registry, load_plugins
from .threads.service import ThreadService


@dataclass
class Context:
    config: Config
    registry: Registry
    roots: dict
    modules: dict = field(default_factory=dict)
    threads: object = None

    @property
    def root(self) -> Path:
        return self.config.root

    @property
    def people(self) -> dict:
        return self.config.people

    def module(self, name: str):
        found = self.modules.get(name)
        if found is None:
            raise NotFound(f"no module named {name!r} is enabled")
        return found


def load_context(start=None, *, roots_override=None) -> Context:
    start = Path.cwd() if start is None else Path(start)
    config_path = start if start.is_file() else find_config(start)
    config = load_config(config_path)
    registry = Registry.with_builtins()
    if config.plugins is not None:
        if not config.plugins.is_dir():
            raise ConfigError(f"project.plugins: {config.plugins} is not a directory")
        load_plugins(config.plugins, registry)
    roots = dict(config.roots)
    roots.update({name: Path(path) for name, path in (roots_override or {}).items()})
    ctx = Context(config=config, registry=registry, roots=roots)
    ctx.threads = ThreadService(ctx)
    for name, module_config in config.modules.items():
        # An explicit `enabled = false` needs no registered class at all (the architecture
        # spec's own §4 example, [modules.questions] enabled = false, names a module no plugin
        # registers in P1); anything else -- true, or unspecified (falling back to the class's
        # own default_enabled) -- still requires the class to exist.
        if module_config.enabled is False:
            continue
        klass = registry.module(name)
        enabled = klass.default_enabled if module_config.enabled is None else module_config.enabled
        if enabled:
            ctx.modules[name] = klass(ctx, module_config.options)
    return ctx
