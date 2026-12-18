"""The runs module: a record of each run of a simulation, test, sweep or processing job.

A run is read from its `run.md` (records.py) by a `run` reader, `markdown-runs` by default
(reader.py); `lectern run` (runner.py) writes one. Every paragraph and bullet of a record is a
commentable block, so a run's assumptions and conclusions take threads as a document's
paragraphs do. The code, inputs and outputs a record points at are only ever read: lectern
fingerprints them (fingerprint.py) and says whether the run still stands (freshness.py). The
only file of a run lectern changes after it is written is the record itself, in the project:
a check proposed or decided, or a new status.

Runs group into series (a sweep, a campaign). A run is `scratch` until someone marks it `kept`
or `key`; `failed` and `superseded` runs stay on record but fold away on the list page with the
scratch ones, so the runs that matter stand out.

A bullet's backticked references resolve as links: `root:path` against the project's [roots]
(an image shows inline), and everything else as a checkpoint's evidence does (URL, repo@sha,
an address, a path inside a root).
"""
from __future__ import annotations

import re
import time
import traceback
import urllib.parse
from pathlib import Path

from ... import safewrite

from ...address import valid_item_id
from ...errors import BadRequest, ConfigError, Forbidden, NotFound
from ...files import file_url, relative_to_root, resolve_in_root
from ...plugins import module
from ...http.server import Response, json_response
from ..base import Module, Route
from ..checkpoints import records as dates
from ..checkpoints.records import clean_note
from ..checkpoints.reader import URL_RE, classify_ref
from . import fingerprint, freshness, records

RUN_ADDRESS_RE = re.compile(r"\bruns/([A-Za-z0-9][A-Za-z0-9._-]*)")
MODULE_KEYS = ("reader", "threads", "series", "probes", "probe_files", "probe_interval")
SERIES_KEYS = {"code": list, "track": list, "inputs": list, "config_files": list,
               "outputs": list, "cwd": str}
INTERVAL_RE = re.compile(r"^\s*(\d+)\s*([smhd]?)\s*$")
INTERVAL_UNITS = {"": 60, "s": 1, "m": 60, "h": 3600, "d": 86400}
LOG_FILE = "output.log"
LOG_TAIL = 1 << 20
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
        self.series_defaults = self._read_series(options.get("series", {}), where)
        self.probes = self._read_strings(options.get("probes", []), f"{where}.probes")
        self.probe_files = self._read_strings(options.get("probe_files", []),
                                              f"{where}.probe_files", rooted=True)
        self.probe_interval = self._read_interval(options.get("probe_interval"),
                                                  f"{where}.probe_interval")
        self.hashes = fingerprint.HashCache(ctx.root)
        self._index = None
        self.probe_cache = fingerprint.ProbeCache(ctx.root)

    # -- options --------------------------------------------------------------------------
    def _read_strings(self, value, where: str, rooted: bool = False) -> list:
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip()
                                                  for v in value):
            raise ConfigError(f"{where}: must be a list of strings")
        if rooted:
            for v in value:
                name, sep, _rel = v.partition(":")
                if not sep or name not in self.ctx.roots:
                    raise ConfigError(f"{where}: {v!r} must be \"root:path\" with a root "
                                      "from [roots]")
        return [v.strip() for v in value]

    def _read_series(self, value, where: str) -> dict:
        if not isinstance(value, dict):
            raise ConfigError(f"{where}.series: must be a table of series")
        out = {}
        for name, table in value.items():
            here = f"{where}.series.{name}"
            if not records.NAME_RE.match(name) or not isinstance(table, dict):
                raise ConfigError(f"{here}: must be a table named with letters, digits, "
                                  "'.', '_' or '-'")
            entry = {}
            for key, val in table.items():
                kind = SERIES_KEYS.get(key)
                if kind is None:
                    raise ConfigError(f"{here}.{key}: unknown option; allowed: "
                                      f"{', '.join(SERIES_KEYS)}")
                if kind is list:
                    entry[key] = self._read_strings(val, f"{here}.{key}",
                                                    rooted=key != "code")
                    if key == "code":
                        unknown = [v for v in val if v not in self.ctx.roots]
                        if unknown:
                            raise ConfigError(f"{here}.code: {unknown[0]!r} is not a root")
                elif not isinstance(val, str):
                    raise ConfigError(f"{here}.{key}: must be a string")
                else:
                    entry[key] = val
            out[name] = entry
        return out

    @staticmethod
    def _read_interval(value, where: str):
        """Seconds, or None (no background refresh)."""
        if value is None:
            return None
        m = INTERVAL_RE.match(str(value)) if isinstance(value, (str, int)) else None
        if not m or int(m.group(1)) <= 0:
            raise ConfigError(f"{where}: must be a duration such as \"30m\", \"6h\" or "
                              "\"1d\"")
        return int(m.group(1)) * INTERVAL_UNITS[m.group(2)]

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
        fresh = None
        if run.status in records.KEPT:
            fresh = self.assess(run)
            if fresh["state"] in ("stale", "missing"):
                badges.append({"kind": "stale", "state": fresh["state"]})
            fresh = {"state": fresh["state"], "reasons": len(fresh["reasons"]),
                     "pending": fresh["pending"] is not None}
        return {"address": f"runs/{run.id}", "module": "runs", "id": run.id,
                "title": run.title, "date": run.date, "started": run.started,
                "series": run.series, "status": run.status, "author": run.author,
                "params": [list(p) for p in run.pairs("Config")],
                "metrics": [list(p) for p in run.pairs("Metrics")], "fresh": fresh,
                "badges": badges}

    def assess(self, run) -> dict:
        try:
            return freshness.assess(self, run)
        finally:
            self.hashes.save()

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
            "freshness": self.assess(run),
            "checks": [{k: c[k] for k in ("n", "by", "date", "text", "verdict", "decided_by",
                                          "decided_date", "reason")}
                       for c in records.checks(run)],
            "log": self._log_path(run) is not None,
        })
        return out

    def _log_path(self, run):
        if run.source is None:
            return None
        path = Path(run.source).parent / LOG_FILE
        return path if path.is_file() else None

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
        problems.extend(self._placement_problems())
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

    def _placement_problems(self) -> list:
        """Lectern's own files for runs must not sit inside a root that does not also hold the
        project: such a root is somebody else's tree (a code repository, a data directory),
        and lectern only reads those."""
        own = []
        if getattr(self.reader, "dir", None) is not None:
            own.append(("the runs directory", Path(self.reader.dir)))
        own.append(("the cache", Path(self.ctx.root) / fingerprint.CACHE_DIR))
        project = Path(self.ctx.root).resolve()
        problems = []
        for name, root in self.ctx.roots.items():
            try:
                base = Path(root).resolve()
            except OSError:
                continue
            if project == base or project.is_relative_to(base):
                continue
            for label, path in own:
                target = path.resolve()
                if target == base or target.is_relative_to(base):
                    problems.append(f"modules.runs: {label} ({relative_to_root(path, project)}) "
                                    f"is inside root {name!r}; lectern only reads the roots")
        return problems

    # -- who owes what --------------------------------------------------------------------
    def owes(self) -> list:
        people = list(self.ctx.people.values())
        reviewers = [p.key for p in people if p.role == "reviewer"]
        agents = [p.key for p in people if p.role == "agent"]
        out = []
        for run in self.runs():
            if run.status not in records.KEPT:
                continue
            fresh = self.assess(run)
            address = f"runs/{run.id}"
            if fresh["pending"]:
                p = fresh["pending"]
                said = p["text"].split(" Basis: ", 1)[0]
                out.extend({"who": key, "what": f"Approve check on {run.title}: {said}",
                            "address": address, "kind": "approve-check", "n": p["n"]}
                           for key in reviewers)
            elif fresh["state"] in ("stale", "missing"):
                first = fresh["reasons"][0]
                more = len(fresh["reasons"]) - 1
                why = f"{first['ref']} {first['detail']}" + (f" and {more} more" if more else "")
                out.extend({"who": key, "what": f"Check run {run.title} ({why})",
                            "address": address, "kind": "check-run"} for key in agents)
        return out

    # -- figures made by runs -------------------------------------------------------------
    def output_index(self) -> dict:
        """{"paths": {(root, path): [(run, fingerprint)]}, "hashes": {fingerprint: [run]},
        "runs": {id: run}} over every run's Outputs, for the figures module to link a figure
        to its run. Reused for a moment, so a page of figures reads the runs once."""
        now = time.monotonic()
        if self._index is not None and now - self._index[0] < fingerprint.MEMO_SECONDS:
            return self._index[1]
        paths, hashes = {}, {}
        for run in self.runs():
            for ref, fp in records.outputs_of(run):
                root, sep, rel = ref.partition(":")
                if sep:
                    paths.setdefault((root, rel.strip().strip("/")), []).append((run, fp))
                if fp:
                    hashes.setdefault(fp, []).append(run)
        index = {"paths": paths, "hashes": hashes, "runs": {r.id: r for r in self.runs()}}
        self._index = (now, index)
        return index

    def figure_runs(self, made_by: str | None, images) -> list:
        """The runs a figure links to: those its "Made by" names (`runs/<id>`), and those whose
        Outputs hold one of its images, by path or by content."""
        index = self.output_index()
        found = {}
        for run_id in RUN_ADDRESS_RE.findall(made_by or ""):
            run = index["runs"].get(run_id)
            if run is not None:
                found[run.id] = (run, "made-by", None)
        lengths = {len(k) for k in index["hashes"]}
        for im in images:
            if not im or not im.get("src") or im.get("root") not in self.ctx.roots:
                continue
            path = resolve_in_root(self.ctx.roots[im["root"]], im["path"])
            if path is None or not path.is_file():
                continue
            try:
                digest = self.hashes.file(path)
            except OSError:
                continue
            for run, fp in index["paths"].get((im["root"], im["path"].strip("/")), []):
                state = ("same" if fingerprint.matches(fp, digest) else "changed") if fp \
                    else None
                if run.id not in found or found[run.id][1] == "made-by":
                    found[run.id] = (run, "output", state)
            for n in lengths:
                for run in index["hashes"].get(digest[:n], []):
                    found.setdefault(run.id, (run, "same-file", "same"))
        self.hashes.save()
        return [self.link(run, how, state) for run, how, state in found.values()]

    def link(self, run, how: str, file_state=None) -> dict:
        fresh = self.assess(run) if run.status in records.KEPT else None
        return {"id": run.id, "address": f"runs/{run.id}", "title": run.title,
                "status": run.status, "how": how, "file": file_state,
                "state": fresh["state"] if fresh else None}

    # -- the map --------------------------------------------------------------------------
    def node_id(self, run_id: str) -> str:
        """A kept or key run is a node of its own; the others fold into their series' node."""
        for run in self.output_index()["runs"].values():
            if run.id == run_id:
                return self._node_of(run)
        return f"runs/{run_id}"

    @staticmethod
    def _node_of(run) -> str:
        if run.status in records.KEPT:
            return f"runs/{run.id}"
        return f"runs/~{run.series or 'other'}"

    def graph_nodes(self) -> list:
        out, folded = [], {}
        for run in self.runs():
            if run.status in records.KEPT:
                fresh = self.assess(run)
                out.append({"id": f"runs/{run.id}", "address": f"runs/{run.id}",
                            "title": run.title, "status": run.status, "date": run.date,
                            "key": run.status == "key",
                            "support": 2 if run.status == "key" else 1,
                            "stale": fresh["state"] in ("stale", "missing")})
            else:
                group = folded.setdefault(run.series, {})
                group[run.status] = group.get(run.status, 0) + 1
        for series, counts in folded.items():
            n = sum(counts.values())
            parts = ", ".join(f"{counts[s]} {s}" for s in records.STATUSES if counts.get(s))
            out.append({"id": f"runs/~{series or 'other'}", "address": "runs",
                        "title": f"{series or 'Other runs'}: {n} {'run' if n == 1 else 'runs'}"
                                 f" ({parts})", "status": "folded", "count": n})
        seen = set()
        for run in self.runs():
            for text in run.lists.get("Inputs", []):
                for ref in records.refs(text):
                    if ref not in seen and ":" in ref and ref.split(":", 1)[0] in self.ctx.roots:
                        seen.add(ref)
                        out.append({"id": ref, "address": None, "title": ref, "lane": "data",
                                    "module": "runs"})
        return out

    def links(self) -> list:
        """A run reads its inputs; a newer run supersedes an older one."""
        out = []
        for run in self.runs():
            node = self._node_of(run)
            for text in run.lists.get("Inputs", []):
                for ref in records.refs(text):
                    if ":" in ref and ref.split(":", 1)[0] in self.ctx.roots:
                        out.append({"from": node, "to": ref, "kind": "reads"})
            if run.superseded_by:
                out.append({"from": self.node_id(run.superseded_by), "to": node,
                            "kind": "supersedes"})
        return out

    # -- probes ---------------------------------------------------------------------------
    def refresh_probes(self) -> dict:
        if not self.probes:
            return {}
        return self.probe_cache.refresh(self.probes, Path(self.ctx.root), dates.today())

    def background(self) -> list:
        """[(seconds, job)] the server runs on a timer: the probes, when an interval is set."""
        if self.probes and self.probe_interval:
            return [(self.probe_interval, self.refresh_probes)]
        return []

    # -- writes: a check proposed or decided, a new status --------------------------------
    def _write(self, run_id, sha, transform) -> dict:
        run = self.resolve(run_id)
        if run.source is None:
            raise BadRequest(f"runs/{run.id} is read-only")
        if sha is None:
            sha = run.sha
        if not isinstance(sha, str):
            raise BadRequest("sha: must be a string")

        def apply(text):
            try:
                return transform(text)
            except ValueError as exc:
                raise BadRequest(str(exc)) from None
        safewrite.update(Path(run.source), sha, apply)
        return self.item(run.id)

    def _person(self, key, role=None, act=""):
        person = self.ctx.people.get(key) if isinstance(key, str) else None
        if person is None:
            raise BadRequest(f"author: {key!r} is not in [people]")
        if role and person.role != role:
            raise Forbidden(f"only a {role} may {act}")
        return person.key

    def propose_check(self, run_id, author, note, sha=None) -> dict:
        """A check: why the run still stands although what it rests on moved. Its basis is the
        current fingerprint of everything that moved; approved, that becomes the run's."""
        author = self._person(author)
        note = clean_note(note, "note")
        if not note:
            raise BadRequest("note: required (why the result still stands)")
        run = self.resolve(run_id)
        fresh = self.assess(run)
        if fresh["pending"]:
            raise BadRequest(f"check {fresh['pending']['n']} on runs/{run.id} is waiting for "
                             "a decision")
        basis = freshness.basis_now(self, run, fresh["reasons"])
        if basis and note[-1] not in ".!?":
            note += "."
        text = f"[{author} {dates.today()}] {note}" + (f" Basis: {basis}." if basis else "")
        return self._write(run.id, sha,
                           lambda current: records.append_bullet(current, "Checks", text))

    def decide_check(self, run_id, n, verdict, author, sha=None, reason=None) -> dict:
        author = self._person(author, "reviewer", "approve or reject a check")
        if verdict not in ("approved", "rejected"):
            raise BadRequest("verdict: must be 'approved' or 'rejected'")
        reason = clean_note(reason, "reason")
        run = self.resolve(run_id)
        found = [c for c in records.checks(run) if c["n"] == n]
        if not found:
            raise NotFound(f"no check {n} on runs/{run.id}")
        if found[0]["verdict"]:
            raise BadRequest(f"check {n} on runs/{run.id} is already {found[0]['verdict']}")
        suffix = (f"[{verdict} {author} {dates.today()}" + (f": {reason}" if reason else "") + "]")
        return self._write(run.id, sha,
                           lambda current: records.append_to_check(current, n, suffix))

    def set_status(self, run_id, status, author, sha=None, superseded_by=None) -> dict:
        self._person(author)
        if status not in records.STATUSES:
            raise BadRequest(f"status: must be one of {', '.join(records.STATUSES)}")
        run = self.resolve(run_id)
        if status == "superseded":
            if not isinstance(superseded_by, str) or superseded_by == run.id:
                raise BadRequest("superseded_by: required, the run that replaced this one")
            self.resolve(superseded_by)
        else:
            superseded_by = None

        def transform(text):
            text = records.set_front(text, "status", status)
            return records.set_front(text, "superseded_by", superseded_by)
        return self._write(run.id, sha, transform)

    # -- HTTP -----------------------------------------------------------------------------
    def routes(self) -> list:
        base = r"/api/runs/([^/]+)"
        return [Route("POST", base + r"/checks", self._post_check),
                Route("POST", base + r"/checks/([0-9]+)", self._post_decide),
                Route("POST", base + r"/status", self._post_status),
                Route("GET", base + r"/log", self._get_log)]

    def _author(self, body) -> str:
        author = body.get("author")
        return self.ctx.config.reviewer.key if author is None else author

    @staticmethod
    def _sha(body):
        sha = body.get("sha")
        if not isinstance(sha, str):
            raise BadRequest("sha: required (the record's sha as you last read it)")
        return sha

    def _post_check(self, req, m):
        body = req.body
        return json_response({"item": self.propose_check(
            urllib.parse.unquote(m.group(1)), self._author(body), body.get("note"),
            self._sha(body))})

    def _post_decide(self, req, m):
        body = req.body
        return json_response({"item": self.decide_check(
            urllib.parse.unquote(m.group(1)), int(m.group(2)), body.get("verdict"),
            self._author(body), self._sha(body), body.get("reason"))})

    def _post_status(self, req, m):
        body = req.body
        return json_response({"item": self.set_status(
            urllib.parse.unquote(m.group(1)), body.get("status"), self._author(body),
            self._sha(body), body.get("superseded_by"))})

    def _get_log(self, _req, m):
        run = self.resolve(urllib.parse.unquote(m.group(1)))
        path = self._log_path(run)
        if path is None:
            raise NotFound(f"runs/{run.id} has no log")
        with open(path, "rb") as fh:
            size = fh.seek(0, 2)
            fh.seek(max(0, size - LOG_TAIL))
            data = fh.read()
        if size > LOG_TAIL:
            data = b"[... the first %d bytes are not shown ...]\n" % (size - LOG_TAIL) + data
        return Response(200, data, "text/plain; charset=utf-8")
