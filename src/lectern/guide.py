"""Render the starter config and the project's agent guide from templates."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from . import NAME
from .config import CONFIG_FILENAME


def _template(name: str) -> str:
    return (resources.files(__package__) / "templates" / name).read_text(encoding="utf-8")


def render_config(title: str) -> str:
    # A JSON string literal is a valid TOML basic string for any title.
    return (_template("config.toml").replace("{{name}}", NAME)
            .replace("{{title}}", json.dumps(title, ensure_ascii=False)))


def _rel(ctx, path: Path) -> str:
    try:
        rel = Path(path).resolve().relative_to(ctx.root.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()
    return rel or "."


def render_agent_guide(ctx) -> str:
    cfg = ctx.config
    agents = [p for p in cfg.people.values() if p.role == "agent"]
    agent = agents[0].key if agents else "AGENT"
    people = "\n".join(f"| `{p.key}` | {p.name} | {p.role} |" for p in cfg.people.values())
    rows = [f"| Config | `{CONFIG_FILENAME}` |"]
    if cfg.plugins is not None:
        rows.append(f"| Plugin readers | `{_rel(ctx, cfg.plugins)}/*.py` |")
    for name, path in ctx.roots.items():
        rows.append(f"| File root `{name}`, served at `/files/{name}/` | `{_rel(ctx, path)}` |")
    for module in ctx.modules.values():
        documents = module.options.get("documents")
        if isinstance(documents, str):
            rows.append(f"| {module.title}: documents | `{documents}` |")
        store = module.thread_store()
        rows.append(f"| {module.title}: live threads | `{store.live}` |")
        if store.archive:
            rows.append(f"| {module.title}: archived threads (read-only) | `{store.archive}` |")
        if store.create and store.create != store.live:
            rows.append(f"| {module.title}: where new thread files are created "
                        f"| `{store.create}` |")
    return (_template("agent-guide.md")
            .replace("{{name}}", NAME)
            .replace("{{title}}", cfg.title)
            .replace("{{people}}", people)
            .replace("{{files}}", "\n".join(rows))
            .replace("{{reviewer}}", cfg.reviewer.key)
            .replace("{{agent}}", agent))
