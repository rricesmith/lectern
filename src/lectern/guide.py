"""Render the starter config and the project's agent guide from templates."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from . import NAME
from .config import CONFIG_FILENAME
from .files import relative_to_root


def _template(name: str) -> str:
    return (resources.files(__package__) / "templates" / name).read_text(encoding="utf-8")


def render_config(title: str) -> str:
    # A JSON string literal is a valid TOML basic string for any title.
    return (_template("config.toml").replace("{{name}}", NAME)
            .replace("{{title}}", json.dumps(title, ensure_ascii=False)))


def _rel(ctx, path: Path) -> str:
    return relative_to_root(path, ctx.root)


LEGACY_FIGURE_ACTION = (
    "### Add a figure\n\n"
    "Trigger: you make or update a plot.\n\n"
    "1. Save it as SVG and as PNG, side by side, with the same name, so a person can edit the SVG\n"
    "   without asking for a regeneration.\n"
    "2. Reference it from the document's figure list by a path under one of the file roots.")


def _figure_actions(ctx, agent: str) -> str:
    module = ctx.modules.get("figures")
    if module is None:
        return LEGACY_FIGURE_ACTION
    return (_template("agent-guide-figures.md")
            .replace("{{name}}", NAME)
            .replace("{{agent}}", agent)
            .replace("{{manifest}}", getattr(module, "manifest_rel", None) or "the manifest")
            .rstrip("\n"))


CHECKPOINT_COMMANDS = (
    ("status", "who owes what: threads, decisions to make or apply, declared owes"),
    ("checkpoint show latest", "the latest checkpoint (`--json` for the item and its sha)"),
    ("checkpoint list", "every checkpoint, newest first"),
    ("checkpoint template", "print a draft skeleton (JSON)"),
    ("checkpoint new --as {agent} --input -", "write a checkpoint record from a draft piped "
                                              "on stdin"),
    ('checkpoint applied <id> <n> --as {agent} --note "…" --sha <sha>',
     "mark approved decision `n` of a checkpoint as carried out"),
    ("checkpoint ack …, checkpoint decide …", "the reviewer's acts (acknowledge; approve or "
                                              "reject); an agent never runs them"),
)


def _checkpoint_parts(ctx, agent: str) -> dict:
    """The guide's checkpoint text; empty strings when the module is not enabled."""
    module = ctx.modules.get("checkpoints")
    if module is None:
        return {"session": "", "commands": "", "actions": ""}
    session = (f"3. `python -m {NAME} status`: what you owe, including approved decisions to "
               "apply.\n"
               f"4. `python -m {NAME} checkpoint show latest`: where the last session left "
               "off.\n")
    commands = "".join(f"| `python -m {NAME} {cmd.format(agent=agent)}` | {does} |\n"
                       for cmd, does in CHECKPOINT_COMMANDS)
    actions = (_template("agent-guide-checkpoints.md")
               .replace("{{name}}", NAME)
               .replace("{{agent}}", agent)
               .replace("{{reviewer}}", ctx.config.reviewer.key)
               .replace("{{records}}", getattr(module, "records_dir", None) or "checkpoints"))
    return {"session": session, "commands": commands, "actions": actions}


def render_agent_guide(ctx) -> str:
    cfg = ctx.config
    agents = [p for p in cfg.people.values() if p.role == "agent"]
    agent = agents[0].key if agents else "AGENT"
    parts = _checkpoint_parts(ctx, agent)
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
        records = getattr(module, "records_dir", None)
        if isinstance(records, str):
            rows.append(f"| {module.title}: records | `{records}/` |")
        manifest = getattr(module, "manifest_rel", None)
        if isinstance(manifest, str):
            rows.append(f"| {module.title}: manifest | `{manifest}` |")
        store = module.thread_store()
        rows.append(f"| {module.title}: live threads | `{store.live}` |")
        if store.archive:
            rows.append(f"| {module.title}: archived threads (read-only) | `{store.archive}` |")
        if store.create and store.create != store.live:
            rows.append(f"| {module.title}: where new thread files are created "
                        f"| `{store.create}` |")
    text = (_template("agent-guide.md")
            .replace("{{session_checkpoints}}", parts["session"])
            .replace("{{checkpoint_commands}}", parts["commands"])
            .replace("{{checkpoint_actions}}", parts["actions"])
            .replace("{{figure_actions}}", _figure_actions(ctx, agent))
            .replace("{{name}}", NAME)
            .replace("{{title}}", cfg.title)
            .replace("{{people}}", people)
            .replace("{{files}}", "\n".join(rows))
            .replace("{{reviewer}}", cfg.reviewer.key)
            .replace("{{agent}}", agent))
    # An empty {{checkpoint_actions}} on the template's last line leaves a blank line behind.
    return text.rstrip("\n") + "\n"
