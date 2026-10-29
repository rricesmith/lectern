"""The built-in `markdown-documents` reader: markdown files -> text blocks with stable ids.

Per document: YAML front matter and HTML comments are stripped; the first '# ' heading is the
title; the '## ' section named by `figure_list_heading` is parsed as figure slots and removed;
sections named in `drop_headings` are removed; math and \\cite{} are protected from Markdown;
the rendered HTML is split into top-level blocks, each stamped with pid `<id>-p<n>` in
document order. Each block's `source` gives the lines of the file it was rendered from
(lines.py).

Block.text is exactly the text the browser's blockText() derives from the rendered block:
whitespace between blocks belongs to no block, and math contributes nothing (KaTeX renders it
aria-hidden, which blockText() skips).
"""
from __future__ import annotations

import html as html_mod
import re
import threading
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import markdown

from ...errors import ConfigError
from ...files import relative_to_root
from ...plugins import REQUIRED, read_options, reader
from ...threads.mdstore import split_lines
from .figures import caption_html, parse_figure_list
from .lines import Tracked, align, chunks, split_group, widen
from .protect import RE_DISPLAY, protect, restore
from .references import compile_patterns, link_references

RE_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
RE_FIGREF = re.compile(r"\(Figure:\s*([A-Za-z0-9_.-]+)\s*\)")
RE_H1 = re.compile(r"^#\s+(.*)$", re.MULTILINE)
RE_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
VOID = {"br", "hr", "img", "input", "meta", "link"}
# Separates the chunks of a document rendered together to learn where its blocks start and end;
# comments are stripped from documents before rendering, so the only ones left are these.
CHUNK_MARK = "\n\n<!-- chunk %d -->\n\n"
RE_CHUNK = re.compile(r" chunk (\d+) ")


@dataclass
class Block:
    pid: str
    html: str
    text: str
    tag: str
    figure_refs: list = field(default_factory=list)
    source: dict | None = None    # {path, line_start, line_end}; null lines: not placed
    in_figure: str | None = None  # the fid of the figure this block is the caption of


@dataclass
class DocEntry:
    id: str
    source: Path
    title: str
    stub: bool = False            # listed, but its file does not exist (LaTeX file mode)
    notes: int = 0                # note markers in it


@dataclass
class Document:
    id: str
    title: str
    source: Path
    blocks: list
    figures: list
    notes: int = 0
    stub: bool = False


class _Tagger(HTMLParser):
    """Split rendered HTML into top-level elements and stamp each with a pid."""

    def __init__(self, prefix: str):
        super().__init__(convert_charrefs=False)
        self.prefix = prefix
        self.blocks = []
        self._depth = 0
        self._buf = []
        self._tag = None
        self._text = []
        self._math_at = None  # depth at which the open span.math started

    def _emit(self):
        if self._tag is None:
            return
        pid = "%s-p%d" % (self.prefix, len(self.blocks) + 1)
        inner = "".join(self._buf)
        inner = inner.replace("<%s" % self._tag, '<%s data-pid="%s"' % (self._tag, pid), 1)
        text = "".join(self._text)
        self.blocks.append(Block(pid=pid, html=inner, text=text, tag=self._tag,
                                 figure_refs=RE_FIGREF.findall(text)))
        self._buf, self._text, self._tag = [], [], None

    def _add_text(self, text: str):
        if self._math_at is None:
            self._text.append(text)

    def handle_starttag(self, tag, attrs):
        if self._depth == 0:
            self._emit()
            self._tag = tag
        self._buf.append(self.get_starttag_text())
        classes = (dict(attrs).get("class") or "").split()
        if self._math_at is None and tag == "span" and "math" in classes:
            self._math_at = self._depth
        if tag not in VOID:
            self._depth += 1

    def handle_startendtag(self, tag, attrs):
        # A self-closed tag at the top level (<hr />, <img />) is a whole block by itself:
        # emit what came before, stamp this tag, emit again. Without the two emits its markup
        # would be glued onto the start of the next block.
        if self._depth == 0:
            self._emit()
            self._tag = tag
        self._buf.append(self.get_starttag_text())
        if self._depth == 0:
            self._emit()

    def handle_endtag(self, tag):
        if tag not in VOID:
            self._depth -= 1
        self._buf.append("</%s>" % tag)
        if self._math_at is not None and self._depth == self._math_at:
            self._math_at = None
        if self._depth == 0:
            self._emit()

    def handle_data(self, data):
        if self._depth == 0 and self._tag is None and not data.strip():
            return  # whitespace between top-level blocks belongs to no block
        self._buf.append(data)
        self._add_text(data)

    def handle_entityref(self, name):
        self._buf.append("&%s;" % name)
        self._add_text(html_mod.unescape("&%s;" % name))

    def handle_charref(self, name):
        self._buf.append("&#%s;" % name)
        self._add_text(html_mod.unescape("&#%s;" % name))

    def close(self):
        super().close()
        self._emit()


def html_text(fragment: str) -> str:
    """The text the browser's blockText() reads from an inline HTML fragment placed inside one
    block element: its text nodes in order, entities decoded, span.math excluded. The same
    _Tagger that computes Block.text for documents, so the two can never disagree."""
    tagger = _Tagger("x")
    tagger.feed("<span>" + fragment + "</span>")
    tagger.close()
    return tagger.blocks[0].text if tagger.blocks else ""


def _source(path: str, span, comments) -> dict:
    """A block's `source`: its lines, grown over any comment they would cut through; null
    lines for a block the reader could not place."""
    if span is None:
        return {"path": path, "line_start": None, "line_end": None}
    first, last = widen(span, comments)
    return {"path": path, "line_start": first, "line_end": last}


def caption_blocks(doc_id: str, figures, references=()) -> list:
    """A caption block per captioned figure-list entry, so a caption takes
    comments like any block. Its pid names the label its slot shows -- `<id>-fig<N>` or
    `<id>-tab<N>`, numbered per kind as the slots are -- and lies outside the paragraph
    sequence, so no paragraph's pid moves. Sets each such figure's caption_pid and
    caption_html (the block, drawn inside the slot). `references` are linked in it too."""
    counters = {"figure": 0, "table": 0}
    out = []
    for fig in figures:
        counters[fig.kind] += 1
        if not fig.caption.strip():
            continue
        pid = "%s-%s%d" % (doc_id, "tab" if fig.kind == "table" else "fig", counters[fig.kind])
        inner = link_references(caption_html(fig.caption), references)
        fig.caption_pid = pid
        fig.caption_html = '<span class="caption-text" data-pid="%s">%s</span>' % (pid, inner)
        out.append(Block(pid=pid, html=fig.caption_html, text=html_text(inner), tag="span",
                         in_figure=fig.fid))
    return out


def _prepare(raw: str) -> str:
    raw = raw.replace("\r\n", "\n")
    raw = RE_FRONTMATTER.sub("", raw, count=1)
    return RE_COMMENT.sub("", raw)


def _title_span(raw: str, fallback: str) -> tuple:
    """(title, [start, end) of the heading text to remove, or None)."""
    h1 = RE_H1.search(raw)
    if not h1:
        return fallback, None
    return h1.group(1).strip(), h1.span()


def _title(raw: str, fallback: str) -> tuple:
    title, span = _title_span(raw, fallback)
    if span is None:
        return title, raw
    return title, raw[:span[0]] + raw[span[1]:]


def _sections(body: str, figure_heading: str, drop_headings):
    """(line, kind) for each line of `body`, terminator kept: kind "kept", "figures" (the figure
    list's body), or None (a figure-list heading, or a line of a dropped section)."""
    figure_key = figure_heading.strip().lower()
    drops = [d.strip().lower() for d in drop_headings if d.strip()]
    current = None
    for line in split_lines(body):
        if line.startswith("## "):
            name = line[3:].strip().lower()
            if figure_key and name.startswith(figure_key):
                current = "figures"
                yield line, None
                continue
            if any(name.startswith(d) for d in drops):
                current = "drop"
                yield line, None
                continue
            current = None
        yield line, "figures" if current == "figures" else "kept" if current is None else None


def split_sections(body: str, figure_heading: str, drop_headings) -> tuple:
    """(kept markdown, figure-list block). '## ' sections whose lowercased name starts with
    `figure_heading` become the figure list; those starting with a drop heading vanish."""
    parts = {"kept": [], "figures": [], None: []}
    for line, kind in _sections(body, figure_heading, drop_headings):
        parts[kind].append(line)
    return "".join(parts["kept"]), "".join(parts["figures"])


def _split_tracked(tracked: Tracked, figure_heading: str, drop_headings) -> tuple:
    """split_sections over a Tracked text: (kept, figure list), each still Tracked."""
    spans, pos = {"kept": [], "figures": [], None: []}, 0
    for line, kind in _sections(tracked.text, figure_heading, drop_headings):
        spans[kind].append((pos, pos + len(line)))
        pos += len(line)
    return tracked.pick(spans["kept"]), tracked.pick(spans["figures"])


def _line_offsets(text: str) -> list:
    """[start, end) of each line of `text` (split on "\n" only), terminators excluded."""
    out, pos = [], 0
    for line in text.split("\n"):
        out.append((pos, pos + len(line)))
        pos += len(line) + 1
    return out


@reader("markdown-documents", shape="document")
class MarkdownDocuments:
    OPTIONS = {
        "documents": (str, REQUIRED),
        "exclude": (list, []),
        "id_pattern": (str, r"^(?P<id>.+?)\.md$"),
        "figure_list_heading": (str, "Figures"),
        "drop_headings": (list, []),
        "references": (list, []),       # [{pattern}]: plain-text cross-references to link
    }

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        self.ctx = ctx
        self.where = where
        for key in ("exclude", "drop_headings"):
            if not all(isinstance(v, str) for v in opts[key]):
                raise ConfigError(f"{where}.{key}: must be a list of strings")
        self.documents = opts["documents"]
        self.exclude = opts["exclude"]
        self.figure_heading = opts["figure_list_heading"]
        self.drop_headings = opts["drop_headings"]
        self.references = compile_patterns(opts["references"], f"{where}.references")
        try:
            self.id_re = re.compile(opts["id_pattern"])
        except re.error as exc:
            raise ConfigError(f"{where}.id_pattern: {exc}") from None
        self._cache = {}  # Path -> (stat signature, Document): no re-parsing per call
        if "id" not in self.id_re.groupindex:
            raise ConfigError(f"{where}.id_pattern: must have a named group (?P<id>...)")

    def _scan(self) -> tuple:
        root = Path(self.ctx.root)
        excluded = set()
        for pattern in self.exclude:
            excluded.update(p.resolve() for p in root.glob(pattern))
        entries, problems, seen = [], [], {}
        for path in sorted(root.glob(self.documents)):
            if not path.is_file() or path.resolve() in excluded:
                continue
            rel = path.relative_to(root).as_posix()
            m = self.id_re.search(path.name)
            if not m:
                problems.append(f"{rel}: file name does not match id_pattern; skipped")
                continue
            doc_id = m.group("id")
            if not DOC_ID_RE.match(doc_id):
                problems.append(f"{rel}: id {doc_id!r} must match {DOC_ID_RE.pattern}; skipped")
                continue
            if doc_id in seen:
                problems.append(f"{rel}: id {doc_id!r} is already used by {seen[doc_id]}; "
                                "skipped")
                continue
            seen[doc_id] = rel
            fallback = path.stem.replace("-", " ").replace("_", " ").title()
            title, _body = _title(_prepare(path.read_text(encoding="utf-8-sig")), fallback)
            entries.append(DocEntry(doc_id, path, title))
        return entries, problems

    def entries(self) -> list:
        return self._scan()[0]

    def check(self) -> list:
        return self._scan()[1]

    def load(self, entry: DocEntry) -> Document:
        # A request can ask for the same document many times over (once per
        # figure item, once per check() cross-reference, ...); reparsing every time was the
        # measured hot path. Cache by source path, keyed on (mtime, size) so an edited file still
        # reloads. Callers must not mutate the returned Document -- none do today (verified).
        path = entry.source
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        cached = self._cache.get(path)
        if cached is not None and cached[0] == sig:
            return cached[1]
        # Every step that removes text works on a Tracked text, which remembers the file line of
        # each character; the text itself is exactly what _prepare, _title and split_sections
        # give. read_text reads universal newlines, so no "\r" is left to replace.
        front = Tracked.of(path.read_text(encoding="utf-8-sig")).sub(RE_FRONTMATTER, count=1)
        comments = [(front.lines[m.start()], front.lines[m.end() - 1])
                    for m in RE_COMMENT.finditer(front.text)]
        prepared = front.sub(RE_COMMENT)
        title, span = _title_span(prepared.text, entry.title)
        if span is not None:
            prepared = prepared.without([span])
        body, figure_part = _split_tracked(prepared, self.figure_heading, self.drop_headings)
        protected, store = protect(body.text)
        rendered = _markdown().convert(protected)
        tagger = _Tagger(entry.id)
        tagger.feed(link_references(restore(rendered, store), self.references))
        tagger.close()
        blocks = [b for b in tagger.blocks if b.html.strip()]
        rel = relative_to_root(path, self.ctx.root)
        for block, lines in zip(blocks, _spans(body, [b.tag for b in blocks])):
            block.source = _source(rel, lines, comments)
        figures = parse_figure_list(figure_part.text)
        captions = caption_blocks(entry.id, figures, self.references)
        offsets = _line_offsets(figure_part.text)
        by_fid = {f.fid: f for f in figures}
        for block in captions:
            first, last = by_fid[block.in_figure].lines
            lines = figure_part.span_lines(offsets[first][0], offsets[last][1])
            block.source = _source(rel, lines, comments)
        doc = Document(entry.id, title, entry.source, blocks + captions, figures)
        self._cache[path] = (sig, doc)
        return doc


_LOCAL = threading.local()


def _markdown(structure: bool = False):
    """This thread's Markdown converter, reset for a new document: the full one, or (with
    `structure`) one without inline processing, which gives the same top-level blocks for less
    work. Built once per thread: building one costs more than converting a document, and one
    converter is never shared between threads."""
    key = "structure" if structure else "full"
    md = getattr(_LOCAL, key, None)
    if md is None:
        md = markdown.Markdown(extensions=["tables", "sane_lists"])
        if structure:
            md.treeprocessors.deregister("inline")
        setattr(_LOCAL, key, md)
    md.reset()
    return md


class _Marked(_Tagger):
    """A _Tagger that also records each top-level chunk mark: (the chunk after it, how many
    blocks came before it)."""

    def __init__(self):
        super().__init__("x")
        self.marks = []

    def handle_comment(self, data):
        m = RE_CHUNK.fullmatch(data)
        if m and self._depth == 0:
            self._emit()
            self.marks.append((int(m.group(1)), len(self.blocks)))


def _structure(text: str) -> _Marked:
    """`text` rendered for its top-level blocks only."""
    protected, _store = protect(text)
    tagger = _Marked()
    tagger.feed(_markdown(structure=True).convert(protected))
    tagger.close()
    return tagger


def _tags(blocks) -> list:
    return [b.tag for b in blocks if b.html.strip()]


def _spans(body: Tracked, doc_tags: list) -> list:
    """(first, last) file lines for each block of the whole render (whose tags are `doc_tags`),
    or None where a block could not be placed.

    The chunks are rendered together once, a numbered mark between each two. A mark left at the
    top level divides the blocks there; one swallowed by a construct spanning a blank line (raw
    HTML) joins the chunks on either side into one unit. The units are then aligned with the
    whole render; a merge re-renders just the units it joins."""
    parts = chunks(body, [m.span() for m in RE_DISPLAY.finditer(body.text)])
    marked = _structure("".join((CHUNK_MARK % k if k else "") + c.text
                                for k, c in enumerate(parts)))
    starts, counts = [0], [0]
    for k, count in marked.marks:
        if k > starts[-1] and count >= counts[-1]:
            starts.append(k)
            counts.append(count)
    starts.append(len(parts))
    counts.append(len(marked.blocks))
    units = list(zip(starts, starts[1:]))
    unit_tags = [_tags(marked.blocks[a:b]) for a, b in zip(counts, counts[1:])]

    def text_of(lo, hi):
        return body.text[parts[units[lo][0]].start:parts[units[hi - 1][1] - 1].end]

    def render_tags(lo, hi):
        return _tags(_structure(text_of(lo, hi)).blocks)

    spans = [None] * len(doc_tags)
    for lo, hi, first, n in align(doc_tags, unit_tags, render_tags):
        a = parts[units[lo][0]].start
        text = text_of(lo, hi)
        split = split_group(text, n) if n > 1 else None
        for k in range(n):
            start, end = split[k] if split else (0, len(text))
            spans[first + k] = body.span_lines(a + start, a + end)
    return spans
