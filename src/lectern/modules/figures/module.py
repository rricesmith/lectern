"""The figures module (P3): the figure manifest resolved against the file roots, where each
figure is used in the reviewer's documents, and the images no figure claims."""
from __future__ import annotations

from pathlib import Path

from ...errors import ConfigError, NotFound
from ...files import relative_to_root
from ...plugins import module
from ..base import Module
from ..reviewer.figures import caption_html
from .resolve import resolve

MODULE_KEYS = ("reader", "threads", "scan", "reference_label", "current_label")


def _scan_dirs(value, roots: dict, where: str) -> list:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{where}: must be a list of \"root:dir\" strings")
    out = []
    for entry in value:
        name, sep, rel = entry.partition(":")
        if not sep:
            raise ConfigError(f"{where}: {entry!r} must have the form \"root:dir\"")
        if name not in roots:
            raise ConfigError(f"{where}: unknown root {name!r} in {entry!r}")
        out.append((name, rel.strip().strip("/")))
    return out


@module
class FiguresModule(Module):
    name = "figures"
    title = "Figures"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.figures"
        reader_name = options.get("reader", "figure-manifest")
        if not isinstance(reader_name, str):
            raise ConfigError(f"{where}.reader: must be a reader name")
        reader_options = {k: v for k, v in options.items() if k not in MODULE_KEYS}
        self.reader = ctx.registry.reader(reader_name, "figure")(ctx, reader_options, where)
        self.labels = {}
        for key, default in (("reference_label", "Reference"), ("current_label", "Current")):
            value = options.get(key, default)
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"{where}.{key}: must be a non-empty string")
            self.labels[key.split("_")[0]] = value.strip()
        self.scan = _scan_dirs(options.get("scan", []), ctx.roots, f"{where}.scan")
        path = getattr(self.reader, "path", None)
        self.manifest_rel = relative_to_root(path, ctx.root) if path is not None else None
        self.thread_store()  # validate [modules.figures.threads] at startup

    # -- entries --------------------------------------------------------------------------
    def _entries(self) -> list:
        return self.reader.entries()

    def item_ids(self) -> list:
        return [e.id for e in self._entries()]

    def _resolve_all(self, paths) -> list:
        out = []
        for fp in paths:
            out.extend(resolve(self.ctx.roots, fp))
        return out

    def figure(self, entry) -> dict:
        """An entry resolved (spec §3.3, the full item minus address and used_in). This is also
        what a reviewer manifest slot embeds."""
        reference = self._resolve_all(entry.reference)
        candidates = self._resolve_all(entry.candidates)
        finals = self._resolve_all(entry.final[:1])
        final = finals[0] if finals else None
        if final is not None and final["src"]:
            current = {"mode": "final", "images": [final]}
        elif any(im["src"] for im in candidates):
            current = {"mode": "candidates", "images": candidates}
        else:
            current = {"mode": "to-make", "images": ([final] if final else []) + candidates}
        problems = list(dict.fromkeys(list(entry.problems) + [
            im["error"] for im in reference + candidates + finals if im["error"]]))

        def text(value):
            return caption_html(value) if value else None

        return {"id": entry.id, "title": entry.title, "status": entry.status, "key": entry.key,
                "line": entry.line, "labels": dict(self.labels), "reference": reference,
                "candidates": candidates, "final": final, "current": current,
                "made_by": text(entry.made_by), "to_make": text(entry.to_make),
                "notes": text(entry.notes), "problems": problems}

    def lookup(self):
        """For one request: parse the manifest once, resolve an entry the first time it is asked
        for. Returns get(figure_id) -> resolved figure dict, or None for an unknown id."""
        entries = {e.id: e for e in self._entries()}
        cache = {}

        def get(figure_id):
            entry = entries.get(figure_id)
            if entry is None:
                return None
            if figure_id not in cache:
                cache[figure_id] = self.figure(entry)
            return cache[figure_id]
        return get

    def _all_uses(self) -> dict:
        """Every `**Figure <id>**` citation in the reviewer's documents, known to the manifest
        or not ({} when the reviewer is off)."""
        reviewer = self.ctx.modules.get("reviewer")
        if reviewer is None or not hasattr(reviewer, "figure_uses"):
            return {}
        return reviewer.figure_uses()

    def _uses(self) -> dict:
        known = set(self.item_ids())
        return {fid: uses for fid, uses in self._all_uses().items() if fid in known}

    # -- items ----------------------------------------------------------------------------
    def _ordered(self, entries, uses) -> list:
        """Placed figures in paper order (document order, then number), then the unplaced ones
        in manifest order."""
        reviewer = self.ctx.modules.get("reviewer")
        doc_order = ({f"reviewer/{i}": n for n, i in enumerate(reviewer.item_ids())}
                     if reviewer is not None else {})

        def key(pair):
            index, entry = pair
            placed = uses.get(entry.id)
            if placed:
                first = placed[0]
                return (0, doc_order.get(first["address"], len(doc_order)), first["number"],
                        index)
            return (1, 0, 0, index)
        return [e for _i, e in sorted(enumerate(entries), key=key)]

    def _summary(self, entry, fig, uses) -> dict:
        count = self.ctx.threads.open_count(self, entry.id)
        current = fig["current"]["images"]
        return {
            "address": f"figures/{entry.id}", "module": "figures", "id": entry.id,
            "title": entry.title, "status": entry.status, "key": entry.key,
            "used_in": list(uses.get(entry.id, [])),
            "thumb": {"reference": fig["reference"][0] if fig["reference"] else None,
                      "current": current[0] if current else None},
            "problems": len(fig["problems"]),
            "badges": [{"kind": "open-threads", "count": count}] if count else [],
        }

    def items(self) -> list:
        uses = self._uses()
        return [self._summary(e, self.figure(e), uses)
                for e in self._ordered(self._entries(), uses)]

    def item(self, item_id: str) -> dict:
        for entry in self._entries():
            if entry.id == item_id:
                return dict(self.figure(entry), address=f"figures/{entry.id}",
                            module="figures", source=self.manifest_rel,
                            used_in=list(self._uses().get(entry.id, [])))
        raise NotFound(f"no item figures/{item_id}")
