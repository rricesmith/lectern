"""Figure slots: parse a document's figure list and resolve each entry to files.

The list is the body of one '## ' section (the reader's `figure_list_heading`). Five entry
syntaxes are recognised, tried in this order:

  - **Figure some_id** (`a.png`, `b.png`) -- caption         (also **Table id**)
  - **[FIG: Label]** -- caption                               (also **[TAB: Label]**)
  - [Fig: name.pdf -- caption] `path/`                        caption inside the brackets
  - [FIG: Label] -- caption ... (name.png, other.png)         caption after the brackets,
                                                               bare filenames in parentheses
  - **Free-text label.** caption with `path` refs              loosest, so tried last

An entry matching none of them is kept with parsed=False so the page shows it instead of
losing it. Continuation lines join the previous entry's caption. Lines inside an HTML comment
are skipped. Slugs are de-duplicated (-2, -3, ...) because a slug is used as an id.

Paths are tried against each configured root in order; a path may use one shell-style
{a,b} alternation; a path naming a directory resolves to every PNG in it (a gallery of
candidates), accumulated across all alternations.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ...files import file_url, resolve_in_root
from ...threads.mdstore import split_lines
from .protect import protect, restore

DASH = r"[—–-]"
RE_NAMED = re.compile(
    r"^\s*-\s+\*\*(Figure|Table)\s+([A-Za-z0-9_.:-]+)\*\*\s*(\([^)]*\))?\s*"
    + DASH + r"?\s*(.*)$")
RE_BRACKET_BOLD = re.compile(
    r"^\s*-\s+\*\*\[(FIG|TAB):\s*(.+?)\]\*\*\s*" + DASH + r"?\s*(.*)$")
RE_BRACKET_PLAIN = re.compile(
    r"^\s*-\s+\[(Fig|Table):\s*(.+?)\]\s*(.*)$", re.IGNORECASE)
RE_BOLD_LABEL = re.compile(r"^\s*-\s+\*\*([^*]+?)\.\*\*\s*(.*)$")
# A label/caption separator dash inside [...] always has whitespace on both sides; a hyphen
# inside a filename or compound word (sweep-rates.pdf, ice-snow) does not.
DASH_SEP = re.compile(r"\s+" + DASH + r"\s+")
LEADING_DASH_RE = re.compile(r"^\s*" + DASH + r"\s*")
RE_PATH = re.compile(r"`([^`]+)`")
# Only a parenthesised group containing a figure/table file extension counts as paths.
RE_PAREN_GROUP = re.compile(r"\(([^)]*)\)")
FIGURE_EXT_RE = re.compile(r"\.(?:png|pdf|jpg|jpeg|svg)\b", re.IGNORECASE)
RE_BRACE = re.compile(r"\{([^{}]+)\}")


@dataclass
class Figure:
    fid: str
    caption: str
    paths: list = field(default_factory=list)
    raw: str = ""
    parsed: bool = True
    kind: str = "figure"      # "figure" | "table"
    named: bool = False       # written as **Figure <id>**: the id is meant to be looked up
    # Set by a reader that places and numbers its own figures (LaTeX); a
    # figure with `panels` not None is drawn by source_slot(), never by slot().
    number: str | None = None
    order: int = 0
    after_pid: str | None = None
    at_start: bool = False
    caption_pid: str | None = None
    caption_html: str | None = None
    panels: list | None = None    # [{letter, raw, caption_html}]
    search: list = field(default_factory=list)   # directories \includegraphics searches
    source: dict | None = None
    lines: tuple | None = None    # (first, last) line index of a figure-list entry in its list


def _slug(label: str) -> str:
    s = re.sub(r"\.(png|pdf|jpg|svg)$", "", label.strip(), flags=re.IGNORECASE)
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "figure"


slug = _slug


def _extract_paths(text: str) -> list:
    paths = RE_PATH.findall(text)
    for group in RE_PAREN_GROUP.findall(text):
        if FIGURE_EXT_RE.search(group):
            paths.extend(part.strip() for part in group.split(",") if part.strip())
    return paths


def parse_figure_list(block: str) -> list:
    figs = []
    in_comment = False
    seen = {}

    def uniq(label):
        base = _slug(label)
        seen[base] = seen.get(base, 0) + 1
        return base if seen[base] == 1 else f"{base}-{seen[base]}"

    # split_lines(), not str.splitlines(): the latter also breaks on \x1c-\x1e, \x85 and
    # \u2028/\u2029, which would silently cut a caption containing one of those in two.
    for index, raw in enumerate(line.rstrip("\r\n") for line in split_lines(block)):
        stripped = raw.strip()
        if in_comment:
            if "-->" in raw:
                in_comment = False
            continue
        if stripped.startswith("<!--"):
            if "-->" not in raw:
                in_comment = True
            continue
        if not stripped:
            continue
        if not raw.lstrip().startswith("- "):
            if figs:  # continuation of the previous entry
                figs[-1].caption = (figs[-1].caption + " " + raw.strip()).strip()
                figs[-1].raw += "\n" + raw
                figs[-1].lines = (figs[-1].lines[0], index)
            continue
        figs.append(_entry(raw, uniq))
        figs[-1].lines = (index, index)
    return figs


def _entry(raw: str, uniq) -> Figure:
    """The figure-list entry starting on line `raw`, by the first syntax that matches it."""
    m = RE_NAMED.match(raw)
    if m:
        kind = "table" if m.group(1) == "Table" else "figure"
        fid, parens, caption = m.group(2), m.group(3) or "", m.group(4)
        paths = RE_PATH.findall(parens)
        return Figure(uniq(fid), caption.strip(), paths, raw,
                      kind=kind, named=kind == "figure" and not paths)
    m = RE_BRACKET_BOLD.match(raw)
    if m:
        return Figure(uniq(m.group(2)), m.group(3).strip(), RE_PATH.findall(raw), raw,
                      kind="table" if m.group(1) == "TAB" else "figure")
    m = RE_BRACKET_PLAIN.match(raw)
    if m:
        kind = "table" if m.group(1).lower() == "table" else "figure"
        inner, tail = m.group(2), m.group(3)
        parts = DASH_SEP.split(inner, maxsplit=1)
        if len(parts) > 1:
            label, caption = parts[0], parts[1].strip()
        else:
            label = parts[0]
            caption = LEADING_DASH_RE.sub("", tail, count=1).strip()
        return Figure(uniq(label), caption, _extract_paths(tail), raw, kind=kind)
    m = RE_BOLD_LABEL.match(raw)
    if m:
        label, caption = m.group(1), m.group(2)
        return Figure(uniq(label), caption.strip(), RE_PATH.findall(caption), raw)
    return Figure(uniq(raw[:40]), raw.strip(), [], raw, parsed=False)


def expand_braces(path: str) -> list:
    """Expand one shell-style {a,b,c} alternation, in written order."""
    m = RE_BRACE.search(path)
    if not m:
        return [path]
    return [path[:m.start()] + alt.strip() + path[m.end():] for alt in m.group(1).split(",")]


def _images_in_dir(d: Path) -> list:
    return sorted(d.glob("*.png"))


def resolve_kind(p: str, roots) -> tuple:
    """A file hit wins at once. A directory hit (with at least one PNG) is accumulated across
    every brace alternative, because alternatives can name different, equally wanted
    directories. Within one alternative the first root that resolves wins."""
    cleaned = p.strip().strip("`").lstrip("/")
    if "*" in cleaned:
        return None, None  # glob shorthand, not a real path
    dir_hits = []
    for candidate in expand_braces(cleaned):
        if "{" in candidate:
            continue  # nested or unbalanced braces
        for root_name, root in roots:
            found = resolve_in_root(root, candidate)
            if found is None:
                continue
            if found.is_file():
                return "file", (root_name, PurePosixPath(candidate).as_posix())
            images = _images_in_dir(found) if found.is_dir() else []
            if images:
                base = PurePosixPath(candidate.rstrip("/"))
                dir_hits.extend((root_name, (base / im.name).as_posix()) for im in images)
                break
    if dir_hits:
        return "dir", dir_hits
    return None, None


def caption_html(text: str) -> str:
    protected, store = protect(text)
    return restore(html.escape(protected), store)


def slot(fig: Figure, number: int, roots, after_pid=None, lookup=None) -> dict:
    """One figure-list entry as a slot. `lookup` is the figures module's lookup() when that
    module is enabled: a figure whose id it knows becomes a manifest slot."""
    # The reader's caption block when it made one, so the caption takes comments.
    # A project's own reader may not set these fields: they are read with defaults.
    block = getattr(fig, "caption_html", None)
    out = {
        "fid": fig.fid,
        "number": number,
        "caption_html": block if block is not None else caption_html(fig.caption),
        "caption_pid": getattr(fig, "caption_pid", None),
        "parsed": fig.parsed,
        "after_pid": after_pid,
        "kind_of": fig.kind,
    }
    # A table is never looked up in the manifest (a manifest entry is a figure); it still
    # resolves its own path exactly like a figure would, falling back to the
    # "table" box only when nothing resolves.
    if fig.kind != "table" and lookup is not None:
        found = lookup(fig.fid)
        if found is not None:
            out.update(kind="manifest", address=f"figures/{fig.fid}", figure=found)
            return out
        if fig.named:
            out.update(kind="missing", wanted=fig.fid)
            return out
    kind, result = None, None
    for p in fig.paths:
        kind, result = resolve_kind(p, roots)
        if kind:
            break
    out["wanted"] = ", ".join(fig.paths) or "no path given in the document"
    if kind == "file":
        out.update(kind="file", src=file_url(*result))
    elif kind == "dir":
        out.update(kind="gallery", images=[{"name": PurePosixPath(rel).name,
                                            "src": file_url(name, rel)}
                                           for name, rel in result])
    else:
        out["kind"] = "table" if fig.kind == "table" else "placeholder"
    return out


def source_slot(fig: Figure, roots, lookup=None) -> dict:
    """A figure the reader placed and numbered itself (LaTeX): a manifest slot when
    the figures module knows its id, one `file` when it is a single viewable image, else
    `panels` (several images, or any that cannot be shown)."""
    from .latex.graphics import resolve_panel
    out = {
        "fid": fig.fid, "number": fig.number, "order": fig.order,
        "caption_html": fig.caption_html or "", "caption_pid": fig.caption_pid,
        "parsed": True, "after_pid": fig.after_pid, "at_start": fig.at_start,
        "kind_of": "figure", "source": fig.source,
    }
    if lookup is not None:
        found = lookup(fig.fid)
        if found is not None:
            out.update(kind="manifest", address=f"figures/{fig.fid}", figure=found)
            return out
    panels = []
    for p in fig.panels or []:
        resolved = resolve_panel(p["raw"], fig.search, roots)
        panels.append({"letter": p["letter"], "src": resolved["src"], "name": resolved["name"],
                       "wanted": p["raw"] or "", "caption_html": p["caption_html"],
                       "error": resolved["error"], "href": resolved["href"]})
    if not panels:
        out.update(kind="placeholder", wanted="no \\includegraphics in this figure")
    elif len(panels) == 1 and panels[0]["src"] and not panels[0]["letter"]:
        out.update(kind="file", src=panels[0]["src"], wanted=panels[0]["wanted"])
    else:
        out.update(kind="panels", panels=panels)
    return out
