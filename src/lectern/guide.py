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


FORMATS = ("markdown", "latex")
MARKDOWN_SOURCE = "\n".join([
    'reader = "markdown-documents"',
    'documents = "docs/*.md"',
    'exclude = []',
    "# Plain-text cross-references that become links: each pattern a regular expression with a",
    "# named group `item` (an item id, or its number) or `figure` (a figure id). Uncomment to use.",
    "# [[modules.reviewer.references]]",
    "# pattern = '§\\s?(?P<item>\\d+)'",
    "# [[modules.reviewer.references]]",
    "# pattern = 'Sections? (?P<item>\\d+)'"])


def latex_source(main: str | None) -> str:
    """The reviewer's source lines for a LaTeX project."""
    if main is None:
        line = ('main = "main.tex"                  # change to your main file (the one with '
                '\\documentclass)')
    else:
        line = f"main = {json.dumps(main, ensure_ascii=False)}"
        line += " " * max(1, 35 - len(line)) + "# the file with \\documentclass"
    return "\n".join([
        'reader = "latex-documents"', line,
        '# split = "auto"                   # what one item is: auto | file | chapter | section',
        '# notes = ["todo"]                 # note markers: command names, or '
        '"textcolor:<colour>"'])


def render_config(title: str, fmt: str = "markdown", main: str | None = None) -> str:
    # A JSON string literal is a valid TOML basic string for any title.
    source = latex_source(main) if fmt == "latex" else MARKDOWN_SOURCE
    cite = ("\\label{fig:<id>} in the figure environment" if fmt == "latex"
            else "**Figure <id>**")
    return (_template("config.toml").replace("{{name}}", NAME)
            .replace("{{title}}", json.dumps(title, ensure_ascii=False))
            .replace("{{reviewer_source}}", source)
            .replace("{{figure_cite}}", cite))


# Where the starter config puts the figure manifest; `init` writes an empty one there.
FIGURE_MANIFEST = "figures/manifest.md"


def render_figure_manifest() -> str:
    """The starter figure manifest: a heading and one example entry inside a comment."""
    return _template("figure-manifest.md")


def source_format(ctx) -> str:
    """"latex" when the reviewer reads LaTeX, else "markdown"."""
    reviewer = ctx.modules.get("reviewer")
    reader_ = getattr(reviewer, "reader", None)
    return getattr(reader_, "source_format", "markdown")


def _rel(ctx, path: Path) -> str:
    return relative_to_root(path, ctx.root)


LEGACY_FIGURE_ACTION = (
    "### Add a figure\n\n"
    "Trigger: you make or update a plot.\n\n"
    "1. Save it as SVG and as PNG, side by side, with the same name, so a person can edit the SVG\n"
    "   without asking for a regeneration.\n"
    "2. Reference it from the document's figure list by a path under one of the file roots.")
LEGACY_FIGURE_ACTION_LATEX = LEGACY_FIGURE_ACTION.replace(
    "2. Reference it from the document's figure list by a path under one of the file roots.",
    "2. Include it with `\\includegraphics` from a path under one of the file roots.")


def _figure_actions(ctx, agent: str) -> str:
    module = ctx.modules.get("figures")
    latex = source_format(ctx) == "latex"
    if module is None:
        return LEGACY_FIGURE_ACTION_LATEX if latex else LEGACY_FIGURE_ACTION
    name = "agent-guide-figures-latex.md" if latex else "agent-guide-figures.md"
    return (_template(name)
            .replace("{{name}}", NAME)
            .replace("{{agent}}", agent)
            .replace("{{manifest}}", getattr(module, "manifest_rel", None) or "the manifest")
            .rstrip("\n"))


def _run_actions(ctx, agent: str) -> str:
    """The guide's "Record a run" action; empty when the runs module is not enabled."""
    module = ctx.modules.get("runs")
    if module is None:
        return ""
    return ("\n\n" + _template("agent-guide-runs.md")
            .replace("{{name}}", NAME)
            .replace("{{agent}}", agent)
            .replace("{{runs}}", getattr(module, "records_dir", None) or "the runs directory")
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


DOCUMENTS_RULE = (
    "- {{name}} never edits documents. When a thread asks for a change, make it in the document\n"
    "  yourself, then reply in the thread saying what changed.")
DOCUMENTS_RULE_EDITING = (
    "- {{name}} writes a document only when the reviewer edits it from the page (see \"Review the\n"
    "  reviewer's edits\"). When a thread asks for a change, make it in the document yourself,\n"
    "  then reply in the thread saying what changed. Re-read a document right before you edit\n"
    "  it: the reviewer may have changed it from the page since you last read it.")
LOCK_RULE = (
    "- A `*.md.lock` file next to a thread file is transient (created and removed around each\n"
    "  write); projects may add `*.md.lock` to `.gitignore`.")
LOCK_RULE_EDITING = (
    "- A `*.lock` file next to a thread file or a document is transient (created and removed\n"
    "  around each write); projects may add `*.lock` to `.gitignore`.")
EDIT_COMMANDS = (
    ("edits --state unreviewed", "the reviewer's edits waiting for your review, each with where "
                                 "its block is now and a diff of its source"),
    ('edits accept <id>... --as {agent} [--note "…"]', "accept edits; `--note` says what you "
                                                       "fixed in them"),
    ('edits flag <id> --as {agent} --text "…" [--quote Q]', "open a thread on an edit that "
                                                            "needs the reviewer"),
)
LATEX_CHECK = ("   - that references and labels still resolve (`python -m {{name}} check` lists "
               "any that do not);\n")


def _edit_parts(ctx, agent: str) -> dict:
    """The guide's text for the reviewer's edits; the text without them while editing is off."""
    if not getattr(ctx.modules.get("reviewer"), "editing", False):
        return {"rule": DOCUMENTS_RULE, "lock": LOCK_RULE, "session": [], "commands": "",
                "actions": ""}
    commands = "".join(f"| `python -m {NAME} {cmd.format(agent=agent)}` | {does} |\n"
                       for cmd, does in EDIT_COMMANDS)
    actions = (_template("agent-guide-reviewer-edits.md")
               .replace("{{latex_check}}", LATEX_CHECK if source_format(ctx) == "latex" else "")
               .replace("{{name}}", NAME)
               .replace("{{agent}}", agent))
    return {"rule": DOCUMENTS_RULE_EDITING, "lock": LOCK_RULE_EDITING,
            "session": [f"`python -m {NAME} edits --state unreviewed`: the reviewer's edits to "
                        "review."],
            "commands": commands, "actions": actions.rstrip("\n") + "\n\n"}


def _checkpoint_parts(ctx, agent: str) -> dict:
    """The guide's checkpoint text; empty when the module is not enabled. `session` holds the
    session-start steps, unnumbered."""
    module = ctx.modules.get("checkpoints")
    if module is None:
        return {"session": [], "commands": "", "actions": ""}
    session = [f"`python -m {NAME} status`: what you owe, including approved decisions to apply.",
               f"`python -m {NAME} checkpoint show latest`: where the last session left off."]
    commands = "".join(f"| `python -m {NAME} {cmd.format(agent=agent)}` | {does} |\n"
                       for cmd, does in CHECKPOINT_COMMANDS)
    actions = (_template("agent-guide-checkpoints.md")
               .replace("{{name}}", NAME)
               .replace("{{agent}}", agent)
               .replace("{{reviewer}}", ctx.config.reviewer.key)
               .replace("{{records}}", getattr(module, "records_dir", None) or "checkpoints"))
    return {"session": session, "commands": commands, "actions": actions}


def _documents_section(ctx) -> str:
    """The guide's "Documents" section: LaTeX only."""
    if source_format(ctx) != "latex":
        return ""
    reader_ = ctx.modules["reviewer"].reader
    markers = []
    for note in getattr(reader_, "notes", []):
        if note.startswith("textcolor:"):
            markers.append(f"`\\textcolor{{{note.split(':', 1)[1]}}}{{…}}`")
        else:
            markers.append(f"`\\{note}{{…}}`")
    lines = ["## Documents", "",
             f"The documents are LaTeX, rendered for review; {NAME} never compiles them.", "",
             "- Numbers (sections, figures, tables, equations) come from the last compile's",
             "  `.aux` when it is newer than every source file; otherwise they are computed.",
             "  Recompile to refresh them."]
    if markers:
        lines.append(f"- Note markers ({', '.join(markers)}) are highlighted, with a count per "
                     "item.")
    lines.append(f"- What {NAME} cannot render shows as source, and `python -m {NAME} check` "
                 "lists it.")
    return "\n".join(lines) + "\n\n"


def render_agent_guide(ctx) -> str:
    cfg = ctx.config
    agents = [p for p in cfg.people.values() if p.role == "agent"]
    agent = agents[0].key if agents else "AGENT"
    parts = _checkpoint_parts(ctx, agent)
    edit = _edit_parts(ctx, agent)
    # The first two session-start steps are in the template.
    session = "".join(f"{n}. {step}\n"
                      for n, step in enumerate(edit["session"] + parts["session"], 3))
    people = "\n".join(f"| `{p.key}` | {p.name} | {p.role} |" for p in cfg.people.values())
    rows = [f"| Config | `{CONFIG_FILENAME}` |"]
    if cfg.plugins is not None:
        rows.append(f"| Plugin readers | `{_rel(ctx, cfg.plugins)}/*.py` |")
    for name, path in ctx.roots.items():
        rows.append(f"| File root `{name}`, served at `/files/{name}/` | `{_rel(ctx, path)}` |")
    for module in ctx.modules.values():
        guide_rows = getattr(getattr(module, "reader", None), "guide_rows", None)
        documents = module.options.get("documents")
        if guide_rows is not None:
            rows.extend(f"| {module.title}: {label} | {value} |" for label, value in guide_rows())
        elif isinstance(documents, str):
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
            .replace("{{documents_rule}}", edit["rule"])
            .replace("{{lock_rule}}", edit["lock"])
            .replace("{{session_more}}", session)
            .replace("{{edit_commands}}", edit["commands"])
            .replace("{{edit_actions}}", edit["actions"])
            .replace("{{checkpoint_commands}}", parts["commands"])
            .replace("{{checkpoint_actions}}", parts["actions"])
            .replace("{{figure_actions}}", _figure_actions(ctx, agent))
            .replace("{{run_actions}}", _run_actions(ctx, agent))
            .replace("{{documents}}", _documents_section(ctx))
            .replace("{{name}}", NAME)
            .replace("{{title}}", cfg.title)
            .replace("{{people}}", people)
            .replace("{{files}}", "\n".join(rows))
            .replace("{{reviewer}}", cfg.reviewer.key)
            .replace("{{agent}}", agent))
    # An empty {{checkpoint_actions}} on the template's last line leaves a blank line behind.
    return text.rstrip("\n") + "\n"
