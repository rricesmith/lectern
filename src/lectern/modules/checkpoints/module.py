"""The checkpoints module: one record per working session, each one an entry in the home page's
Activity list (the decisions waiting on the reviewer are on its "Your turn" list).

Items come from the main reader (`reader`, default markdown-checkpoints, the writable one) and
from optional read-only history readers ([[modules.checkpoints.history]]) that show older logs
as past checkpoints. Items sort newest first by (date, id); when two readers produce the same
id the first reader wins and check() reports it. The id `latest` resolves to the newest record
of the main reader, or the newest item overall when it has none.

Every block of a record (summary paragraph, done item, decision, owe, touched address, next
item, commit) is a commentable text block, rendered by the reviewer's escaping inline renderer
(caption_html) so its `text` equals the browser's blockText() of its `html`.
"""
from __future__ import annotations

import traceback
import urllib.parse
from pathlib import Path

from ...address import parse_address, valid_item_id
from ...errors import BadRequest, ConfigError, LecternError, NotFound
from ...files import relative_to_root
from ...http.server import json_response
from ...plugins import module
from ..base import Module, Route
from ..reviewer.documents import html_text
from ..reviewer.figures import caption_html
from . import records
from .reader import classify_ref

MODULE_KEYS = ("reader", "history", "threads")
LATEST = "latest"


def build_blocks(rec) -> list:
    out = []

    def add(section: str, index: int, text: str, tag: str = "span") -> None:
        html = caption_html(text)
        out.append({"pid": f"{rec.id}-p{len(out) + 1}", "tag": tag, "html": html,
                    "text": html_text(html), "section": section, "index": index})

    for i, paragraph in enumerate(records.summary_paragraphs(rec.summary)):
        add("summary", i, paragraph, "p")
    for i, done in enumerate(rec.done):
        add("done", i, done["text"])
    for i, decision in enumerate(rec.decisions):
        add("decisions", i, decision.text)
    for i, owe in enumerate(rec.owes):
        add("owes", i, owe["what"])
    for i, address in enumerate(rec.touched):
        add("touched", i, address)
    for i, text in enumerate(rec.next):
        add("next", i, text)
    for i, commit in enumerate(rec.commits):
        add("commits", i, commit["subject"])
    return out


@module
class CheckpointsModule(Module):
    name = "checkpoints"
    title = "Checkpoints"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.checkpoints"
        reader_name = options.get("reader", "markdown-checkpoints")
        if not isinstance(reader_name, str):
            raise ConfigError(f"{where}.reader: must be a reader name")
        reader_options = {k: v for k, v in options.items() if k not in MODULE_KEYS}
        self.reader = ctx.registry.reader(reader_name, "checkpoint")(ctx, reader_options, where)
        history = options.get("history", [])
        if not isinstance(history, list):
            raise ConfigError(f"{where}.history: must be an array of tables "
                              f"([[{where}.history]])")
        self.history = []
        for i, entry in enumerate(history):
            here = f"{where}.history[{i}]"
            if not isinstance(entry, dict) or not isinstance(entry.get("reader"), str):
                raise ConfigError(f"{here}: must be a table with a 'reader' name")
            klass = ctx.registry.reader(entry["reader"], "checkpoint")
            self.history.append(klass(ctx, {k: v for k, v in entry.items() if k != "reader"},
                                      here))
        self.records_dir = getattr(self.reader, "dir_rel", None)
        self.thread_store()  # validate [modules.checkpoints.threads] at startup

    # -- the catalogue --------------------------------------------------------------------
    def _collect(self) -> tuple:
        """([(Record, reader)] newest first, problems)."""
        pairs, problems, seen = [], [], {}
        for rdr in [self.reader] + self.history:
            label = getattr(rdr, "reader_name", type(rdr).__name__)
            is_history = rdr is not self.reader
            try:
                entries = rdr.entries()
            except Exception as exc:
                traceback.print_exc()
                problems.append(f"{label}: entries() failed: {exc!r}")
                continue
            for rec in entries:
                if is_history:
                    rec.history = True
                    if records.RECORD_ID_RE.match(rec.id):
                        problems.append(f"history reader {label}: id {rec.id!r} looks like a "
                                        "record id; history ids must not")
                if not valid_item_id(rec.id) or rec.id == LATEST:
                    problems.append(f"{label}: invalid item id {rec.id!r} (skipped)")
                    continue
                if rec.id in seen:
                    where = (f" ({relative_to_root(rec.source, self.ctx.root)})"
                             if rec.source else "")
                    problems.append(f"duplicate checkpoint id {rec.id!r} from {label}{where}; "
                                    f"the item from {seen[rec.id]} is shown")
                    continue
                seen[rec.id] = label
                pairs.append((rec, rdr))
        pairs.sort(key=lambda pair: (pair[0].date, pair[0].id), reverse=True)
        return pairs, problems

    def resolve(self, item_id: str) -> tuple:
        """(Record, reader) for an id or the `latest` alias."""
        if isinstance(item_id, str) and item_id != LATEST and records.RECORD_ID_RE.match(item_id):
            try:
                rec = self.reader.get(item_id)
            except NotFound:
                rec = None
            if rec is not None and rec.id == item_id:
                return rec, self.reader
        pairs = self._collect()[0]
        if item_id == LATEST:
            main = [p for p in pairs if p[1] is self.reader and not p[0].history]
            pool = main or pairs
            if not pool:
                raise NotFound("no checkpoints yet")
            return pool[0]
        for pair in pairs:
            if pair[0].id == item_id:
                return pair
        raise NotFound(f"no item checkpoints/{item_id}")

    def item_ids(self) -> list:
        return [rec.id for rec, _rdr in self._collect()[0]]

    def item_source(self, item_id: str):
        try:
            return self.resolve(item_id)[0].source
        except NotFound:
            return None

    # -- item shapes ----------------------------------------------------------------------
    def _summary(self, rec) -> dict:
        badges = []
        count = self.ctx.threads.open_count(self, rec.id)
        if count:
            badges.append({"kind": "open-threads", "count": count})
        pending = 0 if rec.history else sum(1 for d in rec.decisions if d.state == "proposed")
        if pending:
            badges.append({"kind": "pending-decisions", "count": pending})
        status = "history" if rec.history else ("acknowledged" if rec.acknowledged else "new")
        return {"address": f"checkpoints/{rec.id}", "module": "checkpoints", "id": rec.id,
                "title": rec.title, "date": rec.date, "status": status,
                "history": rec.history, "badges": badges}

    def items(self) -> list:
        return [self._summary(rec) for rec, _rdr in self._collect()[0]]

    def _title_of(self, address: str, cache: dict):
        try:
            addr = parse_address(address)
        except BadRequest:
            return None
        target = self.ctx.modules.get(addr.module)
        if target is None:
            return None
        if addr.module not in cache:
            try:
                cache[addr.module] = {s["id"]: s.get("title") for s in target.items()}
            except LecternError:
                cache[addr.module] = {}
        return cache[addr.module].get(addr.item)

    def _full(self, rec, rdr) -> dict:
        cache = {}
        return {
            "address": f"checkpoints/{rec.id}", "module": "checkpoints", "id": rec.id,
            "title": rec.title, "date": rec.date, "author": rec.author,
            "history": rec.history,
            "source": relative_to_root(rec.source, self.ctx.root) if rec.source else None,
            "sha": rec.sha,
            "writable": bool(getattr(rdr, "writable", False)) and not rec.history,
            "acknowledged": dict(rec.acknowledged) if rec.acknowledged else None,
            "summary": rec.summary,
            "done": [{"text": d["text"],
                      "evidence": [classify_ref(self.ctx, ref) for ref in d["evidence"]]}
                     for d in rec.done],
            "decisions": [d.to_json() for d in rec.decisions],
            "owes": [dict(o) for o in rec.owes],
            "touched": [{"address": a, "title": self._title_of(a, cache)} for a in rec.touched],
            "next": list(rec.next),
            "commits": [dict(c) for c in rec.commits],
            "blocks": build_blocks(rec),
        }

    def item(self, item_id: str) -> dict:
        return self._full(*self.resolve(item_id))

    # -- who owes what, the home card, check ----------------------------------------------
    def owes(self) -> list:
        pairs = self._collect()[0]
        people = list(self.ctx.people.values())
        reviewers = [p.key for p in people if p.role == "reviewer"]
        agents = [p.key for p in people if p.role == "agent"]
        out = []
        for rec, rdr in pairs:
            if rec.history or rdr is not self.reader:
                continue
            address = f"checkpoints/{rec.id}"
            for d in rec.decisions:
                if d.state == "proposed":
                    out.extend({"who": key, "what": f"Decide: {d.text}", "address": address,
                                "kind": "decide", "n": d.n} for key in reviewers)
                elif d.state == "approved":
                    out.extend({"who": key, "what": f"Apply: {d.text}", "address": address,
                                "kind": "apply", "n": d.n} for key in agents)
        try:
            latest, _rdr = self.resolve(LATEST)
        except NotFound:
            return out
        out.extend({"who": o["who"], "what": o["what"], "address": f"checkpoints/{latest.id}",
                    "kind": "declared"} for o in latest.owes)
        return out

    def activity(self) -> list:
        """One entry per record, history included: its date, title, author and the first
        paragraph of its summary; a record of the main reader not yet acknowledged is "new"."""
        out = []
        for rec, rdr in self._collect()[0]:
            paragraphs = records.summary_paragraphs(rec.summary)
            entry = {"date": rec.date, "kind": "checkpoint", "title": rec.title,
                     "address": f"checkpoints/{rec.id}", "by": rec.author,
                     "summary": paragraphs[0] if paragraphs else ""}
            if not rec.history and rdr is self.reader and not rec.acknowledged:
                entry["badge"] = "new"
            out.append(entry)
        return out

    def check(self) -> list:
        problems = list(self.reader.check())
        for rdr in self.history:
            problems.extend(rdr.check())
        problems.extend(self._collect()[1])
        return problems

    # -- the map --------------------------------------------------------------------------
    def links(self) -> list:
        """A checkpoint touched the items its Touched list names, and cites as evidence the
        addresses among its Done items' evidence."""
        out = []
        for rec, _rdr in self._collect()[0]:
            here = f"checkpoints/{rec.id}"
            for address in rec.touched:
                out.append({"from": here, "to": address, "kind": "touched"})
            for d in rec.done:
                for ref in d["evidence"]:
                    if classify_ref(self.ctx, ref)["kind"] == "address":
                        out.append({"from": here, "to": ref, "kind": "evidence"})
        return out

    # -- writes: shared by the HTTP routes and the CLI; each returns the item after it ----
    def _writer(self):
        if not getattr(self.reader, "writable", False):
            raise BadRequest("this project's checkpoint reader is read-only")
        return self.reader

    def _record_id(self, item_id) -> str:
        if not isinstance(item_id, str):
            raise NotFound(f"no item checkpoints/{item_id}")
        rec, rdr = self.resolve(item_id)
        if rec.history or rdr is not self.reader:
            raise BadRequest(f"checkpoints/{rec.id} is a history item and read-only")
        return rec.id

    def create(self, draft, author) -> dict:
        return self.item(self._writer().create(draft, author).id)

    def acknowledge(self, item_id, author, sha) -> dict:
        item_id = self._record_id(item_id)
        self._writer().acknowledge(item_id, author, sha)
        return self.item(item_id)

    def decide(self, item_id, n: int, verdict, author, sha, reason=None) -> dict:
        item_id = self._record_id(item_id)
        self._writer().decide(item_id, n, verdict, author, reason, sha)
        return self.item(item_id)

    def mark_applied(self, item_id, n: int, author, sha, note=None) -> dict:
        item_id = self._record_id(item_id)
        self._writer().applied(item_id, n, author, note, sha)
        return self.item(item_id)

    # -- HTTP -----------------------------------------------------------------------------
    def routes(self) -> list:
        base = "/api/checkpoints"
        return [Route("POST", base, self._post_new),
                Route("POST", base + r"/([^/]+)/ack", self._post_ack),
                Route("POST", base + r"/([^/]+)/decisions/([0-9]+)", self._post_decide),
                Route("POST", base + r"/([^/]+)/decisions/([0-9]+)/applied",
                      self._post_applied)]

    def _author(self, body: dict, required: bool = False) -> str:
        author = body.get("author")
        if author is None:
            if required:
                raise BadRequest("author: required (the agent who applied the decision)")
            return self.ctx.config.reviewer.key
        if not isinstance(author, str) or author not in self.ctx.people:
            raise BadRequest(f"author: {author!r} is not in [people]")
        return author

    def _post_new(self, req, _m):
        return json_response({"item": self.create(req.body.get("draft"),
                                                  self._author(req.body))})

    def _post_ack(self, req, m):
        return json_response({"item": self.acknowledge(
            urllib.parse.unquote(m.group(1)), self._author(req.body), req.body.get("sha"))})

    def _post_decide(self, req, m):
        body = req.body
        return json_response({"item": self.decide(
            urllib.parse.unquote(m.group(1)), int(m.group(2)), body.get("verdict"),
            self._author(body), body.get("sha"), body.get("reason"))})

    def _post_applied(self, req, m):
        body = req.body
        return json_response({"item": self.mark_applied(
            urllib.parse.unquote(m.group(1)), int(m.group(2)),
            self._author(body, required=True), body.get("sha"), body.get("note"))})
