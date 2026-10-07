"""The built-in `latex-documents` reader (P4 spec §2, §3): a LaTeX project -> reviewer documents.

One whole-project parse (items depend on each other through numbering and references) runs in
three phases: convert the preamble and body into nodes (`convert.Converter`), split the nodes
into items and give every block its pid, then resolve every placeholder -- numbers (from a
fresh `.aux` where it has them), references, citations. The parse is cached on the stat
signature of every file it read.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path

from ....errors import ConfigError
from ....plugins import REQUIRED, read_options, reader
from ..documents import DOC_ID_RE, Block as DocBlock, DocEntry, Document, html_text
from ..figures import Figure
from . import auxfile
from . import bib as bib_mod
from .convert import MAX_INPUT_DEPTH, Converter, Frame, NullSink
from .handlers import COMMANDS, ENVIRONMENTS
from .lexer import BGROUP, CS, EGROUP, TEXT, Token, detokenize
from .nodes import PLACEHOLDER, Block, Heading, ItemEnd, ItemMark, Slot, label_slug, slug
from .sources import FileSet, resolve_input, why_unreadable

SPLITS = ("auto", "file", "chapter", "section")
NUMBERINGS = ("auto", "chapter", "global")
RE_NOTE = re.compile(r"^(?:[A-Za-z@]+|textcolor:[A-Za-z]+)$")
RE_RAW_SPAN = re.compile(r'<span class="tex-raw">.*?</span>', re.DOTALL)
RE_INLINE_MATH = re.compile(r'<span class="math" data-display="0">(.*?)</span>', re.DOTALL)
RE_FOOTNOTE = re.compile(r'<(sup) class="fn">|<(span) class="tex-footnote">')


@dataclass
class Item:
    id: str | None
    title: Heading | None = None
    nodes: list = field(default_factory=list)
    mark: ItemMark | None = None
    src: int | None = None
    title_derived: bool = False


@dataclass
class Project:
    entries: list = field(default_factory=list)
    documents: dict = field(default_factory=dict)
    problems: list = field(default_factory=list)
    read: dict = field(default_factory=dict)       # path -> stat signature (None: missing)
    split: str = "file"
    failed: bool = False           # the parse raised: nothing shown, nothing cached


def _find_env(tokens, name):
    """Every `\\begin{name}` / `\\end{name}` in `tokens`: [(index, "begin" | "end", index
    after it)]."""
    out = []
    for i, t in enumerate(tokens):
        if t.kind != CS or t.value not in ("begin", "end"):
            continue
        if i + 1 >= len(tokens) or tokens[i + 1].kind != BGROUP:
            continue
        k = i + 2
        while k < len(tokens) and tokens[k].kind != EGROUP:
            k += 1
        if detokenize(tokens[i + 2:k]).strip() == name:
            out.append((i, t.value, k + 1))
    return out


def plain_title(html: str) -> str:
    """A title's text with inline math kept as $source$ (an item title is plain text), without
    its footnotes. The math stays escaped until html_text decodes it, so `$a<b$` is text."""
    html = RE_INLINE_MATH.sub(lambda m: "$" + m.group(1) + "$", _drop_footnotes(html))
    return " ".join(html_text(PLACEHOLDER.sub("", html)).split())


def _drop_footnotes(html: str) -> str:
    """`html` without footnote markers and footnote texts (`sup.fn`, `span.tex-footnote`, each
    up to its own end tag: a footnote's text may hold spans of its own)."""
    out, pos = [], 0
    while True:
        m = RE_FOOTNOTE.search(html, pos)
        if m is None:
            return "".join(out) + html[pos:]
        out.append(html[pos:m.start()])
        tag = m.group(1) or m.group(2)
        tags = re.compile(f"<(/?){tag}\\b[^>]*>")
        depth, pos = 1, m.end()
        while depth:
            t = tags.search(html, pos)
            if t is None:
                pos = len(html)
                break
            depth += -1 if t.group(1) else 1
            pos = t.end()


@reader("latex-documents", shape="document")
class LatexDocuments:
    source_format = "latex"
    COMMANDS = COMMANDS
    ENVIRONMENTS = ENVIRONMENTS
    OPTIONS = {
        "main": (str, REQUIRED),
        "split": (str, "auto"),
        "id_pattern": (str, r"^(?P<id>.+?)\.tex$"),
        "exclude": (list, []),
        "numbering": (str, "auto"),
        "aux": (str, None),
        "bibliography": (list, None),
        "notes": (list, ["todo"]),
        "ignore_commands": (dict, {}),
    }

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        self.ctx = ctx
        self.where = where
        self.root = Path(ctx.root)
        main = opts["main"].strip()
        if not main or Path(main).is_absolute() or main.startswith(("/", "\\")):
            raise ConfigError(f"{where}.main: must be a path relative to the project root")
        self.main_rel = main
        self.main = self.root / main
        if opts["split"] not in SPLITS:
            raise ConfigError(f"{where}.split: must be one of {', '.join(SPLITS)}")
        if opts["numbering"] not in NUMBERINGS:
            raise ConfigError(f"{where}.numbering: must be one of {', '.join(NUMBERINGS)}")
        self.split = opts["split"]
        self.numbering = opts["numbering"]
        try:
            self.id_re = re.compile(opts["id_pattern"])
        except re.error as exc:
            raise ConfigError(f"{where}.id_pattern: {exc}") from None
        if "id" not in self.id_re.groupindex:
            raise ConfigError(f"{where}.id_pattern: must have a named group (?P<id>...)")
        for key in ("exclude", "notes"):
            if not all(isinstance(v, str) for v in opts[key]):
                raise ConfigError(f"{where}.{key}: must be a list of strings")
        self.exclude = opts["exclude"]
        bad = [n for n in opts["notes"] if not RE_NOTE.match(n)]
        if bad:
            raise ConfigError(f"{where}.notes: {bad[0]!r} must be a command name or "
                              "textcolor:<colour>")
        self.notes = list(opts["notes"])
        ignore = opts["ignore_commands"]
        if not all(isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)
                   and v >= 0 for k, v in ignore.items()):
            raise ConfigError(f"{where}.ignore_commands: must map command names to a number "
                              "of arguments (0 or more)")
        self.ignore = dict(ignore)
        bibs = opts["bibliography"]
        if bibs is not None and not all(isinstance(v, str) for v in bibs):
            raise ConfigError(f"{where}.bibliography: must be a list of strings")
        self.bibliography = bibs
        self.aux = opts["aux"]
        self._cache = None

    # -- the cache --------------------------------------------------------------------------
    def project(self) -> Project:
        if self._cache is not None:
            signature, project = self._cache
            if all(FileSet.stat(Path(p)) == sig for p, sig in signature):
                return project
        project = build(self)
        self._cache = None if project.failed else (
            tuple((str(p), sig) for p, sig in project.read.items()), project)
        return project

    def entries(self) -> list:
        return self.project().entries

    def load(self, entry: DocEntry) -> Document:
        return self.project().documents[entry.id]

    def check(self) -> list:
        return list(self.project().problems)

    def guide_rows(self) -> list:
        split = self.project().split
        what = {"file": f"the files `{self.main_rel}` `\\include`s or `\\input`s, one item each",
                "chapter": f"`{self.main_rel}`, one item per chapter",
                "section": f"`{self.main_rel}`, one item per chapter and section"}[split]
        return [("main file", f"`{self.main_rel}`"), ("documents", what)]


# -- phase 1: convert ---------------------------------------------------------------------------

def _scan_includes(files, tokens, depth=0, seen=None):
    """(includes in the main body?, any \\chapter anywhere?) without converting: follows literal
    \\input{x} / \\include{x}, so `auto` can be decided before the pass."""
    seen = set() if seen is None else seen
    includes, chapters = False, False
    for i, t in enumerate(tokens):
        if t.kind != CS:
            continue
        if t.value == "chapter":
            chapters = True
        elif t.value in ("input", "include") and i + 1 < len(tokens) and \
                tokens[i + 1].kind == BGROUP:
            k = i + 2
            parts = []
            while k < len(tokens) and tokens[k].kind != EGROUP:
                parts.append(tokens[k])
                k += 1
            includes = True
            name = detokenize(parts).strip()
            if depth > MAX_INPUT_DEPTH or name in seen:
                continue
            seen.add(name)
            for path in resolve_input(name, files.main_dir) or []:
                src, _ = files.load(path)
                if src is not None:
                    _, more = _scan_includes(files, files.tokens[src], depth + 1, seen)
                    chapters = chapters or more
                    break
    return includes, chapters


def build(rdr: LatexDocuments) -> Project:
    """The project, read whole. A parse that raises -- past Python's recursion limit, or a file
    that cannot be read where none was expected -- is a project with no items and one problem,
    so every route still answers and `check` says why."""
    files = FileSet(rdr.root, rdr.main.parent)
    try:
        return _build(rdr, files)
    except RecursionError as exc:
        why = f"the document nests too deeply to read ({exc})"
    except OSError as exc:
        why = f"a file could not be read ({why_unreadable(exc)})"
    return Project(problems=[f"{rdr.main_rel}: {why}; nothing is shown"],
                   read=dict(files.read), failed=True)


def _build(rdr: LatexDocuments, files: FileSet) -> Project:
    project = Project()
    src, problem = files.load(rdr.main)
    if src is None:
        project.problems.append(f"main file {rdr.main_rel}: {problem}")
        project.read = dict(files.read)
        return project
    main_problem = problem
    tokens = files.tokens[src]
    begins = [b for b in _find_env(tokens, "document") if b[1] == "begin"]
    ends = [e for e in _find_env(tokens, "document") if e[1] == "end"]
    preamble_problem = None
    if begins:
        preamble = tokens[:begins[0][0]]
        stop = ends[0][0] if ends and ends[0][0] > begins[0][0] else len(tokens)
        body = tokens[begins[0][2]:stop]
    else:
        preamble, body = [], tokens
        preamble_problem = f"{rdr.main_rel}: no \\begin{{document}}; the whole file is read as body"
    includes, chapters = _scan_includes(files, body)
    split = rdr.split if rdr.split != "auto" else ("file" if includes else "section")
    numbering = rdr.numbering if rdr.numbering != "auto" else (
        "chapter" if chapters else "global")
    project.split = split
    conv = Converter(files, files.main_dir, commands=rdr.COMMANDS,
                     environments=rdr.ENVIRONMENTS, notes=rdr.notes, ignore=rdr.ignore,
                     numbering=numbering, split=split)
    conv.main_src = src
    # The preamble: definitions and settings only.
    conv.preamble, conv.quiet = True, True
    conv.sinks = [NullSink(conv, "preamble", Token(TEXT, "", src, 1))]
    conv.stream.push(list(preamble))
    conv.run()
    conv.env_stack = []
    conv.frames = [Frame()]
    conv.inputs, conv.file_depth = [], 0
    conv.sinks = [conv.top]
    conv.preamble = False
    conv.quiet = split == "file"
    mark = conv.mark()
    conv.stream.push(list(body))
    conv.run()
    while conv.inputs:                     # a file whose end was never seen
        conv.end_input(conv.inputs.pop(), conv.last)
    conv.end_paragraph()
    conv.close_since(mark, conv.last)      # what the body never closed, reported
    conv.top.par()
    conv.flush_slots()

    items, outside = _items(conv, split, rdr, project)
    aux = _aux(rdr, files, conv, project)
    conv.bib = _bib(rdr, files, conv, project)
    _resolve(conv, items, aux, files, project)
    if outside:
        project.problems.append(
            f"{rdr.main_rel}: {outside} paragraph(s) of text outside any included file are "
            "not shown")
    project.problems = ([p for p in (main_problem, preamble_problem) if p] +
                        _format_problems(conv, files) + project.problems)
    project.read = dict(files.read)
    return project


# -- phase 2: items and pids -------------------------------------------------------------------

def _has_text(block: Block) -> bool:
    return bool(html_text(RE_RAW_SPAN.sub("", PLACEHOLDER.sub("", block.html()))).strip())


def _items(conv, split, rdr, project) -> tuple:
    nodes = conv.top.nodes
    items, outside = [], 0
    if split == "file":
        current = None
        for node in nodes:
            if isinstance(node, ItemMark):
                current = Item(None, mark=node, src=node.src)
                items.append(current)
            elif isinstance(node, ItemEnd):
                current = None
            elif current is None:
                if isinstance(node, Block) and _has_text(node):
                    outside += 1
            else:
                current.nodes.append(node)
        for item in items:
            headings = [n for n in item.nodes if isinstance(n, Heading)]
            title = next((h for h in headings if h.level == 0), None) or \
                next((h for h in headings if h.level == 1), None)
            if title is not None:
                item.title = title
                item.nodes.remove(title)
    else:
        levels = (0,) if split == "chapter" else (0, 1)
        current = Item("front")
        items.append(current)
        for node in nodes:
            if isinstance(node, Heading) and node.level in levels:
                current = Item(None, title=node, src=node.start[0])
                items.append(current)
                continue
            if isinstance(node, (ItemMark, ItemEnd)):
                continue
            current.nodes.append(node)
        if not any(isinstance(n, (Block, Slot, Heading)) for n in items[0].nodes):
            items.pop(0)
    kept, seen = [], {}
    for item in items:
        _assign_id(item, split, rdr, conv, project, seen)
        if item.id is not None:
            kept.append(item)
    for item in kept:
        _blocks(item, conv)
    return kept, outside


def _assign_id(item, split, rdr, conv, project, seen):
    if split == "file":
        mark = item.mark
        rel = conv.files.rel_path(mark.path) if mark.path is not None else mark.name
        if mark.path is not None and any(fnmatch.fnmatch(rel, pattern)
                                         for pattern in rdr.exclude):
            return
        m = rdr.id_re.search(mark.name)
        if not m:
            project.problems.append(f"{rel}: file name does not match id_pattern; skipped")
            return
        item_id = m.group("id")
        if not DOC_ID_RE.match(item_id):
            project.problems.append(f"{rel}: id {item_id!r} must match {DOC_ID_RE.pattern}; "
                                    "skipped")
            return
        if item_id in seen:
            project.problems.append(f"{rel}: id {item_id!r} is already used by "
                                    f"{seen[item_id]}; skipped")
            return
        seen[item_id] = rel
        item.id = item_id
        return
    if item.id == "front":
        seen["front"] = "front matter"
        return
    title = item.title
    if title.label:
        base = label_slug(title.label)
    else:
        base = slug(plain_title(title.title).replace("$", ""))
        item.title_derived = True
    item_id, n = base, 1
    while item_id in seen:
        n += 1
        item_id = f"{base}-{n}"
    if n > 1:
        where = conv.files.rel(title.start[0])
        project.problems.append(f"{where}:{title.start[1]}: id {base!r} is used twice; this "
                                f"item is {item_id!r}")
    if item.title_derived:
        where = conv.files.rel(title.start[0])
        project.problems.append(f"{where}:{title.start[1]}: item {item_id!r} takes its id "
                                "from the heading text; add \\label{sec:...} so renaming the "
                                "heading keeps its threads")
    seen[item_id] = item_id
    item.id = item_id


def _blocks(item, conv):
    """Headings become blocks, every block gets its pid, every slot its place."""
    headings = [n for n in item.nodes if isinstance(n, Heading)]
    if item.title is not None:
        base = item.title.level
        item.title.item = item.id
    else:
        base = min((h.level for h in headings), default=1) - 1
    out, n, last_pid = [], 0, None
    for node in item.nodes:
        if isinstance(node, Heading):
            level = max(2, min(4, node.level - base + 1))
            number = ""
            if node.numbered is not None:
                number = conv.number_placeholder(node.numbered) + " "
            node.block = Block(f"h{level}", number + node.title, node.start, node.end)
            node.item = item.id
            node = node.block
        if isinstance(node, Block):
            n += 1
            node.pid = f"{item.id}-p{n}"
            node.item = item.id
            if node.in_figure is None:
                last_pid = node.pid
        elif isinstance(node, Slot):
            node.item = item.id
            node.after_pid = last_pid
        out.append(node)
    item.nodes = out


# -- phase 3: numbers, references, citations ----------------------------------------------------

def _aux(rdr, files, conv, project) -> dict:
    """The labels of a fresh .aux (spec §4.6), and a problem for each one lectern numbers
    differently; {} when there is none, it is turned off, or it is older than the sources."""
    if rdr.aux == "":
        return {}
    path = rdr.root / rdr.aux if rdr.aux else rdr.main.with_suffix(".aux")
    signature = FileSet.stat(path)
    files.read[path] = signature
    if signature is None:
        return {}
    newest = max((sig[0] for p, sig in files.read.items()
                  if sig is not None and p.suffix == ".tex"), default=0)
    if signature[0] < newest:
        project.problems.append(f"{files.rel_path(path)} is older than the sources; numbers "
                                "computed by lectern; recompile to refresh")
        return {}
    try:
        labels = auxfile.load(path, files.inside,
                              lambda p: files.read.__setitem__(p, FileSet.stat(p)))
    except OSError as exc:
        project.problems.append(f"{files.rel_path(path)} could not be read "
                                f"({why_unreadable(exc)}); numbers computed by lectern")
        return {}
    for key, (num, src, line) in conv.labels.items():
        if num is None or key not in labels:
            continue
        computed = num.computed({}) if callable(num.computed) else num.computed
        if computed != labels[key][0]:
            conv.problem(Token(TEXT, "", src, line),
                         f"\\label{{{key}}}: lectern numbers it {computed}, the .aux says "
                         f"{labels[key][0]}")
    return labels


def _bib(rdr, files, conv, project):
    """{key: description} from the .bib files (spec §4.7), or None when there are none to
    read (then no key is checked)."""
    if rdr.bibliography is not None:
        paths = [rdr.root / name for name in rdr.bibliography]
    else:
        paths = [files.main_dir / name for name in conv.bibliography]
    if not paths:
        return None
    out, any_read = {}, False
    for path in paths:
        files.read[path] = FileSet.stat(path)
        rel = files.rel_path(path)
        if not files.inside(path):
            project.problems.append(f"{rel}: bibliography file is outside the project root; "
                                    "not read")
            continue
        if not path.is_file():
            project.problems.append(f"{rel}: bibliography file not found")
            continue
        try:
            text, valid = _read_text(path)
        except OSError as exc:
            project.problems.append(f"{rel}: bibliography file could not be read "
                                    f"({why_unreadable(exc)})")
            continue
        any_read = True
        if not valid:
            project.problems.append(f"{rel}: bibliography file is not valid UTF-8; "
                                    "undecodable bytes replaced")
        # A NUL would read as the start of a placeholder once in a citation's title.
        text = text.replace("\x00", "\N{REPLACEMENT CHARACTER}")
        for key, fields in bib_mod.parse(text).items():
            out.setdefault(key, bib_mod.describe(fields))
    return out if any_read else None


def _read_text(path: Path) -> tuple:
    """(text, valid UTF-8?) of `path`, undecodable bytes replaced. Raises OSError."""
    try:
        return path.read_text(encoding="utf-8"), True
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace"), False


def _resolve(conv, items, aux, files, project):
    """Resolve every placeholder and build the reviewer's documents."""
    cache = {}

    def value(i):
        if i not in cache:
            cache[i] = ""                # a reference to itself resolves to nothing
            cache[i] = resolve(conv.deferred[i](aux))
        return cache[i]

    def resolve(html):
        return PLACEHOLDER.sub(lambda m: value(int(m.group(1))), html)

    for item in items:
        stub = item.mark is not None and item.mark.missing
        blocks, figures, notes = [], [], 0
        for node in item.nodes:
            if isinstance(node, Block):
                html = resolve(node.html())
                notes += html.count('<span class="tex-note">')
                blocks.append(DocBlock(
                    pid=node.pid, html=html, text=html_text(html), tag=node.tag,
                    source=_source(files, node), in_figure=node.in_figure.fid
                    if node.in_figure is not None else None))
            elif isinstance(node, Slot):
                figures.append(_figure(node, resolve, aux, conv, files))
        title = item.title
        if title is not None:
            text = plain_title(resolve(title.title))
            if title.numbered is not None:
                text = f"{title.numbered.final(aux)} {text}"
        elif item.id == "front":
            text = "Front matter"
        else:
            name = item.mark.path.stem if item.mark and item.mark.path else item.id
            text = name.replace("-", " ").replace("_", " ").title()
        if item.mark is not None and item.mark.path is not None:
            source = item.mark.path
        elif item.src is not None:
            source = files.paths[item.src]
        else:
            source = files.paths[0]
        project.entries.append(DocEntry(item.id, source, text, stub=stub, notes=notes))
        project.documents[item.id] = Document(item.id, text, source, blocks, figures,
                                              notes=notes, stub=stub)


def _source(files, node) -> dict:
    src, start = node.start
    end_src, end = node.end
    if end_src != src or end < start:
        end = start
    return {"path": files.rel(src), "line_start": start, "line_end": end}


def _figure(slot, resolve, aux, conv, files) -> Figure:
    number = None
    if slot.numbered is not None:
        number = slot.numbered.final(aux) + (" (continued)" if slot.continued else "")
    caption_html = resolve(slot.caption.html()) if slot.caption is not None else ""
    panels = [{"letter": p.letter, "raw": p.raw,
               "caption_html": resolve(p.caption_html) if p.caption_html else None}
              for p in slot.panels]
    search = [files.main_dir] + [files.main_dir / d for d in conv.graphicspath]
    return Figure(slot.fid, "", kind="figure", number=number, order=slot.order,
                  after_pid=slot.after_pid, at_start=slot.after_pid is None,
                  caption_pid=slot.caption.pid if slot.caption is not None else None,
                  caption_html=caption_html, panels=panels, search=search,
                  source=_source(files, slot))


def _format_problems(conv, files) -> list:
    out = []
    # Once each: a runaway expansion can leave the same problem at one place many times.
    for src, line, message in dict.fromkeys(conv.problems):
        where = f"{files.rel(src)}:{line}: " if src is not None else ""
        out.append(where + message)
    for kind, table in (("command \\", conv.unknown_commands), ("environment ",
                                                                conv.unknown_envs)):
        for name, (count, src, line) in sorted(table.items()):
            out.append(f"unknown {kind}{name} ({count}×, first at "
                       f"{files.rel(src)}:{line})")
    return out
