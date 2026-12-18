"""The runs module: a record of each run of a simulation, test, sweep or processing job.

A run is read from its `run.md` (records.py) by a `run` reader, `markdown-runs` by default
(reader.py). The module only reads: it never starts a run, and never writes a run's record, its
inputs or its outputs. Every paragraph and bullet of a record is a commentable block, so a
run's assumptions and conclusions take threads as a document's paragraphs do.

Runs group into series (a sweep, a campaign). A run is `scratch` until someone marks it `kept`
or `key`; `failed` and `superseded` runs stay on record but fold away on the list page with the
scratch ones, so the runs that matter stand out.

A bullet's backticked references resolve as links: `root:path` against the project's [roots]
(an image shows inline), and everything else as a checkpoint's evidence does (URL, repo@sha,
an address, a path inside a root).
"""
from __future__ import annotations

import traceback
from pathlib import Path

from ...address import valid_item_id
from ...errors import ConfigError, NotFound
from ...files import file_url, relative_to_root, resolve_in_root
from ...plugins import module
from ..base import Module
from ..checkpoints.reader import URL_RE, classify_ref
from . import records

MODULE_KEYS = ("reader", "threads")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}
CHECKED_REFS = ("Inputs", "Config", "Outputs")   # sections whose root:path refs must exist


def _rooted(ctx, ref: str):
    """(root name, path) when `ref` reads `root:path` for a configured root, else None."""
    if URL_RE.match(ref):
        return None
    name, sep, rel = ref.partition(":")
    if not sep or name not in ctx.roots:
        return None
    return name, rel


def classify(ctx, ref: str) -> dict:
    """{ref, kind, href, exists, image, root} for one backticked reference of a record;
    `root` names the root of a `root:path` reference, and is null for any other."""
    rooted = _rooted(ctx, ref)
    if rooted is None:
        out = classify_ref(ctx, ref)
        out.update(exists=out["kind"] in ("url", "commit", "address") or bool(out["href"]),
                   image=False, root=None)
        return out
    name, rel = rooted
    rel = rel.strip().rstrip("/")
    found = resolve_in_root(ctx.roots[name], rel) if rel else None
    is_file = found is not None and found.is_file()
    return {"ref": ref, "kind": "path", "href": file_url(name, rel) if is_file else None,
            "exists": found is not None,
            "image": is_file and found.suffix.lower() in IMAGE_SUFFIXES, "root": name}


@module
class RunsModule(Module):
    name = "runs"
    title = "Runs"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.runs"
        reader_name = options.get("reader", "markdown-runs")
        if not isinstance(reader_name, str):
            raise ConfigError(f"{where}.reader: must be a reader name")
        reader_options = {k: v for k, v in options.items() if k not in MODULE_KEYS}
        self.reader = ctx.registry.reader(reader_name, "run")(ctx, reader_options, where)
        if "threads" not in self.options and getattr(self.reader, "dir_rel", None):
            # By default a run's threads sit beside its directory.
            self.options["threads"] = {"live": f"{self.reader.dir_rel}/{{item}}-review.md"}
        self.thread_store()   # validate [modules.runs.threads] at startup

    @property
    def records_dir(self) -> str | None:
        """The runs directory, relative to the project root (the agent guide's file map)."""
        return getattr(self.reader, "dir_rel", None)

    # -- the catalogue --------------------------------------------------------------------
    def _collect(self) -> tuple:
        """([Run] newest first, problems)."""
        try:
            runs = self.reader.entries()
        except Exception as exc:
            traceback.print_exc()
            return [], [f"entries() failed: {exc!r}"]
        problems, seen, out = [], set(), []
        for run in runs:
            if not valid_item_id(run.id):
                problems.append(f"invalid run id {run.id!r} (skipped)")
                continue
            if run.id in seen:
                problems.append(f"duplicate run id {run.id!r}; the first is shown")
                continue
            seen.add(run.id)
            out.append(run)
        out.sort(key=lambda r: (r.started, r.id), reverse=True)
        return out, problems

    def runs(self) -> list:
        return self._collect()[0]

    def resolve(self, item_id) -> records.Run:
        getter = getattr(self.reader, "get", None)
        if getter is not None:
            return getter(item_id)
        for run in self.runs():
            if run.id == item_id:
                return run
        raise NotFound(f"no item runs/{item_id}")

    def item_ids(self) -> list:
        return [run.id for run in self.runs()]

    def item_source(self, item_id: str):
        try:
            return self.resolve(item_id).source
        except NotFound:
            return None

    # -- item shapes ----------------------------------------------------------------------
    def _summary(self, run) -> dict:
        badges = []
        count = self.ctx.threads.open_count(self, run.id)
        if count:
            badges.append({"kind": "open-threads", "count": count})
        return {"address": f"runs/{run.id}", "module": "runs", "id": run.id,
                "title": run.title, "date": run.date, "started": run.started,
                "series": run.series, "status": run.status, "author": run.author,
                "params": [list(p) for p in run.pairs("Config")],
                "metrics": [list(p) for p in run.pairs("Metrics")], "badges": badges}

    def items(self) -> list:
        return [self._summary(run) for run in self.runs()]

    def item(self, item_id: str) -> dict:
        run = self.resolve(item_id)
        out = self._summary(run)
        runs = self.runs()
        titles = {r.id: r.title for r in runs}
        replaced = [{"id": r.id, "title": r.title} for r in runs
                    if r.superseded_by == run.id]
        out.update({
            "finished": run.finished, "exit": run.exit,
            "superseded_by": ({"id": run.superseded_by,
                               "title": titles.get(run.superseded_by)}
                              if run.superseded_by else None),
            "replaces": replaced,
            "source": relative_to_root(run.source, self.ctx.root) if run.source else None,
            "sha": run.sha,
            "lists": {name: [{"text": text, "refs": [classify(self.ctx, r)
                                                     for r in records.refs(text)]}
                             for text in entries]
                      for name, entries in run.lists.items()},
            "blocks": records.build_blocks(run),
        })
        return out

    # -- the home page --------------------------------------------------------------------
    def home_card(self) -> dict | None:
        runs = self.runs()
        counts = {status: sum(r.status == status for r in runs) for status in records.STATUSES}
        kept = counts["kept"] + counts["key"]
        parts = ["kept"] + [f"{counts[s]} {s}" for s in ("scratch", "failed") if counts[s]]
        series = {}
        for run in runs:                                   # newest first: first seen = latest
            series.setdefault(run.series, []).append(run)
        rows = []
        for name, members in series.items():
            n_kept = sum(r.status in records.KEPT for r in members)
            rows.append({"label": name or "Other runs", "address": "runs", "badges": [],
                         "detail": f"{len(members)} {'run' if len(members) == 1 else 'runs'}"
                                   + (f", {n_kept} kept" if n_kept else "")})
        return {"module": "runs", "title": self.title, "rows": rows,
                "tile": {"label": "Runs", "value": str(kept), "detail": " · ".join(parts)}}

    def activity(self) -> list:
        """Each kept, key or superseded run on its own; scratch and failed runs folded into one
        entry per day and series, so a sweep of many runs is one line."""
        out, folded = [], {}
        for run in self.runs():
            if not run.started:
                continue
            if run.status in ("scratch", "failed"):
                key = (run.date, run.series)
                group = folded.setdefault(key, {"latest": run.started, "scratch": 0,
                                                "failed": 0})
                group[run.status] += 1
                continue
            out.append({"date": run.started, "kind": "run", "title": run.title,
                        "address": f"runs/{run.id}", "by": run.author,
                        "detail": run.status + (f" · {run.series}" if run.series else "")})
        for (_date, series), group in folded.items():
            parts = [f"{group[s]} {s}" for s in ("scratch", "failed") if group[s]]
            n = group["scratch"] + group["failed"]
            out.append({"date": group["latest"], "kind": "run",
                        "title": f"{n} {'run' if n == 1 else 'runs'}", "address": "runs",
                        "detail": ", ".join(parts) + (f" · {series}" if series else "")})
        return out

    # -- check ----------------------------------------------------------------------------
    def check(self) -> list:
        problems = list(getattr(self.reader, "check", lambda: [])())
        runs, collect_problems = self._collect()
        problems.extend(collect_problems)
        ids = {run.id for run in runs}
        for run in runs:
            label = (relative_to_root(run.source, self.ctx.root) if run.source
                     else f"runs/{run.id}")
            if run.superseded_by and run.superseded_by not in ids:
                problems.append(f"{label}: superseded_by {run.superseded_by!r} is not a run")
            if run.status == "superseded" and not run.superseded_by:
                problems.append(f"{label}: a superseded run names the run that replaced it "
                                "(superseded_by)")
            if run.author and run.author not in self.ctx.people:
                problems.append(f"{label}: author {run.author!r} is not in [people]")
            for section in CHECKED_REFS:
                for text in run.lists.get(section, []):
                    for ref in records.refs(text):
                        problems.extend(f"{label}: {section}: {p}"
                                        for p in self._ref_problems(ref))
        return problems

    def _ref_problems(self, ref: str) -> list:
        if URL_RE.match(ref):
            return []
        name, sep, rel = ref.partition(":")
        if not sep or not records.NAME_RE.match(name) or " " in ref:
            return []          # not a root:path reference
        if name not in self.ctx.roots:
            return [f"`{ref}`: unknown root {name!r}"]
        if not classify(self.ctx, ref)["exists"]:
            return [f"`{ref}`: not found"]
        return []
