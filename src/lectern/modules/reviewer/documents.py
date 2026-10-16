"""The built-in `markdown-documents` reader: markdown files -> text blocks with stable ids.

Per document: YAML front matter and HTML comments are stripped; the first '# ' heading is the
title; the '## ' section named by `figure_list_heading` is parsed as figure slots and removed;
sections named in `drop_headings` are removed; math and \\cite{} are protected from Markdown;
the rendered HTML is split into top-level blocks, each stamped with pid `<id>-p<n>` in
document order.

Block.text is exactly the text the browser's blockText() derives from the rendered block:
whitespace between blocks belongs to no block, and math contributes nothing (KaTeX renders it
aria-hidden, which blockText() skips).
"""
from __future__ import annotations

import html as html_mod
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import markdown

from ...errors import ConfigError
from ...plugins import REQUIRED, read_options, reader
from ...threads.mdstore import split_lines
from .figures import caption_html, parse_figure_list
from .protect import protect, restore
from .references import compile_patterns, link_references

RE_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
RE_FIGREF = re.compile(r"\(Figure:\s*([A-Za-z0-9_.-]+)\s*\)")
RE_H1 = re.compile(r"^#\s+(.*)$", re.MULTILINE)
RE_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
VOID = {"br", "hr", "img", "input", "meta", "link"}


@dataclass
class Block:
    pid: str
    html: str
    text: str
    tag: str
    figure_refs: list = field(default_factory=list)
    source: dict | None = None    # {path, line_start, line_end} (LaTeX, P4 spec §6)
    in_figure: str | None = None  # the fid of the figure this block is the caption of


@dataclass
class DocEntry:
    id: str
    source: Path
    title: str
    stub: bool = False            # listed, but its file does not exist (LaTeX file mode)
    notes: int = 0                # note markers in it (P4 spec §4.8)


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


def caption_blocks(doc_id: str, figures, references=()) -> list:
    """A caption block per captioned figure-list entry (P5 spec §7), so a caption takes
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


def _title(raw: str, fallback: str) -> tuple:
    h1 = RE_H1.search(raw)
    if not h1:
        return fallback, raw
    return h1.group(1).strip(), raw[:h1.start()] + raw[h1.end():]


def split_sections(body: str, figure_heading: str, drop_headings) -> tuple:
    """(kept markdown, figure-list block). '## ' sections whose lowercased name starts with
    `figure_heading` become the figure list; those starting with a drop heading vanish."""
    figure_key = figure_heading.strip().lower()
    drops = [d.strip().lower() for d in drop_headings if d.strip()]
    kept, figure_lines, current = [], [], None
    for line in split_lines(body):
        if line.startswith("## "):
            name = line[3:].strip().lower()
            if figure_key and name.startswith(figure_key):
                current = "figures"
                continue
            if any(name.startswith(d) for d in drops):
                current = "drop"
                continue
            current = None
        if current == "figures":
            figure_lines.append(line)
        elif current is None:
            kept.append(line)
    return "".join(kept), "".join(figure_lines)


@reader("markdown-documents", shape="document")
class MarkdownDocuments:
    OPTIONS = {
        "documents": (str, REQUIRED),
        "exclude": (list, []),
        "id_pattern": (str, r"^(?P<id>.+?)\.md$"),
        "figure_list_heading": (str, "Figures"),
        "drop_headings": (list, []),
        "references": (list, []),       # P5 spec §8.2: [{pattern}] cross-references to link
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
        self._cache = {}  # Path -> (stat signature, Document); F2: avoid re-parsing per call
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
        # F2 (review I1): a request can ask for the same document many times over (once per
        # figure item, once per check() cross-reference, ...); reparsing every time was the
        # measured hot path. Cache by source path, keyed on (mtime, size) so an edited file still
        # reloads. Callers must not mutate the returned Document -- none do today (verified).
        path = entry.source
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        cached = self._cache.get(path)
        if cached is not None and cached[0] == sig:
            return cached[1]
        raw = _prepare(path.read_text(encoding="utf-8-sig"))
        title, raw = _title(raw, entry.title)
        body, figure_block = split_sections(raw, self.figure_heading, self.drop_headings)
        protected, store = protect(body)
        rendered = markdown.Markdown(extensions=["tables", "sane_lists"]).convert(protected)
        tagger = _Tagger(entry.id)
        tagger.feed(link_references(restore(rendered, store), self.references))
        tagger.close()
        blocks = [b for b in tagger.blocks if b.html.strip()]
        figures = parse_figure_list(figure_block)
        blocks += caption_blocks(entry.id, figures, self.references)
        doc = Document(entry.id, title, entry.source, blocks, figures)
        self._cache[path] = (sig, doc)
        return doc
