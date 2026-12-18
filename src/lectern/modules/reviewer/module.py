"""The reviewer module: the project's documents on one page, commentable text blocks."""
from __future__ import annotations

import re
import urllib.parse

from pathlib import Path

from ...address import valid_item_id
from ...errors import ConfigError, NotFound
from ...files import relative_to_root
from ...threads.anchors import resolve as resolve_anchor
from ...plugins import module
from ..base import Module
from .edits import Edits
from .figures import slot, slug, source_slot
from .references import resolve_references

MODULE_KEYS = ("reader", "meta", "threads", "figure_roots", "editing", "edits")


def _mark_shared(blocks) -> None:
    """Set `shared: true` on every block (as served) whose source lines overlap another
    block's in the same file."""
    spans = sorted((s["path"], s["line_start"], s["line_end"], k)
                   for k, b in enumerate(blocks)
                   if (s := b.get("source")) and isinstance(s.get("line_start"), int)
                   and isinstance(s.get("line_end"), int))
    for i, (path, _start, end, k) in enumerate(spans):
        for other_path, other_start, _end, other in spans[i + 1:]:
            if other_path != path or other_start > end:
                break
            blocks[k]["shared"] = blocks[other]["shared"] = True


def _stem(path: Path) -> str:
    """A file's resolved path without its extension: x.pdf and its x.png sibling are one
    figure."""
    try:
        return str(path.resolve().with_suffix(""))
    except (OSError, RuntimeError, ValueError):
        return str(path.with_suffix(""))


REF_HREF_RE = re.compile(r'<a class="ref" href="#/reviewer/([^"#/]+)"')


@module
class ReviewerModule(Module):
    name = "reviewer"
    title = "Reviewer"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.reviewer"
        reader_name = options.get("reader", "markdown-documents")
        if not isinstance(reader_name, str):
            raise ConfigError(f"{where}.reader: must be a reader name")
        reader_options = {k: v for k, v in options.items() if k not in MODULE_KEYS}
        self.reader = ctx.registry.reader(reader_name, "document")(ctx, reader_options, where)
        self.meta_reader = None
        meta = options.get("meta")
        if meta is not None:
            if not isinstance(meta, dict) or not isinstance(meta.get("reader"), str):
                raise ConfigError(f"{where}.meta: must be a table with a 'reader' name")
            meta_options = {k: v for k, v in meta.items() if k != "reader"}
            self.meta_reader = ctx.registry.reader(meta["reader"], "document-meta")(
                ctx, meta_options, f"{where}.meta")
        names = options.get("figure_roots", list(ctx.roots))
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ConfigError(f"{where}.figure_roots: must be a list of root names")
        unknown = [n for n in names if n not in ctx.roots]
        if unknown:
            raise ConfigError(f"{where}.figure_roots: unknown root(s) {', '.join(unknown)}")
        self.figure_roots = [(n, ctx.roots[n]) for n in names]
        editing = options.get("editing", True)
        if not isinstance(editing, bool):
            raise ConfigError(f"{where}.editing: must be true or false")
        self.editing = editing
        self.edits = Edits(self, options.get("edits"), f"{where}.edits")
        self.thread_store()  # validate [modules.reviewer.threads] at startup

    # -- catalogue: meta rows in order, then documents the meta does not name -------------
    def _catalog(self) -> list:
        documents = self.reader.entries()
        by_id = {d.id: d for d in documents}
        rows, seen = [], set()
        for meta in (self.meta_reader.entries() if self.meta_reader else []):
            item_id = str(meta.get("id", ""))
            if not valid_item_id(item_id) or item_id in seen:
                continue
            seen.add(item_id)
            rows.append((item_id, by_id.get(item_id), meta))
        for doc in documents:
            if doc.id not in seen:
                seen.add(doc.id)
                rows.append((doc.id, doc, None))
        return rows

    def _find(self, item_id: str) -> tuple:
        for row in self._catalog():
            if row[0] == item_id:
                return row
        raise NotFound(f"no item reviewer/{item_id}")

    def item_ids(self) -> list:
        return [row[0] for row in self._catalog()]

    def source_blocks(self, item_id: str) -> list:
        """The reader's blocks of an item, as loaded now (each with its `source` when the reader
        gives one); [] for a stub or an item without a document. NotFound for an unknown item."""
        _item_id, doc, _meta = self._find(item_id)
        loaded = self.reader.load(doc) if doc else None
        if loaded is None or getattr(loaded, "stub", False):
            return []
        return list(loaded.blocks)

    def item_source(self, item_id: str):
        for row_id, doc, _meta in self._catalog():
            if row_id == item_id:
                return doc.source if doc else None
        return None

    @staticmethod
    def _meta_json(meta) -> dict:
        meta = meta or {}

        def text(key):
            value = meta.get(key)
            return None if value in (None, "") else str(value)

        links = [{"label": str(link["label"]), "href": str(link["href"])}
                 for link in (meta.get("links") or [])
                 if isinstance(link, dict) and link.get("label") and link.get("href")]
        return {"status": text("status"), "touched": text("touched"),
                "owner": text("owner"), "links": links}

    def _rel(self, path: Path) -> str:
        return relative_to_root(path, self.ctx.root)

    def items(self) -> list:
        out = []
        for item_id, doc, meta in self._catalog():
            m = self._meta_json(meta)
            count = self.ctx.threads.open_count(self, item_id)
            title = (meta or {}).get("title") or (doc.title if doc else item_id)
            badges = [{"kind": "open-threads", "count": count}] if count else []
            notes = getattr(doc, "notes", 0) if doc else 0
            if notes:
                badges.append({"kind": "notes", "count": notes})
            edits = self.edits.unreviewed(item_id) if self.editing else 0
            if edits:
                badges.append({"kind": "unreviewed-edits", "count": edits})
            out.append({
                "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
                "title": str(title), "status": m["status"], "date": m["touched"],
                "stub": doc is None or getattr(doc, "stub", False),
                "badges": badges,
            })
        return out

    def item(self, item_id: str) -> dict:
        item_id, doc, meta = self._find(item_id)
        loaded = self.reader.load(doc) if doc else None
        if loaded is not None and getattr(loaded, "stub", False):
            loaded = None
        blocks, figures = [], []
        if loaded is not None:
            blocks = [self._block_json(b) for b in loaded.blocks]
            _mark_shared(blocks)
            first_ref = {}
            for b in loaded.blocks:
                for ref in b.figure_refs:
                    first_ref.setdefault(slug(ref), b.pid)
            figures_module = self.ctx.modules.get("figures")
            lookup = figures_module.lookup() if figures_module is not None else None
            counters = {"figure": 0, "table": 0}
            for fig in loaded.figures:
                if getattr(fig, "panels", None) is not None:
                    entry = source_slot(fig, self.figure_roots, lookup)
                else:
                    counters[fig.kind] += 1
                    entry = slot(fig, counters[fig.kind], self.figure_roots,
                                 first_ref.get(fig.fid), lookup)
                if entry["kind"] == "manifest":
                    entry["open_threads"] = self.ctx.threads.open_count(figures_module,
                                                                        fig.fid)
                figures.append(entry)
            finders = []

            def resolve(html):
                if 'data-ref="' not in html:
                    return html
                finders[:] = finders or self._reference_finders()
                return resolve_references(html, *finders)
            for b in blocks:
                b["html"] = resolve(b["html"])
            for f in figures:
                f["caption_html"] = resolve(f["caption_html"])
        # A stub is titled as items() titles it: by its reader (from the file name).
        title = (meta or {}).get("title") or (
            loaded.title if loaded is not None else doc.title if doc is not None else item_id)
        edits = []
        if self.editing:
            edits = self.edits.listing(item_id, loaded.blocks if loaded is not None else [])
        return {
            "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
            "title": str(title), "stub": loaded is None,
            "source": self._rel(doc.source) if doc else None,
            "meta": self._meta_json(meta), "blocks": blocks, "figures": figures,
            "editable": self.editing, "edits": edits,
        }

    def routes(self) -> list:
        return self.edits.routes()

    def _reference_finders(self) -> tuple:
        """(find_item, find_figure) for a document's reference placeholders.
        An item matches by id, or, when both are numbers, by value ("3" finds "03"); a figure
        by its id (or its label's slug), in the first document that lists it."""
        ids = self.item_ids()
        numbered = {}
        for item_id in ids:
            if item_id.isascii() and item_id.isdigit():
                numbered.setdefault(int(item_id), []).append(item_id)
        shown = {}
        for item_id, doc, _meta in self._catalog():
            loaded = self.reader.load(doc) if doc else None
            for fig in (getattr(loaded, "figures", None) or []):
                shown.setdefault(fig.fid, item_id)

        def find_item(value):
            if value in ids:
                return value
            same = numbered.get(int(value), []) if value.isascii() and value.isdigit() else []
            return same[0] if len(same) == 1 else None

        def find_figure(value):
            fid = value if value in shown else slug(value)
            return (shown[fid], fid) if fid in shown else None
        return find_item, find_figure

    def _reference_problems(self) -> list:
        """Reference matches with no target: `<item>: "§12" matches no item`."""
        problems, finders = [], None
        for item_id, doc, _meta in self._catalog():
            loaded = self.reader.load(doc) if doc else None
            for b in (getattr(loaded, "blocks", None) or []):
                if 'data-ref="' not in b.html:
                    continue
                finders = finders or self._reference_finders()
                missing = []
                resolve_references(b.html, *finders, unresolved=missing)
                problems.extend(f'{item_id}: "{text}" matches no {kind}'
                                for kind, _value, text in missing)
        return problems

    @staticmethod
    def _block_json(b) -> dict:
        """A block for the API. The fields beyond pid, tag, html and text are optional on a
        reader's objects, so they are read with defaults here, as everywhere in this module."""
        out = {"pid": b.pid, "tag": b.tag, "html": b.html, "text": b.text}
        for key in ("source", "in_figure"):
            value = getattr(b, key, None)
            if value is not None:
                out[key] = value
        return out

    def figure_uses(self) -> dict:
        """{figure id: [{address, title, number, order, strict}]} for every figure a document
        names, in document order. A markdown `**Figure <id>**`
        entry is a strict use (the manifest must know the id); a captioned LaTeX figure is not
        (its label is a manifest id only when the author makes it one). `number` is the
        figure's number in that document. `order` increases in document order and only its
        ordering within one document means anything: a markdown use's is its position among
        the document's figures and tables, a LaTeX use's counts the figures of the whole
        project. Documents are loaded without asking the figures module anything, so the
        figures module can call this without recursion."""
        uses = {}
        for item_id, doc, meta in self._catalog():
            if doc is None:
                continue
            loaded = self.reader.load(doc)
            title = (meta or {}).get("title") or loaded.title
            number = 0
            for order, fig in enumerate(loaded.figures):
                if fig.kind != "figure":
                    continue
                use = {"address": f"reviewer/{item_id}", "title": f"{item_id} {title}"}
                if getattr(fig, "panels", None) is not None:
                    if getattr(fig, "number", None) is not None:
                        uses.setdefault(fig.fid, []).append(
                            dict(use, number=fig.number, order=getattr(fig, "order", 0),
                                 strict=False))
                    continue
                number += 1
                if fig.named:
                    uses.setdefault(fig.fid, []).append(
                        dict(use, number=number, order=order, strict=True))
        return uses

    # -- the map --------------------------------------------------------------------------
    def links(self) -> list:
        """A document cites another (a reference such as "§03" or "Section 2" resolving to it)
        and shows the manifest figures it names."""
        out = []
        finders = None
        for item_id, doc, _meta in self._catalog():
            loaded = self.reader.load(doc) if doc else None
            for b in (getattr(loaded, "blocks", None) or []):
                if 'data-ref="' not in b.html:
                    continue
                finders = finders or self._reference_finders()
                for target in REF_HREF_RE.findall(resolve_references(b.html, *finders)):
                    target = urllib.parse.unquote(target)
                    if target != item_id:
                        out.append({"from": f"reviewer/{item_id}",
                                    "to": f"reviewer/{target}", "kind": "cites"})
        figures = self.ctx.modules.get("figures")
        known = set(figures.item_ids()) if figures is not None else set()
        for fid, uses in self.figure_uses().items():
            if fid in known:
                out.extend({"from": u["address"], "to": f"figures/{fid}", "kind": "shows"}
                           for u in uses)
        return out

    def attention(self) -> dict:
        """The reviewer's edits from the page, per document."""
        if not self.editing:
            return {}
        out = {}
        for item_id, _doc, _meta in self._catalog():
            n = len(self.edits.entries(item_id))
            if n:
                out[f"reviewer/{item_id}"] = n
        return out

    # -- source locations -----------------------------------------------------------------
    def source_location(self, item_id: str, anchor) -> dict | None:
        """Where a thread on reviewer/<item_id> points in the sources, and how sure that is:
        {path, line_start, line_end, status}. The block its anchor resolves to now, with the
        resolution's status (a best guess is "approximate"); the whole item (its file and the
        item's first and last lines in it) for an anchor found nowhere ("orphan") and for a
        thread without an anchor (status null). `anchor` is a thread anchor as the thread
        service's `clean_anchor` returns it, or None. None for an item with no document."""
        locate = self.source_locators([item_id]).get(item_id)
        return locate(anchor) if locate is not None else None

    def source_locators(self, item_ids) -> dict:
        """{item id: locate(anchor)} for each of `item_ids` that has a document: the batch form
        of source_location, which the thread service uses to locate a whole listing. One pass
        over the reader's documents (sources need no meta), and each document loaded once."""
        wanted, documents = set(item_ids), {}
        for doc in self.reader.entries():
            if doc.id in wanted:
                documents.setdefault(doc.id, doc)
        return {item_id: self._locator(doc) for item_id, doc in documents.items()}

    def _locator(self, doc):
        """locate(anchor) -> {path, line_start, line_end, status} for one document, loaded here
        once. The whole item is its own file with the first and last lines of its blocks in
        that file; with no such block (a stub, a document whose blocks could not be placed, an
        item whose text all comes from the files it inputs) it is that file with null lines,
        never one file's name with another file's lines. A block the reader gives no source
        stands for the whole item."""
        path = self._rel(doc.source)
        blocks = self.reader.load(doc).blocks
        lined = {b.pid: source for b in blocks
                 if (source := getattr(b, "source", None)) is not None}
        own = [s for s in lined.values() if s.get("path") == path
               and isinstance(s.get("line_start"), int) and isinstance(s.get("line_end"), int)]
        whole = {"path": path,
                 "line_start": min(s["line_start"] for s in own) if own else None,
                 "line_end": max(s["line_end"] for s in own) if own else None}
        texts = [(b.pid, b.text) for b in blocks]

        def locate(anchor):
            anchor = anchor or {}
            if not (anchor.get("pid") or anchor.get("quote")):
                return dict(whole, status=None)
            res = resolve_anchor(anchor, texts)
            if res.pid is None:
                return dict(whole, status="orphan")
            return dict(lined.get(res.pid, whole), status=res.status)
        return locate

    def owes(self) -> list:
        """While editing is on, every agent owes the review of the reviewer's unreviewed edits:
        one entry per item that has any, with their `count`."""
        if not self.editing:
            return []
        agents = [p.key for p in self.ctx.people.values() if p.role == "agent"]
        out = []
        for item_id, doc, meta in self._catalog():
            count = self.edits.unreviewed(item_id)
            if not count:
                continue
            title = (meta or {}).get("title") or (doc.title if doc else item_id)
            what = f"{count} unreviewed {'edit' if count == 1 else 'edits'} on {title}"
            out.extend({"who": key, "kind": "edits", "what": what,
                        "address": f"reviewer/{item_id}", "count": count} for key in agents)
        return out

    def home_card(self) -> dict:
        """One row per document: its status and badges; the tile counts the documents and
        what is open on them."""
        items = self.items()
        rows = [{"label": f"{s['id']} {s['title']}", "detail": s["status"] or "",
                 "address": s["address"], "badges": s["badges"]} for s in items]
        totals = {}
        for s in items:
            for badge in s["badges"]:
                totals[badge["kind"]] = totals.get(badge["kind"], 0) + badge["count"]
        parts = [f"{totals[kind]} {noun if totals[kind] == 1 else noun + 's'}"
                 for kind, noun in (("open-threads", "open thread"),
                                    ("unreviewed-edits", "unreviewed edit"))
                 if totals.get(kind)]
        tile = {"label": "Documents", "value": str(len(items)),
                "detail": " · ".join(parts) or "nothing open"}
        return {"module": "reviewer", "title": self.title, "rows": rows, "tile": tile}

    def activity(self) -> list:
        """While editing is on: the reviewer's edits from the page, one entry per item, day
        and author, with how many there were."""
        if not self.editing:
            return []
        out = []
        for item_id, doc, meta in self._catalog():
            groups = {}
            for entry in self.edits.entries(item_id):
                key = (entry.get("date") or "", entry.get("author") or "")
                groups[key] = groups.get(key, 0) + 1
            title = (meta or {}).get("title") or (doc.title if doc else item_id)
            for (date, author), count in groups.items():
                out.append({"date": date, "kind": "edit", "title": title,
                            "address": f"reviewer/{item_id}", "by": author,
                            "detail": f"{count} {'edit' if count == 1 else 'edits'}"})
        return out

    def _figure_problems(self) -> list:
        """Images of reader-placed (LaTeX) figures that cannot be shown, and figures whose
        \\includegraphics differs from their manifest entry's Final."""
        from .latex.graphics import resolve_panel
        problems = []
        figures_module = self.ctx.modules.get("figures")
        lookup = figures_module.lookup() if figures_module is not None else None
        for item_id, doc, _meta in self._catalog():
            if doc is None:
                continue
            for fig in self.reader.load(doc).figures:
                if getattr(fig, "panels", None) is None:
                    continue
                source = getattr(fig, "source", None)
                where = (f"{source['path']}:{source['line_start']}" if source
                         else f"reviewer/{item_id}")
                shown = []
                for panel in fig.panels:
                    if not panel["raw"]:
                        continue
                    got = resolve_panel(panel["raw"], getattr(fig, "search", []),
                                        self.figure_roots)
                    if got["error"]:
                        problems.append(f"{where}: figure {fig.fid}: {got['error']}")
                    if got["path"] is not None:
                        shown.append(_stem(got["path"]))
                found = lookup(fig.fid) if lookup is not None else None
                final = (found or {}).get("final")
                if final and final.get("src") and shown and \
                        _stem(Path(self.ctx.roots[final["root"]]) / final["path"]) not in shown:
                    raws = ", ".join(p["raw"] for p in fig.panels if p["raw"])
                    problems.append(f"{where}: figure {fig.fid} includes {raws} but its "
                                    f"manifest Final is {final['root']}:{final['path']}")
        return problems

    def _line_problems(self) -> list:
        """Blocks the reader gives a file but could not place in it."""
        problems = []
        for _item_id, doc, _meta in self._catalog():
            loaded = self.reader.load(doc) if doc else None
            for b in (getattr(loaded, "blocks", None) or []):
                source = getattr(b, "source", None)
                if source is not None and source.get("line_start") is None:
                    problems.append(f"{source['path']}: block {b.pid} has no source lines")
        return problems

    def check(self) -> list:
        problems = list(self.reader.check())
        problems.extend(self._line_problems())
        problems.extend(self.edits.problems())
        problems.extend(self._figure_problems())
        problems.extend(self._reference_problems())
        if self.meta_reader is not None:
            problems.extend(self.meta_reader.check())
            for meta in self.meta_reader.entries():
                if not valid_item_id(str(meta.get("id", ""))):
                    problems.append(f"meta row with invalid id {meta.get('id')!r} skipped")
        return problems
