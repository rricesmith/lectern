"""The reviewer module: the project's documents on one page, commentable text blocks."""
from __future__ import annotations

from pathlib import Path

from ...address import valid_item_id
from ...errors import ConfigError, NotFound
from ...files import relative_to_root
from ...plugins import module
from ..base import Module
from .figures import slot, slug

MODULE_KEYS = ("reader", "meta", "threads", "figure_roots")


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
            out.append({
                "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
                "title": str(title), "status": m["status"], "date": m["touched"],
                "stub": doc is None,
                "badges": [{"kind": "open-threads", "count": count}] if count else [],
            })
        return out

    def item(self, item_id: str) -> dict:
        item_id, doc, meta = self._find(item_id)
        loaded = self.reader.load(doc) if doc else None
        blocks, figures = [], []
        if loaded is not None:
            blocks = [{"pid": b.pid, "tag": b.tag, "html": b.html, "text": b.text}
                      for b in loaded.blocks]
            first_ref = {}
            for b in loaded.blocks:
                for ref in b.figure_refs:
                    first_ref.setdefault(slug(ref), b.pid)
            figures_module = self.ctx.modules.get("figures")
            lookup = figures_module.lookup() if figures_module is not None else None
            counters = {"figure": 0, "table": 0}
            for fig in loaded.figures:
                counters[fig.kind] += 1
                entry = slot(fig, counters[fig.kind], self.figure_roots,
                             first_ref.get(fig.fid), lookup)
                if entry["kind"] == "manifest":
                    entry["open_threads"] = self.ctx.threads.open_count(figures_module,
                                                                        fig.fid)
                figures.append(entry)
        title = (meta or {}).get("title") or (loaded.title if loaded else item_id)
        return {
            "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
            "title": str(title), "stub": loaded is None,
            "source": self._rel(doc.source) if doc else None,
            "meta": self._meta_json(meta), "blocks": blocks, "figures": figures,
        }

    def figure_uses(self) -> dict:
        """{figure id: [{address, title, number}]} for every `**Figure <id>**` entry in every
        document's figure list, in document order; `number` is the figure's number there (P3
        spec §4.1). Documents are loaded without asking the figures module anything, so the
        figures module can call this without recursion."""
        uses = {}
        for item_id, doc, meta in self._catalog():
            if doc is None:
                continue
            loaded = self.reader.load(doc)
            title = (meta or {}).get("title") or loaded.title
            number = 0
            for fig in loaded.figures:
                if fig.kind != "figure":
                    continue
                number += 1
                if fig.named:
                    uses.setdefault(fig.fid, []).append(
                        {"address": f"reviewer/{item_id}", "title": f"{item_id} {title}",
                         "number": number})
        return uses

    def home_card(self) -> dict:
        """One row per document: its status and open-thread badge."""
        rows = [{"label": f"{s['id']} {s['title']}", "detail": s["status"] or "",
                 "address": s["address"], "badges": s["badges"]} for s in self.items()]
        return {"module": "reviewer", "title": self.title, "rows": rows}

    def check(self) -> list:
        problems = list(self.reader.check())
        if self.meta_reader is not None:
            problems.extend(self.meta_reader.check())
            for meta in self.meta_reader.entries():
                if not valid_item_id(str(meta.get("id", ""))):
                    problems.append(f"meta row with invalid id {meta.get('id')!r} skipped")
        return problems
