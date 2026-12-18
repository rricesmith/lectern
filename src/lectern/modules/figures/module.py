"""The figures module: the figure manifest resolved against the file roots, where each
figure is used in the reviewer's documents, and the images no figure claims."""
from __future__ import annotations

import os
from pathlib import Path

from ...errors import ConfigError, NotFound
from ...files import relative_to_root
from ...http.server import json_response
from ...plugins import module
from ..base import Module, Route
from ..reviewer.figures import caption_html
from .resolve import image, images_in, resolve

MODULE_KEYS = ("reader", "threads", "scan", "reference_label", "current_label")
MAX_SCAN = 5000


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
        """An entry resolved (the full item minus address and used_in). This is also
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

        runs_module = self.ctx.modules.get("runs")
        runs = (runs_module.figure_runs(entry.made_by, [final] + candidates)
                if runs_module is not None and hasattr(runs_module, "figure_runs") else [])

        return {"id": entry.id, "title": entry.title, "status": entry.status, "key": entry.key,
                "line": entry.line, "labels": dict(self.labels), "reference": reference,
                "candidates": candidates, "final": final, "current": current,
                "made_by": text(entry.made_by), "to_make": text(entry.to_make),
                "notes": text(entry.notes), "runs": runs, "problems": problems}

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
        """Every figure the reviewer's documents name, known to the manifest or not ({} when
        the reviewer is off). Strict uses are markdown `**Figure <id>**` citations."""
        reviewer = self.ctx.modules.get("reviewer")
        if reviewer is None or not hasattr(reviewer, "figure_uses"):
            return {}
        return reviewer.figure_uses()

    def _uses(self) -> dict:
        known = set(self.item_ids())
        return {fid: uses for fid, uses in self._all_uses().items() if fid in known}

    # -- items ----------------------------------------------------------------------------
    def _ordered(self, entries, uses) -> list:
        """Placed figures in paper order -- by the document of their first use, then by that
        use's `order` (increasing in document order; for a use without one, its `number`) --
        then the unplaced ones in manifest order."""
        reviewer = self.ctx.modules.get("reviewer")
        doc_order = ({f"reviewer/{i}": n for n, i in enumerate(reviewer.item_ids())}
                     if reviewer is not None else {})

        def key(pair):
            index, entry = pair
            placed = uses.get(entry.id)
            if placed:
                first = placed[0]
                return (0, doc_order.get(first["address"], len(doc_order)),
                        first.get("order", first.get("number", 0)), index)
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
            "runs": [{k: r[k] for k in ("id", "status", "state", "how")} for r in fig["runs"]],
            "badges": ([{"kind": "open-threads", "count": count}] if count else []) + (
                [{"kind": "stale-run"}] if any(r["state"] in ("stale", "missing")
                                               for r in fig["runs"]) else []),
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

    # -- the map --------------------------------------------------------------------------
    def graph_nodes(self) -> list:
        """One node per figure; a final figure supports what shows it."""
        return [{"id": s["address"], "address": s["address"], "title": s["title"] or s["id"],
                 "status": s["status"], "key": bool(s["key"]),
                 "support": 1 if s["status"] == "final" else 0,
                 "stale": any(b["kind"] == "stale-run" for b in s["badges"])}
                for s in self.items()]

    def links(self) -> list:
        """A figure was made by the runs it links to."""
        runs = self.ctx.modules.get("runs")
        if runs is None or not hasattr(runs, "node_id"):
            return []
        out = []
        for s in self.items():
            for r in s.get("runs", []):
                out.append({"from": s["address"], "to": runs.node_id(r["id"]),
                            "kind": "made-by"})
        return out

    # -- unclaimed images -----------------------------------------------------------------
    def _claimed(self) -> set:
        """Resolved absolute paths of every file a manifest path names. Records an SVG sibling
        only when the manifest names the raster; when it names the SVG directly, only the SVG
        lands here -- unclaimed()'s own per-directory OR-check is what keeps the paired raster
        off the unclaimed list."""
        claimed = set()
        for entry in self._entries():
            for im in self._resolve_all(entry.reference + entry.candidates + entry.final):
                if not im["src"]:
                    continue
                root = Path(self.ctx.roots[im["root"]])
                claimed.add((root / im["path"]).resolve())
                if im["svg_path"]:
                    claimed.add((root / im["svg_path"]).resolve())
        return claimed

    def unclaimed(self) -> dict:
        """Images under the `scan` directories that no manifest path names. A
        directory junction/symlink nested under a scan directory is never walked past its
        boundary: `os.walk`'s `followlinks=False` is not a reliable guard for a Windows
        junction, so containment and loop protection are enforced explicitly below, by
        resolved path, rather than relied on from the walk itself."""
        claimed = self._claimed()
        groups, seen, count = {}, set(), 0
        for root_name, rel in self.scan:
            base = Path(self.ctx.roots[root_name]).resolve()
            start = (base / rel).resolve() if rel else base
            if not start.is_dir() or not (start == base or start.is_relative_to(base)):
                continue
            visited = {start}
            for dirpath, dirnames, _files in os.walk(start):
                here = Path(dirpath)
                kept = []
                for d in sorted(dirnames):
                    if d.startswith("."):
                        continue
                    child = (here / d).resolve()
                    if not (child == base or child.is_relative_to(base)) or child in visited:
                        continue
                    visited.add(child)
                    kept.append(d)
                dirnames[:] = kept
                for main, svg in images_in(here):
                    resolved = main.resolve()
                    if not (resolved == base or resolved.is_relative_to(base)):
                        continue
                    svg_resolved = svg.resolve() if svg is not None else None
                    if svg_resolved is not None and \
                            not (svg_resolved == base or svg_resolved.is_relative_to(base)):
                        svg_resolved = None
                    if resolved in seen or resolved in claimed or \
                            (svg_resolved is not None and svg_resolved in claimed):
                        continue
                    if count >= MAX_SCAN:
                        return {"groups": self._group_list(groups), "truncated": True}
                    seen.add(resolved)
                    count += 1
                    rel_main = resolved.relative_to(base).as_posix()
                    rel_svg = svg_resolved.relative_to(base).as_posix() if svg_resolved else None
                    key = (root_name, here.resolve().relative_to(base).as_posix())
                    groups.setdefault(key, []).append(image(root_name, rel_main, "", rel_svg))
        return {"groups": self._group_list(groups), "truncated": False}

    @staticmethod
    def _group_list(groups: dict) -> list:
        return [{"dir": f"{root}:{'' if rel == '.' else rel}", "images": images}
                for (root, rel), images in groups.items()]

    def routes(self) -> list:
        return [Route("GET", r"/api/figures/unclaimed", self._get_unclaimed)]

    def _get_unclaimed(self, _req, _m):
        return json_response(self.unclaimed())

    # -- home card and check --------------------------------------------------------------
    def home_card(self) -> dict:
        entries, uses = self._entries(), self._uses()
        counts = {
            "Final": sum(e.status == "final" for e in entries),
            "Candidate": sum(e.status == "candidate" for e in entries),
            "To make": sum(e.status == "to-make" for e in entries),
            "Unplaced": sum(e.id not in uses for e in entries),
            "Key": sum(e.key for e in entries),
            "Problems": len(self.check()),
        }
        rows = [{"label": label, "detail": str(n), "address": "figures", "badges": []}
                for label, n in counts.items() if n]
        parts = ["final"] + [f"{counts[k]} {k.lower()}" for k in ("To make", "Candidate")
                             if counts[k]]
        tile = {"label": "Figures", "value": f"{counts['Final']}/{len(entries)}",
                "detail": " · ".join(parts)}
        return {"module": "figures", "title": self.title, "rows": rows, "tile": tile}

    def check(self) -> list:
        problems = list(self.reader.check())
        known = set()
        for entry in self._entries():
            known.add(entry.id)
            # A path with no root: prefix is already reported by the reader above, with its
            # manifest line; resolving it here would only repeat the same message without
            # one. Only resolve paths the reader considers well-formed.
            rooted = [fp for fp in entry.reference + entry.candidates + entry.final
                     if fp.root is not None]
            for im in self._resolve_all(rooted):
                if im["error"]:
                    problems.append(f"{entry.id}: {im['error']}")
        for fid, uses in sorted(self._all_uses().items()):
            if fid not in known:
                for use in uses:
                    if not use.get("strict", True):
                        continue      # a LaTeX label that is not a manifest id: normal
                    problems.append(f"{use['address']} cites Figure {fid}, which the manifest "
                                    "lacks")
        return problems
